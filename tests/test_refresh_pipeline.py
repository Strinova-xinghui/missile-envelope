# -*- coding: utf-8 -*-
"""自托管刷新链路（2026-12-05）：状态门控 / 镜像发布 / 数据闸门 / 上游改名折算。

四组判据，分别钉住用户那三句口径：

1. **只算不发布** —— `refresh_from_upstream` 的状态门控（同一快照不重算、--force 才重算）；
2. **发布是镜像** —— `refresh_site.sync_tree` 多删、同字节不重拷、拷完逐文件核对；
3. **一个游戏数据字节都不发** —— 出站闸门见到 .blk/.blkx/inputs/ 直接失败；
4. **上游改名要折算** —— 2.62 起 guidanceAutopilot -> selfHomingAutopilot、
   radarSeeker.active -> semiActive，入口处折回内核认的名字（旧数据一个字节不动）。
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for _p in (str(ROOT / "src"), str(ROOT / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import refresh_from_upstream as rfu  # noqa: E402
import refresh_site as rs  # noqa: E402
from missile_sim import maneuver, solver, upstream  # noqa: E402

#: 本地 Datamine 检出：**只用环境变量**，不写外部绝对路径（判据 test_tests_never_reach_outside_the_repo 盯着）。
#: ⚠ 环境变量没设时**不能**退回 Path("")（那是当前目录 "."，而仓库自己就有 .git ⇒ 会把本仓当成
#: Datamine 去解析 ref），用一个必然不存在的哨兵路径，让需要真数据的用例干脆 skip。
_DM = os.environ.get("MSIM_DATAMINE", "").strip()
DATAMINE = Path(_DM) if _DM else Path("__no_datamine__")


def _need_datamine():
    if not str(DATAMINE) or not (DATAMINE / ".git").exists():
        pytest.skip("没设 MSIM_DATAMINE（本地 Datamine 检出），跳过需要真数据的判据")


# ---------------------------------------------------------------- ① 状态门控


def test_state_gating_is_by_commit_and_version():
    """同一个 commit+version 才跳过；换 commit 或换 version 都必须重算。"""
    st = {"commit": "abc123", "version": "2.62.0.21"}
    assert rfu.same_snapshot(st, "abc123", "2.62.0.21")
    assert not rfu.same_snapshot(st, "def456", "2.62.0.21")
    assert not rfu.same_snapshot(st, "abc123", "2.63.0.1")
    assert not rfu.same_snapshot({}, "abc123", "2.62.0.21")


def test_gate_requires_the_requested_steps():
    """只跑过 --no-maneuver 的快照，不许挡住下一次完整刷新（否则机动性能永远停在旧版）。"""
    st = {"commit": "abc", "version": "1.0",
          "steps": {"candidates": {}, "catalog": {}}}
    assert rfu.covers_steps(st, ("candidates", "catalog"))
    assert not rfu.covers_steps(st, ("candidates", "catalog", "maneuver"))
    assert rfu.covers_steps({"steps": {"maneuver": {}}}, ("maneuver",))


def test_build_skips_a_missile_without_a_command_limit():
    """算不出的弹（没有 reqAccelMax）要**留名**，不能静默消失，也不能拖垮整份产物。

    2.62 的 AAM 集里混着 X-4 这类没有 guidanceAutopilot 的弹 —— 自托管刷新撞到过。
    这里直接把 limits_of 打桩成"对 R-77-1 抛错"，验另一枚照常出曲线、坏的那枚进留名单。
    """
    real = maneuver.limits_of

    def fake(entry, version=None):
        native = str(entry["native"] if isinstance(entry, dict) else entry.native)
        if native == "su_r_77_1":
            raise maneuver.ManeuverError("su_r_77_1: blk 里没有正的 guidanceAutopilot.reqAccelMax")
        return real(entry, version)

    maneuver.limits_of = fake
    try:
        rec = maneuver.build(tier="fast", track_keys="PL-12",
                             missile_keys=["PL-12", "R-77-1"],
                             q_kpa=(10.0,), env_alts=(5000.0,), env_speeds=(300.0,),
                             track_alt_m=(5000.0,), track_speed_ms=(300.0,))
    finally:
        maneuver.limits_of = real
    assert [m["key"] for m in rec["missiles"]] == ["PL-12"], "坏的那枚不该混进 missiles"
    bad = rec["unmeasurable_missiles"]
    assert len(bad) == 1 and bad[0]["native"] == "su_r_77_1", bad
    assert "reqAccelMax" in bad[0]["reason"], "留名要带原因（内核原话）"
    assert any(v is not None for v in rec["missiles"][0]["n_max"])


def test_state_roundtrip(tmp_path):
    path = tmp_path / "state.json"
    assert rfu.load_state(path) == {}, "状态文件不存在时应该是空 dict，不是抛错"
    rfu.save_state({"commit": "abc", "version": "1.0"}, path)
    assert rfu.load_state(path)["commit"] == "abc"
    assert json.loads(path.read_text(encoding="utf-8"))["version"] == "1.0"


def test_check_flags_a_stale_state(tmp_path):
    """check() 要能发现"状态落后"（而不是只核对产物本身）。"""
    _need_datamine()
    stale = tmp_path / "state.json"
    rfu.save_state({"commit": "0" * 40, "version": "0.0.0.0"}, stale)
    assert rfu.check(DATAMINE, "master", state_path=stale) == 2


# ---------------------------------------------------------------- ② 镜像发布


def test_sync_tree_mirrors_and_removes_stale(tmp_path):
    src, dst = tmp_path / "src", tmp_path / "dst"
    (src / "sub").mkdir(parents=True)
    (src / "index.html").write_text("<html>", encoding="utf-8")
    (src / "sub" / "a.json").write_text("{}", encoding="utf-8")
    dst.mkdir()
    (dst / "stale.txt").write_text("old", encoding="utf-8")
    (dst / "index.html").write_text("<html>", encoding="utf-8")

    report = rs.sync_tree(src, dst)
    assert report["verified"] is True
    assert not (dst / "stale.txt").exists(), "多余文件必须删掉（镜像，不是叠加）"
    assert (dst / "sub" / "a.json").read_text(encoding="utf-8") == "{}"
    assert "index.html" in report["unchanged"], "同字节不该重拷"
    assert "sub/a.json" in report["copied"]


def test_sync_tree_never_deletes_git_metadata(tmp_path):
    """镜像发布不许动 .git（worktree 里它是**文件**）与仓库级文件，否则目标仓当场报废。"""
    src, dst = tmp_path / "src", tmp_path / "dst"
    src.mkdir()
    (src / "index.html").write_text("<html>", encoding="utf-8")
    dst.mkdir()
    (dst / ".git").write_text("gitdir: /somewhere\n", encoding="utf-8")
    (dst / "README.md").write_text("keep me", encoding="utf-8")
    (dst / ".gitattributes").write_text("* -text", encoding="utf-8")
    (dst / ".github" / "workflows").mkdir(parents=True)
    (dst / ".github" / "workflows" / "refresh-upstream.yml").write_text("name: x\n", encoding="utf-8")

    rs.sync_tree(src, dst)
    assert (dst / ".git").is_file(), ".git 被删了 = 目标仓报废"
    assert (dst / "README.md").read_text(encoding="utf-8") == "keep me"
    assert (dst / ".gitattributes").is_file()
    assert (dst / ".github" / "workflows" / "refresh-upstream.yml").is_file(), \
        "发布把 workflow 删了 = 把自动刷新自己关掉"


def test_sync_tree_refuses_missing_source(tmp_path):
    with pytest.raises(rs.PublishError):
        rs.sync_tree(tmp_path / "nope", tmp_path / "dst")


def test_sync_tree_rejects_game_data(tmp_path):
    """出站闸门：源目录里混进一个 .blkx 就必须失败（宁可不发）。"""
    src, dst = tmp_path / "src", tmp_path / "dst"
    src.mkdir()
    (src / "x.blkx").write_text("{}", encoding="utf-8")
    with pytest.raises(rs.PublishError):
        rs.sync_tree(src, dst)
    assert not dst.exists()


# ---------------------------------------------------------------- ③ 上游改名折算


def _rocket(rocket: dict) -> bytes:
    return json.dumps({"rocket": rocket}, ensure_ascii=False).encode("utf-8")


def test_normalize_maps_the_2026_renames():
    """2.62 的 selfHomingAutopilot / semiActive 必须折算成内核认的旧名。"""
    raw = _rocket({
        "guidance": {
            "selfHomingAutopilot": {"reqAccelMax": 38.0, "loftEnabled": True},
            "radarSeeker": {"semiActive": False, "band": 8},
        }
    })
    got = upstream.load_blkx.__globals__["_rocket_of"](raw, "synthetic")
    guidance = got["guidance"]
    assert guidance["guidanceAutopilot"]["reqAccelMax"] == 38.0, "旧名没折出来 = 内核 KeyError"
    assert guidance["radarSeeker"]["active"] is True, "semiActive=False 应该折成 active=True"
    assert guidance["selfHomingAutopilot"], "新名要保留（不能把原文抹掉）"


def test_normalize_is_idempotent_and_leaves_old_style_alone():
    old = {"guidance": {"guidanceAutopilot": {"reqAccelMax": 30.0},
                        "radarSeeker": {"active": True}}}
    raw = _rocket(old)
    once = upstream.load_blkx.__globals__["_rocket_of"](raw, "synthetic")
    twice = upstream.load_blkx.__globals__["_normalize"](dict(once))
    assert once["guidance"]["guidanceAutopilot"] == {"reqAccelMax": 30.0}
    assert once["guidance"]["radarSeeker"]["active"] is True
    assert twice["guidance"]["guidanceAutopilot"] == {"reqAccelMax": 30.0}
    assert "selfHomingAutopilot" not in twice["guidance"], "旧数据不该凭空长出 new 键"


# ---------------------------------------------------------------- ④ 产物如实自报


def test_pulse_plan_uses_the_data_version():
    """脉冲规划要按**数据版本**读 blk —— 不传 version 会落到内核默认那一版并只留一条警告。"""
    lim = maneuver.limits_of({"key": "PL-15", "native": "cn_pl15", "label": "PL-15"})
    want = solver.resolve_version(None)
    assert lim.version == want
    seen = []
    real = solver.first_pulse_only

    def spy(missile, version=None):
        seen.append((missile, version))
        return real(missile, version)

    solver.first_pulse_only = spy
    try:
        maneuver.measure_envelope(lim, alts=(5000.0,), speeds=(300.0,), q_kpa=(10.0,))
    finally:
        solver.first_pulse_only = real
    assert seen, "包线取样没调 first_pulse_only？"
    assert seen[0][0] == "cn_pl15"
    assert seen[0][1] == want, "没把数据版本传下去 = 读的是另一版的脉冲结构"


def test_track_workers_carry_the_data_version():
    """进程池子任务必须带**数据版本**（不带就会落到内核默认 2.59：本机静默用错数据、云端直接报错）。"""
    seen = {}
    real = maneuver.limits_of

    def fake(entry, version=None):
        seen["version"] = version
        raise RuntimeError("stop-here")

    maneuver.limits_of = fake
    try:
        with pytest.raises(RuntimeError):
            maneuver._pair_worker(("PL-12", "cn_pl12", 5000.0, 300.0, "2.62.0.21"), "fast")
    finally:
        maneuver.limits_of = real
    assert seen["version"] == "2.62.0.21", "子任务没把数据版本传下去 = 用错版本的 blk"


def test_track_pool_registers_the_version_in_each_worker():
    """给了数据版本的池任务要带 initializer 参数（spawn 下子进程才登记得上）。"""
    items = [("PL-12", "cn_pl12", 5000.0, 300.0, "2.62.0.21")]
    assert maneuver._pool_init_args(items, ("dm", "2.62.0.21")) == \
        ("2.62.0.21", "dm", "2.62.0.21")
    # 没有版本 / 没有来源 ⇒ 不初始化（保持旧行为：用内核自带数据）
    assert maneuver._pool_init_args(items, None) == ()
    assert maneuver._pool_init_args([("PL-12", "cn_pl12", 5000.0, 300.0, "")], ("dm", "x")) == ()

def _small_build_kwargs():
    return dict(tier="fast", missile_keys=["PL-12", "R-77-1"], track_keys=["PL-12"],
                q_kpa=(30.0,), env_alts=(5000.0,), env_speeds=(300.0,),
                track_alt_m=(5000.0,), track_speed_ms=(300.0,))


def test_maneuver_cache_reuses_unchanged_missiles(tmp_path):
    """同一份输入、同一份缓存 ⇒ 第二次**一次仿真都不跑**（这就是"无 diff 有缓存不重算"）。"""
    kw = _small_build_kwargs()
    first = maneuver.build(cache_dir=tmp_path, **kw)
    assert (tmp_path / "cn_pl12.json").is_file(), "缓存文件没落盘"
    real_env, real_pairs = maneuver.measure_envelope, maneuver._run_pairs

    def boom(*_a, **_k):
        raise AssertionError("缓存命中却还在跑仿真")

    maneuver.measure_envelope = boom
    maneuver._run_pairs = boom
    try:
        second = maneuver.build(cache_dir=tmp_path, **kw)
    finally:
        maneuver.measure_envelope, maneuver._run_pairs = real_env, real_pairs
    assert [m["key"] for m in second["missiles"]] == [m["key"] for m in first["missiles"]]
    assert len(second["tracks"]) == len(first["tracks"]) == 1
    assert second["tracks"][0]["radius_m"] == first["tracks"][0]["radius_m"]


def test_maneuver_cache_invalidates_when_the_missile_changes(tmp_path):
    """这枚弹的 blk 变了 ⇒ 指纹变 ⇒ 只该重算受影响的那些。"""
    import copy
    kw = _small_build_kwargs()
    maneuver.build(cache_dir=tmp_path, **kw)
    real_profile = maneuver.solver.profile
    real_env = maneuver.measure_envelope
    recomputed = []

    def changed(native, version=None):
        prof = copy.deepcopy(real_profile(native, version))
        prof["mass"] = float(prof["mass"]) + 1.0
        return prof

    def spy(lim, **kwargs):
        recomputed.append(lim.native)
        return real_env(lim, **kwargs)

    maneuver.solver.profile = changed
    maneuver.measure_envelope = spy
    try:
        maneuver.build(cache_dir=tmp_path, **kw)
    finally:
        maneuver.solver.profile = real_profile
        maneuver.measure_envelope = real_env
    assert "cn_pl12" in recomputed, "blk 变了却复用了旧缓存"


def test_scenes_carry_the_data_version():
    """包线取样与转弯轨迹的 scene 必须写**数据版本**，不是内核自报版本。

    scene_simulate 是按 s['version'] 调 load_profile 的：写 2.59 就等于永远拿 2.59 的 blk 算，
    而产物却自称用 2.62（本机看不出异样，云端没有 2.59 数据时直接报错）。
    """
    seen = []
    cls_versions = []

    class DummyMissile:
        def __init__(self, *a, **k):
            pass

    class FakeWT:
        VERSION = "2.59.0.28"

        def missile_class(self, version):
            cls_versions.append(version)
            return DummyMissile

        def scene_simulate(self, raw, cls, python_kernel=True):
            seen.append(raw["version"])
            return {}, {}, []

    real_load = maneuver.solver.load_solver
    real_pulse = maneuver.solver.first_pulse_only
    maneuver.solver.load_solver = lambda: FakeWT()
    maneuver.solver.first_pulse_only = lambda missile, version=None: None
    try:
        lim = maneuver.Limits(key="PL-12", label="PL-12", native="cn_pl12",
                              sl_m2=0.43, cy_peak=1.0, n_cmd=38.0, m_dry=132.0,
                              version="2.62.0.21")
        maneuver._sample_envelope(lim, (5000.0,), (300.0,), 3.0)
        maneuver.track(lim, +1.0, alt_m=5000.0, speed_ms=300.0, duration_s=3.0, tier="standard")
    finally:
        maneuver.solver.load_solver = real_load
        maneuver.solver.first_pulse_only = real_pulse
    assert seen == ["2.62.0.21", "2.62.0.21"], seen
    # 类也要按数据版本造，否则内核校验 native.version == scene['version'] 会直接报错
    assert cls_versions == ["2.62.0.21", "2.62.0.21"], cls_versions


def test_maneuver_product_reports_the_data_version():
    """机动产物要如实写 data_version / timing_basis（自托管按上游重算时不能冒充 2.59）。"""
    rec = maneuver.build(tier="fast", track_keys="PL-12", missile_keys=["PL-12"],
                         q_kpa=(10.0,), env_alts=(5000.0,), env_speeds=(300.0,),
                         track_alt_m=(5000.0,), track_speed_ms=(300.0,))
    assert rec["schema"] == maneuver.SCHEMA == 3
    block = rec["solver"]
    assert block.get("data_version") == solver.identity().get("data_version")
    assert block.get("timing_basis") == solver.identity().get("timing_basis")
