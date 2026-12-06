# -*- coding: utf-8 -*-
"""上游 Datamine 数据接入 + 内核版本通道的判据（2026-12-04）。

用户口径：「将自研内核的门禁去掉，同时启用静态站的链接机制确保远射性能表始终最新」；
红线：「仓库与分发包里一个游戏数据字节都不许有，只允许引用上游 Datamine」。
放开版本门禁之后，必须把下面六件事钉死，否则全是「看起来一切正常」：

1. **登记过的版本真的参与解算**：`solver.run(..., version=…)` 读的是那一版 blk，产物的
   `data_version` / `resource` 跟着变（不是"只登记、解算还读旧的"）；
2. **未登记的版本明确拒绝**：不回落 2.59、不猜；
3. **如实标注**：`identity()` 同时给 `version`（内核自报 = 物理常量/步长的取证口径）、
   `timing_basis`（步长依据）与 `data_version`（这份数来自哪版数据）—— 三件事分开写；
4. **「登记了 2.61 却在算 2.59」不可能悄悄发生**：登记过别的版本时没传 `version` 要告警一次，
   而且用 2.61 建的目录**不许自称** 2.59（`catalog.verify` 拒收）；
5. **缓存键区分数据版本**：同一个场景在两版 blk 上是两条弹道，键里不带版本就会互相冒充；
6. **登记是一次批量取**（`git cat-file --batch`），不是逐个 `git show`：后者实测 639 个文件
   **294.9 s**（每个进程约 0.46 s），前者同一个 tag 1~2 s。

需要本地 Datamine 检出的那几条用环境变量 `MSIM_DATAMINE` 指向（与 `test_derive` 同一口径），
没设就跳过；**判据全程不联网**（只读本地 git tag）。本机跑法：

    MSIM_DATAMINE=E:/WT/War-Thunder-Datamine python tests/run_tests.py -k upstream
"""
from __future__ import annotations

import os
import sys
import warnings
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from missile_sim import catalog, engine, pool, solver, upstream  # noqa: E402
from missile_sim.spec import VERSION_28, Scaling, Scene  # noqa: E402

#: 判据用的上游 tag（本地 Datamine 检出里带着全部历史 tag，所以不用联网）。
TAG = "2.61.0.64"

#: 本地 Datamine clone（判据只读它；没有就跳过需要真数据的几条）。
_dm = os.environ.get("MSIM_DATAMINE", "")
DATAMINE = Path(_dm) if _dm else None
_NO_DATAMINE = DATAMINE is None or not DATAMINE.is_dir()


def _need_upstream() -> None:
    """跳过条件：没有本地 Datamine 检出 / 检出里没有那个 tag。"""
    if _NO_DATAMINE:
        pytest.skip("没设 MSIM_DATAMINE（本地 Datamine 检出），跳过需要真数据的判据")
    try:
        upstream._git(DATAMINE, "cat-file", "-e", TAG + "^{commit}")
    except Exception:                                            # noqa: BLE001
        pytest.skip("本地 Datamine 里没有 tag " + TAG)


def _register(only):
    return upstream.register_git_ref(DATAMINE, TAG, TAG, only=only)


# --------------------------------------------------------------- ① 登记即生效


def test_registered_version_really_drives_the_solver():
    """登记 2.61 的数据之后，`solver.run(version=…)` 必须真的读它。

    判据两头都要：产物自报 `data_version == 2.61.0.64`，且 PL-12 在 2.61 与 2.59 上跑出
    **逐位相同**的弹道（两份 blk 的武器参数相同，步长依据仍是 .28 ⇒ 物理完全相同）。
    只断言"能跑通"是不够的 —— 静默读旧数据也能跑通。
    """
    _need_upstream()
    base = solver.run(Scene(), missile="cn_pl12", tier="standard")
    assert base.ok, base.error
    assert base.data_version == VERSION_28
    try:
        names = _register(["cn_pl12"])
        assert names == ("cn_pl12",), names
        new = solver.run(Scene(), missile="cn_pl12", tier="standard", version=TAG)
    finally:
        assert upstream.unregister(TAG) is True
    assert new.ok, new.error
    assert new.data_version == TAG
    assert new.resource == "wt-missile/%s+%s" % (TAG, new.backend)
    assert new.t_end == base.t_end
    assert new.v_impact == base.v_impact
    assert new.max_alt_m == base.max_alt_m


