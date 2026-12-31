# -*- coding: utf-8 -*-
"""全弹池目录（`missile_sim.catalog`）的判据。

**为什么需要**（用户 2026-10-04 口径）：三张图要能按"用户自选弹池"**实时**自适应，就要求弹的
坐标在页面本地可得 ⇒ 构建期把内核**全部**预设算成目录随包发布。这份判据钉四件事：

| 判据 | 为什么 |
| --- | --- |
| 覆盖内核预设**全表**（当前 168 条） | 目录缺条目 = 用户在页面上选不到那枚弹，而且**看不出来** |
| 11 弹池的坐标与既有实现**逐值相等** | 目录**不是**第二套数：ΔV/BC 必须等于 `mapping.blk_metrics`、β/γ 等于 `bg.point_of` |
| 不可算的条目**带内核原话原因**，且**保留**在表里 | 2.59.0.28 上**一条都没有**（168/168 全可算，见下一条）；机制用**合成数据**反证，不靠真实数据凑 |
| `*_default` 孪生**折叠**而不是删除 | 折叠（`duplicate_of` + `default_hidden`）保住"总数 == 内核预设数"这条不变量 |

**反证（真的演练）**：`test_verify_rejects_tampered_or_truncated_catalogs` 逐类篡改目录
（改 `dv` / 删条目 / 改 schema / 改非池内 `gamma`），`catalog.verify()` 必须当场抛错。
"""

from __future__ import annotations

