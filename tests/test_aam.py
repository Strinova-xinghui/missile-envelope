# -*- coding: utf-8 -*-
"""AAM 判据 + 黑名单的判据（用户 2026-12-05：AAM 默认放行、黑名单例外）。

要钉住的五件事：

1. **判据与内核预设表同源**：在 2.59.0.28 上，用「AAM 分类字段 + ARH/IR 引导头」筛出来的
   集合必须**恰好等于**内核 presets.json 的 168 条 —— 说明我们没另立一套口径。
2. **半主动雷达弹也算得动坐标**：AIM-7 / R-27R / Super 530D 这类没有主动导引头的，
   内核的**仿真**不收（没有照射模型），但候选清单是给**坐标**用的 —— 只要火箭块在就能算。
   两条口径分开，别再混成一条。
3. **默认放行**：新导弹不需要改任何名单就会进来（判据只看游戏自己的分类字段）。
4. **黑名单是唯一例外**：必须写 reason；支持族匹配；命中的不进候选。
5. **清单是生成物**：configs/aam_candidates.json 里每一枚都算得出来、都不在黑名单里，
   而且能用 generated_from.ref 离线复现（页面现拉用的是 source.ref=master，两者分开）。

需要本地 Datamine 的几条用 MSIM_DATAMINE 指向（与 test_derive 同口径），没有就跳过。
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from missile_sim import aam, pool, solver, upstream  # noqa: E402

CANDIDATES = ROOT / "configs" / "aam_candidates.json"
BLACKLIST = ROOT / "configs" / "aam_blacklist.json"

#: 判据用的上游快照（本地检出里带着的历史 tag，**不联网**）。
GOLD_TAG = "2.59.0.28"
SNAPSHOT_TAG = "2.61.0.64"

_dm = os.environ.get("MSIM_DATAMINE", "")
DATAMINE = Path(_dm) if _dm else None
_NO_DATAMINE = DATAMINE is None or not DATAMINE.is_dir()


def _need(tag=None):
    if _NO_DATAMINE:
        pytest.skip("没设 MSIM_DATAMINE（本地 Datamine 检出），跳过需要真数据的判据")
    if tag:
        try:
            upstream._git(DATAMINE, "rev-parse", "--verify", "--quiet", tag + "^{commit}")
        except Exception:                                        # noqa: BLE001
            pytest.skip("本地 Datamine 里没有 tag " + tag)


# ------------------------------------------------------------------ 判据本身


def test_rule_matches_the_kernel_preset_table():
    """「AAM 分类字段 + ARH/IR」== 内核 presets.json 的 168 条（同源，不是另立一套）。"""
    _need(GOLD_TAG)
    names = upstream.list_rockguns(DATAMINE, GOLD_TAG)
    rockets = aam.rockets_from_blobs(upstream.load_blkx_many_from_ref(DATAMINE, GOLD_TAG, names))
    simulable = {n for n, r in rockets.items() if aam.is_aam(r) and aam.seeker_of(r) in ("ARH", "IR")}
    presets = json.loads((ROOT / "vendor" / "wt-missile" / "inputs" / "resources" /
                          GOLD_TAG / "presets.json").read_text(encoding="utf-8"))["presets"]
    assert simulable == set(presets), (
        "判据与内核预设表不一致：多 %r 少 %r"
        % (sorted(simulable - set(presets))[:8], sorted(set(presets) - simulable)[:8]))


def test_sarh_counts_for_coordinates_but_not_for_the_simulation_rule():
    """半主动雷达弹：坐标算得了（进候选），内核仿真不收（不在预设表口径里）。"""
    sarh = {"bulletType": "aam", "iconType": "missile_type_b_air_to_air_midrange",
            "guidance": {"radarSeeker": {"active": False}}}
    arh = {"bulletType": "aam", "guidance": {"radarSeeker": {"active": True}}}
    ir = {"bulletType": "aam", "guidance": {"opticalSeeker": {"band": 3}}}
    bomb = {"bulletType": "bomb", "iconType": "bomb_large"}
    assert aam.seeker_of(sarh) == "SARH"
    assert aam.seeker_of(arh) == "ARH"
    assert aam.seeker_of(ir) == "IR"
    assert aam.is_aam(sarh) and aam.is_aam(arh) and aam.is_aam(ir)
    assert not aam.is_aam(bomb)
    assert not aam.is_aam({"bulletType": "rocket_tank"})
    # 内核预设表的 selection 只收「主动雷达 / 红外」⇒ SARH 不在里面
    assert aam.seeker_of(sarh) not in ("ARH", "IR")


def test_seeker_reads_both_encodings_active_and_semi_active():
    """两种引导头编码都要认：2.59~2.61 用 active=True，2.62 起换成 semiActive=False。"""
    arh_old = {"guidance": {"radarSeeker": {"active": True}}}
    sarh_old = {"guidance": {"radarSeeker": {"active": False}}}
    arh_new = {"guidance": {"radarSeeker": {"semiActive": False}}}
    sarh_new = {"guidance": {"radarSeeker": {"semiActive": True}}}
    assert aam.seeker_of(arh_old) == "ARH"
    assert aam.seeker_of(sarh_old) == "SARH"
    assert aam.seeker_of(arh_new) == "ARH", "2.62 的 semiActive=False（主动）被标反了"
    assert aam.seeker_of(sarh_new) == "SARH"


def test_new_missile_is_allowed_without_touching_any_list():
    """默认放行：一枚从没见过的 AAM 直接进候选（不靠白名单）。"""
    fresh = {"brand_new_aam_2_62": {"bulletType": "aam", "iconType": "missile_type_b_air_to_air"},
             "brand_new_bomb_2_62": {"bulletType": "bomb"}}
    rows = aam.rows_from_rockets(fresh)
    assert list(rows) == ["brand_new_aam_2_62"]
    assert rows["brand_new_aam_2_62"]["seeker"] is None   # 识别不出引导头也照收


def test_default_twins_are_folded():
    """*_default 孪生只留主名那条（否则请求数白翻一倍）。"""
    rockets = {"cn_pl12": {"bulletType": "aam"},
               "cn_pl12_default": {"bulletType": "aam"},
               "only_twin_default": {"bulletType": "aam"}}
    rows = aam.rows_from_rockets(rockets)
    assert "cn_pl12" in rows and "cn_pl12_default" not in rows
    # 只有孪生没主名时，孪生当代表（否则这枚就悄悄消失了）
    assert "only_twin_default" in rows


# ------------------------------------------------------------------ 黑名单


def _write_blacklist(tmp_path, entries):
    p = Path(tmp_path) / "bl.json"
    p.write_text(json.dumps({"schema": 1, "entries": entries}, ensure_ascii=False),
                 encoding="utf-8")
    return p


def test_blacklist_needs_a_reason_and_supports_families(tmp_path):
    p = _write_blacklist(tmp_path, [{"native": "su_r_60*", "reason": "族测试"},
                                    {"native": "cn_pl15", "reason": "点名测试"}])
    bl = aam.load_blacklist(p)
    assert aam.blacklisted_by("su_r_60", bl) == "su_r_60*"
    assert aam.blacklisted_by("su_r_60d", bl) == "su_r_60*"
    assert aam.blacklisted_by("su_r_73", bl) is None
    assert aam.blacklisted_by("cn_pl15", bl) == "cn_pl15"

    bad = _write_blacklist(tmp_path, [{"native": "x"}])
    with pytest.raises(aam.BlacklistError):
        aam.load_blacklist(bad)
    bad2 = _write_blacklist(tmp_path, [{"native": "s*uffix", "reason": "通配符位置错"}])
    with pytest.raises(aam.BlacklistError):
        aam.load_blacklist(bad2)


def test_partition_keeps_everything_except_the_blacklist(tmp_path):
    rows = {"cn_pl12": {}, "su_r_60d": {}, "brand_new": {}}
    bl = aam.load_blacklist(_write_blacklist(tmp_path, [
        {"native": "su_r_60*", "reason": "族"}, {"native": "cn_pl12", "reason": "点名"}]))
    allowed, blocked = aam.partition(rows, bl)
    assert sorted(allowed) == ["brand_new"]
    assert sorted(n for n, _r in blocked) == ["cn_pl12", "su_r_60d"]


# ------------------------------------------------------------------ 清单（产物）


def test_shipped_candidates_are_generated_and_blacklist_clean():
    """仓库里那份清单：是生成的、每一枚都不在黑名单、排除项都写了理由。"""
    rec = json.loads(CANDIDATES.read_text(encoding="utf-8"))
    gen = rec.get("generated_from") or {}
    assert int(rec.get("schema") or 0) >= 2, "清单还是手写的老 schema"
    assert gen.get("ref") and gen.get("commit"), "没有 generated_from：这不像生成物"
    assert rec.get("count") == len(rec["candidates"])
    assert rec["excluded"], "必须写明排除了什么"
    bl = aam.load_blacklist(BLACKLIST)
    for row in rec["candidates"]:
        assert aam.blacklisted_by(row["native"], bl) is None, (
            "%s 同时出现在候选与黑名单里" % row["native"])
    for item in rec["excluded"]:
        assert str(item.get("reason") or "").strip(), "排除项没写理由：%r" % (item,)
    assert len(bl) >= 1, "黑名单至少该有 uk_fireflash 那条（impulse.massEnd 编码）"
    assert "uk_fireflash" in bl
    assert "uk_fireflash" not in {r["native"] for r in rec["candidates"]}


def test_candidates_can_be_reproduced_from_the_snapshot_ref():
    """用 generated_from.ref 离线重扫一遍，名单必须逐枚一致（清单不是手改的）。"""
    _need()
    rec = json.loads(CANDIDATES.read_text(encoding="utf-8"))
    gen = rec["generated_from"]
    if not gen.get("ref"):
        pytest.skip("清单没有 generated_from")
    try:
        upstream._git(DATAMINE, "rev-parse", "--verify", "--quiet", gen["ref"] + "^{commit}")
    except Exception:                                            # noqa: BLE001
        pytest.skip("本地没有生成清单用的那个 ref：" + str(gen["ref"]))
    names = upstream.list_rockguns(DATAMINE, gen["ref"])
    rockets = aam.rockets_from_blobs(upstream.load_blkx_many_from_ref(DATAMINE, gen["ref"], names))
    rows = aam.rows_from_rockets(rockets)
    allowed, _blocked = aam.partition(rows, aam.load_blacklist(BLACKLIST))
    assert sorted(allowed) == sorted(r["native"] for r in rec["candidates"]), (
        "清单与快照对不上：重跑 python scripts/build_aam_candidates.py --ref %s" % gen["ref"])


# ------------------------------------------------------------------ 内核侧策略


def test_builder_ref_never_resolves_to_the_stale_local_branch():
    """--ref master 必须解到 origin/master（本地 master 常年停在旧版本，先命中就会用旧快照）。"""
    _need()
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "build_aam_candidates", ROOT / "scripts" / "build_aam_candidates.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    try:
        mod._git(DATAMINE, "rev-parse", "--verify", "--quiet", "origin/master^{commit}")
    except SystemExit:
        pytest.skip("本地没有 origin/master（先 git fetch origin master）")
    assert mod._resolve_ref(DATAMINE, "master") == "origin/master"
    assert mod._resolve_ref(DATAMINE, SNAPSHOT_TAG) == "refs/tags/" + SNAPSHOT_TAG


def test_registering_with_the_aam_policy_respects_the_blacklist():
    """aam_only=True：只登记 AAM，且黑名单里的不登记（与站上同一份判据）。"""
    _need(SNAPSHOT_TAG)
    try:
        names = upstream.register_git_ref(DATAMINE, SNAPSHOT_TAG, SNAPSHOT_TAG,
                                          only=["cn_pl12", "uk_fireflash"], aam_only=True)
        assert names == ("cn_pl12",), names
        info = solver.preset_info("cn_pl12", SNAPSHOT_TAG)
        assert info.get("seeker") == "ARH"
        assert info.get("resource") == "upstream/%s/cn_pl12" % SNAPSHOT_TAG
    finally:
        upstream.unregister(SNAPSHOT_TAG)


def test_catalog_lists_the_registered_set_for_a_version():
    """给了 version，目录就按**那一版登记过什么**枚举（默认放行的集合），不再写死 168。"""
    _need(SNAPSHOT_TAG)
    only = [e.native for e in pool.POOL]
    try:
        upstream.register_git_ref(DATAMINE, SNAPSHOT_TAG, SNAPSHOT_TAG, only=only, aam_only=True)
        rec = solver.__dict__  # noqa: F841  (只读用途，占位避免 lint 抱怨)
        from missile_sim import catalog
        rec = catalog.build(SNAPSHOT_TAG)
        assert rec["count"] == len(only), rec["count"]
        assert rec["solver"]["data_version"] == SNAPSHOT_TAG
        catalog.verify(rec, version=SNAPSHOT_TAG, full=False)
    finally:
        upstream.unregister(SNAPSHOT_TAG)