def test_profile_reads_the_registered_blk_not_the_vendored_one():
    """`profile(native, version)` 取到的必须是上游那份（出处字段与弹重）。"""
    _need_upstream()
    try:
        _register(["cn_pl12"])
        params = solver.profile("cn_pl12", TAG)
        ident = solver.profile_identity("cn_pl12", TAG)
    finally:
        upstream.unregister(TAG)
    assert float(params["mass"]) == 198.0
    assert ident["resource"] == "upstream/%s/cn_pl12" % TAG
    assert ident["timing_basis"] == VERSION_28       # 数据是新的，步长依据仍是 .28 的取证口径
    assert ident["version"] == TAG


# --------------------------------------------------------------- ② 未登记必须拒绝


def test_unregistered_version_is_refused_instead_of_falling_back():
    """没登记过的版本**明确拒绝**：`run` 返回失败、`profile` 抛 —— 都不许回落 2.59。"""
    shot = solver.run(Scene(), missile="cn_pl12", tier="standard", version="9.9.9.9")
    assert not shot.ok
    assert "未登记的数据版本" in shot.error
    assert "9.9.9.9" in shot.error
    with pytest.raises(solver.SolverUnavailable):
        solver.profile("cn_pl12", "9.9.9.9")
    with pytest.raises(ValueError):
        upstream.unregister(VERSION_28)              # 内核自带那一版不许撤


# --------------------------------------------------------------- ③ 三件事分开写


def test_identity_separates_version_timing_basis_and_data_version():
    """`version`（内核自报）/ `timing_basis`（步长依据）/ `data_version`（数据来路）三件事。"""
    ident = solver.identity()
    assert ident["version"] == VERSION_28
    assert ident["timing_basis"] == VERSION_28
    assert ident["data_version"] == VERSION_28
    assert ident["data_version"] == solver.resolve_version(None)


def test_scenario_dict_no_longer_hard_codes_the_default_version():
    """源码级反证：`scenario_dict` 里那个写死的 `"version": VERSION_28` 必须已消失。

    这就是上一轮最要紧的静默故障 —— 登记了 2.61，所有解算却仍然读 2.59，而结果看起来正常。
    """
    src = (ROOT / "src" / "missile_sim" / "solver.py").read_text(encoding="utf-8")
    assert '"version": VERSION_28' not in src
    assert '"version": resolve_version(version)' in src
    raw = solver.scenario_dict(Scene(), missile="cn_pl12", version=VERSION_28)
    assert raw["version"] == VERSION_28


# --------------------------------------------------------------- ④ 不可能悄悄发生


def test_default_path_is_loud_once_a_new_version_is_registered():
    """登记了新版本之后，不传 version 的解算**必须**告警一次（默认仍走内核自带版本）。"""
    _need_upstream()
    try:
        _register(["cn_pl12"])
        solver._WARNED_DEFAULT_VERSION.clear()
        with warnings.catch_warnings(record=True) as got:
            warnings.simplefilter("always")
            first = solver.run(Scene(), missile="cn_pl12", tier="standard")
            second = solver.run(Scene(), missile="cn_pl12", tier="standard")
    finally:
        solver._WARNED_DEFAULT_VERSION.clear()
        upstream.unregister(TAG)
    assert first.ok and second.ok
    assert first.data_version == VERSION_28           # 不自作主张换版本
    msgs = [str(w.message) for w in got if issubclass(w.category, RuntimeWarning)]
    hits = [m for m in msgs if "没有显式传 version" in m]
    assert hits, msgs
    assert TAG in hits[0]
    assert len(hits) == 1, "同一条静默路径只该告一次，不是每个格点刷屏"


