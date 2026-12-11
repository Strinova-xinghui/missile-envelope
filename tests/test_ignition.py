# -*- coding: utf-8 -*-
"""双脉冲点火调度的判据（用户 2026-12-01 定稿口径）。

- 第一道锁：age >= startTimeMin（硬门限）
- 第二道锁：speed<velocityMin 或 closing<targetClosureRateMin 或 tgo<timeToHitMin（OR）
- 两道锁同时通过才点火
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from missile_sim import ignition                      # noqa: E402


def _rule(**kw):
    base = dict(motor="propulsion1", start_time_min=6.0)
    base.update(kw)
    return ignition.IgnitionRule(**base)


def test_first_lock_is_a_hard_time_gate():
    """第一道锁：时间不到，第二道锁全满足也不点火。"""
    r = _rule(velocity_min=999.0)
    assert not r.satisfied(age_s=5.99, speed_ms=100.0, closing_ms=1.0, tgo_s=1.0)
    assert r.satisfied(age_s=6.00, speed_ms=100.0, closing_ms=1.0, tgo_s=1.0)


def test_second_lock_is_or_not_and():
    """第二道锁是 OR，不是 AND。写成 AND 会让 PL-15 永远不点火。"""
    r = _rule(velocity_min=285.0, closure_min=200.0, tgo_min=10.0)
    # tgo 严格小于才触发（实测 PL-15 是 9.98，不是边界上的 10.0）
    assert not r.satisfied(age_s=32.42, speed_ms=865.7, closing_ms=1156.0, tgo_s=10.0)
    assert r.satisfied(age_s=32.42, speed_ms=865.7, closing_ms=1156.0, tgo_s=9.98)
    assert r.satisfied(age_s=20.0, speed_ms=100.0, closing_ms=1156.0, tgo_s=30.0)
    assert r.satisfied(age_s=20.0, speed_ms=900.0, closing_ms=50.0, tgo_s=30.0)
    assert not r.satisfied(age_s=20.0, speed_ms=900.0, closing_ms=1156.0, tgo_s=30.0)


def test_rules_of_rejects_ramjet_cruise():
    """冲压巡航不属条件点火，rules_of 必须拒绝。"""
    pa = {"propulsion0": {}, "propulsion1": {"cruiseVelocity": 3600.0,
                                            "cuiseVelocityDiffMax": 1000.0,
                                            "startTimeMin": 2.5}}
    rules, note = ignition.rules_of(pa)
    assert not rules, rules
    assert note, note


def test_rules_of_skips_empty_motors():
    """propulsion0: {} 是空规则，不该进 rules。"""
    pa = {"propulsion0": {}, "propulsion1": {"startTimeMin": 6.0, "velocityMin": 285.0}}
    rules, note = ignition.rules_of(pa)
    assert note is None
    assert len(rules) == 1 and rules[0].motor == "propulsion1"


def test_closing_and_tgo_are_computed_from_range():
    """closing/tgo 从 range 现算，不接近时 tgo 是 None。"""
    rows = [{"t": 0.0, "range": 1000.0, "v": 300.0},
            {"t": 1.0, "range": 900.0, "v": 300.0}]
    out = ignition.closing_and_tgo(rows)
    assert out[0]["closing"] is None and out[0]["tgo"] is None
    assert abs(out[1]["closing"] - 100.0) < 1e-9
    assert abs(out[1]["tgo"] - 9.0) < 1e-9
    still = ignition.closing_and_tgo([{"t": 0.0, "range": 100.0}, {"t": 1.0, "range": 100.0}])
    assert still[1]["closing"] == 0.0 and still[1]["tgo"] is None


def test_find_ignition_matches_the_pl15_case():
    """PL-15 真实型判：只有 tgo 会触发，时刻合理。"""
    r = _rule(velocity_min=285.0, closure_min=200.0, tgo_min=10.0)
    rows = []
    for i in range(0, 400):
        t = i * 0.1
        rows.append({"t": t, "range": 50000.0 - 1150.0 * t, "v": 900.0})
    t, why = ignition.find_ignition(rows, r)
    assert t is not None, why
    assert "tgo" in why, why
    assert 33.0 < t < 34.5, (t, why)


# ------------------------------------------------------- 与统一入口的接口

def test_motor_blocks_are_numerically_ordered():
    """发动机块按**数字序**排：字符串排序会把 propulsion10 排到 propulsion2 前面。"""
    prof = {"propulsion2": {}, "propulsion10": {}, "propulsion1": {},
            "mass": 1.0, "guidance": {}}
    assert ignition.motor_blocks(prof) == ("propulsion1", "propulsion2", "propulsion10")
    assert ignition.motor_blocks({}) == ()


def test_plan_two_pass_honours_given_start_times():
    """场景已给定点火时刻 ⇒ 直接照用，不做两遍法（外壳不许覆盖用户的显式输入）。"""
    prof = {"propulsion0": {}, "propulsion1": {},
            "guidance": {"propulsionAutopilot": {"propulsion1": {"startTimeMin": 6.0}}}}
    called = []
    plan = ignition.plan_two_pass(prof, lambda p: called.append(p) or [],
                                  scene_start_times=(0.0, 12.5))
    assert plan["status"] == "given", plan
    assert plan["start_times"] == [0.0, 12.5]
    assert not called, "已给定时刻时不该再跑第一遍"


def test_find_ignition_returns_none_when_never_satisfied():
    """反证：条件永不满足时必须报未触发，不能猜时刻。"""
    # 速度门限设得比实际速度**低**，另外两项也不设 —— 那样就没有任何分支能触发
    r = _rule(velocity_min=1.0)
    rows = [{"t": i * 0.1, "range": 50000.0 - 100.0 * i, "v": 900.0} for i in range(100)]
    t, why = ignition.find_ignition(rows, r)
    assert t is None and "未触发" in why, (t, why)
