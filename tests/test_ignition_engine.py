# -*- coding: utf-8 -*-
"""双脉冲：`solver.run()` 统一入口的行为判据（用户 2026-12-01 口径）。

三条主线：

* **传统派不受影响** —— 没有 `propulsionAutopilot` 的弹必须**逐位**等于从前的结果，
  并且一次额外解算都不做（`ignition_rules()` 为空 ⇒ 直接走一遍）；
* **双脉冲真的自动调度** —— PL-15 走两遍法，点火时刻由三道锁求出，结果与关掉调度**不同**；
* **反证** —— 关掉调度必须回到串行点火，说明这两条路确实是不同的物理，缓存键也得分开。
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for _p in (ROOT / "src", ROOT / "tests"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import _vendor_data  # noqa: E402
from missile_sim import engine, solver  # noqa: E402
from missile_sim.spec import Scaling, Scene  # noqa: E402

pytestmark = pytest.mark.skipif(not _vendor_data.ready(), reason=_vendor_data.missing_reason())

GOLD_T_HIT = 45.1861          # PL-12 金标（docs/NEW-SOLVER-HANDOFF.md §4）
PL15 = "cn_pl15"


@pytest.fixture(scope="module")
def pl15():
    return solver.run(Scene(), missile=PL15, tier="fast", want_cpa=False)


# --------------------------------------------------- ① 传统派：一个字节都不许变


def test_plain_missile_has_no_ignition_rules():
    """没有 propulsionAutopilot 的弹 ⇒ 规则为空 ⇒ run() 直接走一遍。"""
    for native in ("cn_pl12", "us_aim_120c_5", "r_darter"):
        assert solver.ignition_rules(native) == (), native
        assert solver.motor_blocks(native) == (), native


def test_plain_missile_result_is_bit_identical_to_gold():
    """传统弹的结果必须还是金标值 —— 统一入口不许给它们引入任何偏移。"""
    shot = solver.run(Scene(), missile="cn_pl12", tier="fast", want_cpa=False)
    assert shot.ok, shot.error
    assert abs(shot.t_hit - GOLD_T_HIT) < 1e-3, shot.t_hit
    assert shot.ignition is None, "传统弹不该有调度记录"


def test_plain_missile_costs_no_extra_solve():
    """传统弹：`run()` 只能解算**一次**（两遍法不许误伤到单脉冲弹）。"""
    calls = []
    orig = solver._simulate

    def spy(*a, **kw):
        calls.append(1)
        return orig(*a, **kw)

    old = solver._simulate
    solver._simulate = spy
    try:
        shot = solver.run(Scene(), missile="cn_pl12", tier="fast", want_cpa=False)
    finally:
        solver._simulate = old
    assert shot.ok, shot.error
    assert len(calls) == 1, f"传统弹被解算了 {len(calls)} 次（应当只有 1 次）"


# --------------------------------------------------- ② 双脉冲：真的自动调度


def test_pl15_schedules_the_second_pulse(pl15):
    """PL-15 走两遍法：`Shot.ignition` 记录点火时刻与触发原因。"""
    assert pl15.ok, pl15.error
    plan = pl15.ignition
    assert plan and plan["status"] == "ok", plan
    starts = plan["start_times"]
    assert len(starts) == 2 and starts[0] == 0.0, starts
    # 第一道锁是 startTimeMin=6：点火不可能早于 6 s
    assert starts[1] >= 6.0, starts
    # 第二脉冲确实在时域里点着了（不是被推迟到 600 s 那个哨兵值）
    assert starts[1] < 120.0, starts
    why = " ".join(f["why"] for f in plan["fired"])
    assert why, plan


def test_pl15_ignition_changes_the_trajectory(pl15):
    """反证：关掉调度 ⇒ 回到内核默认串行点火 ⇒ **结果不同**。

    这正是缓存键必须带 `ignition` 的原因：两条路是不同物理，共用键会互相污染。
    """
    serial = solver.run(Scene(), missile=PL15, tier="fast", want_cpa=False,
                        ignition=False)
    assert serial.ok, serial.error
    assert serial.ignition is None
    assert abs(serial.t_hit - pl15.t_hit) > 1.0, \
        f"两条路给出同一个 t_hit（{serial.t_hit}），调度没生效"


def test_pl15_second_pulse_fires_later_than_the_first(pl15):
    """双脉冲的点火时刻必须**严格晚于**第一脉冲的点火（0 s）。"""
    starts = pl15.ignition["start_times"]
    assert starts[1] > starts[0]


def test_given_start_times_are_not_overwritten():
    """场景里已给定的 `motor_start_times_s` 外壳**不许覆盖**（复现/钉死用）。"""
    shot = solver.run(Scene(motor_start_times_s=(0.0, 40.0)), missile=PL15,
                      tier="fast", want_cpa=False)
    assert shot.ok, shot.error
    assert shot.ignition and shot.ignition["status"] == "given", shot.ignition
    assert shot.ignition["start_times"] == [0.0, 40.0]


# --------------------------------------------------- ③ 缓存键与场景序列化


def _scaling() -> Scaling:
    return Scaling(dv_target=900.0, bc_target=3000.0, dv_blk=900.0, bc_blk=3000.0,
                   thrust_scale=1.0, cx_scale=1.0)


def test_cache_key_separates_ignition_modes():
    """`ignition` 与点火时刻都必须进缓存键。"""
    sc, scaling = Scene(), _scaling()
    base = engine.cache_key(sc, PL15, scaling, "fast")
    assert base != engine.cache_key(sc, PL15, scaling, "fast", ignition=False)
    a = engine.cache_key(Scene(motor_start_times_s=(0.0, 30.0)), PL15, scaling, "fast")
    b = engine.cache_key(Scene(motor_start_times_s=(0.0, 40.0)), PL15, scaling, "fast")
    assert a != b


def test_thrust_scale_reaches_the_propulsion_blocks():
    """推力乘数必须打到 `propulsionN.impulseM.force` 上 —— 否则是**静默 no-op**。

    `_apply()` 原来只乘 `force`/`force1`，而双脉冲那族一个都没有这两个键 ⇒
    ΔV 拉到 1200 与标称 889 给出**逐位相同**的 t_hit（实测），而页面上完全看不出来。
    """
    from missile_sim import mapping

    m = mapping.BlkMetrics(dv=889.66, bc=2664.9, dry_kg=138.0, cxk=1.6,
                           caliber_m=0.203, sd_m2=0.032365, two_stage=True,
                           fu1=45.0, fu2=15.0, isp1=234.7, isp2=293.3)
    strong = mapping.scaling_for(1200.0, 2664.9, m)
    assert strong.thrust_scale > 1.3, strong.thrust_scale

    base = solver.run(Scene(), missile=PL15, tier="fast", want_cpa=False)
    scaled = solver.run(Scene(), missile=PL15, scaling=strong, tier="fast", want_cpa=False)
    assert base.ok and scaled.ok, (base.error, scaled.error)
    assert abs(scaled.t_hit - base.t_hit) > 1.0, (
        f"推力乘数没生效：标称 {base.t_hit:.3f} vs 加力 {scaled.t_hit:.3f}")


def test_scene_keeps_motor_start_times_through_the_process_boundary():
    """`as_dict()` / `from_dict()` 必须透传点火时刻。

    ⚠ 漏了这一个键，进程池里的子进程会退回串行点火，而结果**看起来一切正常**。
    """
    sc = Scene(motor_start_times_s=(0.0, 31.5))
    back = Scene.from_dict(sc.as_dict())
    assert back.motor_start_times_s == (0.0, 31.5)
    assert Scene.from_dict(Scene().as_dict()).motor_start_times_s is None


def test_scene_check_rejects_out_of_range_start_times():
    """内核把点火时刻夹在 [0, 600]；场景自检要在**提交前**就拒收越界值。"""
    assert Scene(motor_start_times_s=(0.0, 601.0)).check()
    assert Scene(motor_start_times_s=(0.0, -1.0)).check()
    assert not Scene(motor_start_times_s=(0.0, 600.0)).check()