def test_catalog_cannot_pretend_to_be_another_version():
    """用 2.61 建的目录必须自报 `data_version=2.61.0.64`；拿 2.59 去校验必须拒收。"""
    _need_upstream()
    only = [e.native for e in pool.POOL]
    try:
        _register(only)
        rec = catalog.build(TAG)
        catalog.verify(rec, version=TAG, full=False)          # 同一版：过
        with pytest.raises(catalog.CatalogError):
            catalog.verify(rec, version=VERSION_28, full=False)   # 冒充 2.59：必须红
    finally:
        upstream.unregister(TAG)
    assert rec["solver"]["data_version"] == TAG
    assert rec["solver"]["version"] == VERSION_28             # 内核自报版本没变（物理常量没变）
    assert rec["solver"]["timing_basis"] == VERSION_28
    row = {m["native"]: m for m in rec["missiles"]}["cn_pl12"]
    assert row["metadata_version"] == VERSION_28              # 元信息仍取自内核那一版
    assert row["resource"] == "upstream/%s/cn_pl12" % TAG


# --------------------------------------------------------------- ⑤ 缓存键


def _scaling():
    return Scaling(dv_target=1000.0, bc_target=3000.0, dv_blk=1000.0,
                   bc_blk=3000.0, thrust_scale=1.0, cx_scale=1.0)


def test_cache_key_separates_data_versions():
    """同一个场景在两版 blk 上是两条弹道 ⇒ 缓存键必须不同（否则拿旧结果冒充新数据）。"""
    sc = Scene()
    a = engine.cache_key(sc, "cn_pl12", _scaling(), "standard", version=VERSION_28)
    b = engine.cache_key(sc, "cn_pl12", _scaling(), "standard", version=TAG)
    same = engine.cache_key(sc, "cn_pl12", _scaling(), "standard", version=VERSION_28)
    assert a != b
    assert a == same
    assert engine.CACHE_SCHEMA >= 8, "键语义变了却没递增 CACHE_SCHEMA（会命中语义不同的旧结果）"


# --------------------------------------------------------------- ⑥ 批量取


def test_registration_uses_one_batch_process_not_one_git_show_per_file():
    """`register_git_ref` 取 blob 只起**一次** `git cat-file --batch`，不再逐个 `git show`。

    反证口径：把 `_git` 包起来数调用。如果谁把实现改回"每个文件一次 git show"，
    这里的调用次数会跟着文件数涨 ⇒ 立刻红。
    """
    _need_upstream()
    calls = []
    real = upstream._git

    def counting(repo, *args):
        calls.append(args)
        return real(repo, *args)

    upstream._git = counting
    try:
        names = _register(["cn_pl12", "cn_pl15"])
    finally:
        upstream._git = real
        upstream.unregister(TAG)
    assert names == ("cn_pl12", "cn_pl15"), names
    subcommands = [str(a[0]) for a in calls]
    assert subcommands == ["ls-tree"], subcommands     # 只有列目录那一次；取 blob 走 cat-file


def test_batch_reader_returns_every_requested_blob():
    """`load_blkx_many_from_ref` 一次取回全部；取不到的**不出现在结果里**（不猜）。"""
    _need_upstream()
    names = upstream.list_rockguns(DATAMINE, TAG)[:3]
    blobs = upstream.load_blkx_many_from_ref(DATAMINE, TAG, names)
    assert sorted(blobs) == sorted(names)
    assert all(raw.startswith(b"{") for raw in blobs.values())
    missing = upstream.load_blkx_many_from_ref(DATAMINE, TAG, ["no_such_missile.blkx"])
    assert missing == {}