import copy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for _p in (ROOT / "src", ROOT / "tests"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import _vendor_data  # noqa: E402
from missile_sim import bg, catalog, pool, solver  # noqa: E402

pytestmark = pytest.mark.skipif(not _vendor_data.ready(), reason=_vendor_data.missing_reason())

#: 2.59.0.28 实测：内核预设 **168 条、全部可算**（168/168）。
#: ⚠ 2026-12-04 前这里是「159 可算 / 9 不可算」，那 9 条就是 `propulsion*` 多脉冲族
#: （PL-15 与 AIM-54 系）—— `mapping.stages_of()` 补上那一族之后它们也能算三要素了。
N_PRESETS = 168
N_UNCOMPUTABLE = 0


@pytest.fixture(scope="module")
def rec():
    return catalog.build()


def test_catalog_covers_every_kernel_preset(rec):
    """目录必须**覆盖内核预设全表**，且 11 弹池被正确标出。"""
    names = list(solver.preset_names())
    assert len(names) == N_PRESETS, \
        f"内核预设数变了（{len(names)} ≠ {N_PRESETS}）—— 换内核版本时这条与本文件顶部常量要一起看"
    assert rec["schema"] == catalog.SCHEMA
    assert rec["count"] == len(names)
    seen = {m["native"] for m in rec["missiles"]} | {u["native"] for u in rec["unsupported"]}
    assert seen == set(names), "目录没有覆盖内核预设表"
    assert rec["computable"] == len(rec["missiles"])
    assert rec["computable"] + len(rec["unsupported"]) == rec["count"]
    assert sum(1 for m in rec["missiles"] if m["in_pool11"]) == len(pool.POOL) == 11
    ident = solver.identity()
    assert rec["solver"]["sha256"] == ident["sha256"]
    assert rec["solver"]["n_profiles"] == len(names)
    assert rec["archive_sha256"] == ident["archive_sha256"]
    assert len(rec["reference"]) == 6 and rec["reference"]["alt_m"] == bg.REF_ALT_M


def test_catalog_values_equal_the_existing_implementations(rec):
    """11 弹池逐值相等 —— 目录**不是**第二套数。"""
    rows = {m["native"]: m for m in rec["missiles"]}
    for e in pool.POOL:
        metrics = pool.metrics_of(e)
        point = bg.point_of(e)
        row = rows[e.native]
        assert row["dv"] == metrics.dv, e.key
        assert row["bc"] == metrics.bc, e.key
        assert row["gamma"] == point.gamma, e.key
        assert row["ginv"] == bg.ginv_of(point.gamma), e.key
        assert row["key"] == e.key and row["full_name"] == e.full_name
        assert row["in_pool11"] is True and row["duplicate_of"] is None


def test_unsupported_entries_are_few_and_carry_the_kernel_reason(rec):
    """当前内核上**一条不可算的都没有**（168/168）。

    ⚠ 这条以前钉的是「9 条 propulsion* 族置灰」。那 9 条现在能算了，于是本用例改成
    **正反两面**：
      * 正面：真实目录里 `unsupported` 必须为空（多出一条 = 新发动机族又冒出来了，得有人管）；
      * 反面：**合成**一条不可算条目，走同一条构建路径，证明"带原因保留"的机制**还活着**。
    只留正面的话，机制坏掉了这条也照样绿（空集永远满足），等于丢了覆盖。
    """
    bad = rec["unsupported"]
    assert len(bad) == N_UNCOMPUTABLE == 0, \
        f"不可算条目数变了（{len(bad)} ≠ {N_UNCOMPUTABLE}）；" \
        f"新出现的是：{sorted(u['key'] for u in bad)}"

    # 反面：把某一个型号的权威公式打成"必然抛"，走**同一条 build() 路径**，
    # 必须看到它被「保留 + 带原因」而不是被静默丢掉。
    from missile_sim import mapping as _mapping

    victim = pool.POOL[0].native
    real_metrics = _mapping.blk_metrics

    def fake_metrics(profile):
        if profile is FAKE_PROFILE:
            raise _mapping.MetricsError("合成故障：本条用于反证置灰机制")
        return real_metrics(profile)

    FAKE_PROFILE = {"synthetic": True}
    real_profile = solver.profile

    def fake_profile(native, version=None):
        if native == victim:
            return FAKE_PROFILE
        return real_profile(native, version)

    try:
        solver.profile = fake_profile
        _mapping.blk_metrics = fake_metrics
        try:
            rec2 = catalog.build()
        finally:
            _mapping.blk_metrics = real_metrics
    finally:
        solver.profile = real_profile

    assert rec2["computable"] == rec["computable"] - 1, rec2["computable"]
    assert [u["native"] for u in rec2["unsupported"]] == [victim], rec2["unsupported"]
    u = rec2["unsupported"][0]
    assert u["reason"] == "需要动态解算", u["reason"]
    assert "合成故障" in u["kernel_reason"], u["kernel_reason"]
    assert u["in_pool11"] is True, "被置灰的条目也要如实标 in_pool11"


def test_default_twins_are_folded_not_dropped(rec):
    """`x_default` 与 `x` 同型号 ⇒ 标 `duplicate_of` 并默认隐藏，但**留在表里**。"""
    names = {m["native"] for m in rec["missiles"]} | {u["native"] for u in rec["unsupported"]}
    folded = 0
    for m in list(rec["missiles"]) + list(rec["unsupported"]):
        native = str(m["native"])
        base = native[: -len("_default")] if native.endswith("_default") else None
        if base and base in names:
            assert m["duplicate_of"] == base, native
            assert m["default_hidden"] is True, native
            folded += 1
        else:
            assert m["duplicate_of"] is None, native
            assert m["default_hidden"] is False, native
    assert folded > 0, "一条 _default 孪生都没折 —— 折叠规则或数据变了"


def test_verify_rejects_tampered_or_truncated_catalogs(rec):
    """**反证**：改数、删条目、改 schema 都必须当场炸（四种篡改逐个演练）。"""
    first = pool.POOL[0].native

    tampered = copy.deepcopy(rec)
    for m in tampered["missiles"]:
        if m["native"] == first:
            m["dv"] += 1.0
    with pytest.raises(catalog.CatalogError):
        catalog.verify(tampered, full=False)          # 11 弹池那一档就能抓到

    truncated = copy.deepcopy(rec)
    truncated["missiles"] = [m for m in truncated["missiles"] if m["native"] != first]
    with pytest.raises(catalog.CatalogError):
        catalog.verify(truncated, full=False)

    bumped = copy.deepcopy(rec)
    bumped["schema"] = catalog.SCHEMA + 1
    with pytest.raises(catalog.CatalogError):
        catalog.verify(bumped, full=False)

    off_pool = copy.deepcopy(rec)
    for m in off_pool["missiles"]:
        if not m["in_pool11"]:
            m["gamma"] += 1.0
            break
    with pytest.raises(catalog.CatalogError):
        catalog.verify(off_pool, full=True)           # 非池内条目只有全表校验才管


def test_catalog_round_trips_through_json(tmp_path, rec):
    """落盘/读回一致（除 `generated_utc`），且读回来的记录仍然过校验。"""
    path = catalog.write_json(tmp_path / catalog.NAME)
    assert path.is_file() and path.name == catalog.NAME
    got = catalog.load(path)
    assert got["generated_utc"].endswith("+00:00") and "T" in got["generated_utc"]
    strip = lambda d: {k: v for k, v in d.items() if k != "generated_utc"}   # noqa: E731
    assert strip(got) == strip(rec)
    catalog.verify(got, full=False)

# ------------------------------------------------------------ ⑥ 显示名来自上游（2026-12-04）


def test_display_names_come_from_upstream(rec):
    """`label` 是**游戏自己的名字**，不是内核预设名（用户 2026-12-04：「命名按上游来」）。

    钉四件事：
      ① 表存在且覆盖绝大多数条目（缺的要**列在 JSON 里**，不许静默回落）；
      ② 目录里 `label` 与表一致（而不是 `key`）；
      ③ `key` **一个都没变** —— 换名字绝不动内部标识（图/表/判据全靠它对齐）；
      ④ 抽查有代表性的几枚（含用户点名的 Python 4 / Derby / PL-15）。
    """
    import json

    path = catalog.display_names_path()
    assert path.is_file(), f"缺显示名表 {path}（跑 python scripts/build_display_names.py）"
    raw = json.loads(path.read_text(encoding="utf-8"))
    names = raw.get("names") or {}
    assert len(names) >= 150, f"显示名只有 {len(names)} 条，太少（语言表没读到？）"
    assert raw["count"] == len(names)
    # ① 缺的那几条必须写在 missing 里（页面回落 native 可以，静默不行）
    missing = set(raw.get("missing") or [])
    assert raw["count"] + len(missing) == len(solver.preset_names()), \
        "count + missing ≠ 内核预设数：有名字既没进表也没记进 missing"

    rows = {m["native"]: m for m in rec["missiles"]}
    for native, disp in names.items():
        assert rows[native]["label"] == disp, f"{native} 的 label 与显示名表不一致"
    # ③ key 不许跟着改
    for e in pool.POOL:
        assert rows[e.native]["key"] == e.key, f"{e.native} 的 key 被改掉了"
    # ④ 抽查
    for native, want in (("il_pyton_4", "Python 4"), ("il_derby", "Derby"),
                         ("cn_pl15", "PL-15"), ("cn_pl12", "PL-12")):
        assert rows[native]["label"] == want, f"{native} 的显示名应是 {want}"


def test_pl15_stage1_point_is_independent_and_only_on_pl15(rec):
    """2026-12-31 紧急加更：PL-15 双脉冲额外给一个「只烧第一级」的独立坐标（仅 cn_pl15 有）。"""
    rows = {m['key']: m for m in rec['missiles']}
    pl = rows['cn_pl15']
    s = pl.get('stage1')
    assert isinstance(s, dict) and set(s) == {'dv', 'bc', 'gamma', 'ginv', 'dry_kg'}, s
    assert s == catalog.stage1_point_of('cn_pl15'), 'stage1 必须与独立 helper 逐值一致'
    assert s['dv'] < pl['dv'], '只烧第一级的 ΔV 必须小于双脉冲全燃'
    assert s['bc'] > pl['bc'] and s['ginv'] < pl['ginv'], '第一级烧完后第二级装药还在弹上，β/γ 与全燃不同'
    assert s['dry_kg'] > 0 and s['dv'] > 0 and s['bc'] > 0
    assert all('stage1' not in m for k, m in rows.items() if k != 'cn_pl15'), '当前口径只给 PL-15 加这个对照点'
    assert catalog.stage1_point_of('cn_pl12') is None
    assert catalog.stage1_point_of('cn_pl15') == s, '默认版本上与 helper 逐值一致'
