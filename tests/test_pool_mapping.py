# -*- coding: utf-8 -*-
"""弹池与映射层回归：ΔV/BC 黄金值、输入解析、ΔV·BC ↔ 乘数往返。

**这一层不跑求解器**，所以可以放心地把 11 型全量核对一遍（约 1~2 s）。
散点用的 ΔV/BC 如果和求解器物理不同源，整张图就是错的 —— 所以这里是硬门槛。
"""

from __future__ import annotations

import math

import pytest

from missile_sim import mapping, pool
from missile_sim.spec import velocity_vector

#: 黄金值：`results/missile_standards.json` 的 `impulse.dv/bc`（2026-09-27 核对**逐值一致**）。
#: 改这里之前先问自己：是 vendor 的 blk 变了，还是公式变了？
GOLD = {
    "120A": (820.47, 3609.0),
    "120C": (897.39, 3624.0),
    "120D": (891.29, 3653.8),
    "MICA": (946.99, 2636.0),
    "AAM-4": (826.28, 3683.9),
    "PL-12": (932.57, 3078.1),
    "PL-12A": (989.08, 3245.9),
    "R-77": (965.66, 2568.8),
    "R-77-1": (1099.53, 2705.6),
    "Derby": (932.81, 2567.0),
    "R-Darter": (913.89, 2631.2),
}

#: 11 型现算一次就够（每次都要读 blk + 套公式）。
_POINTS = {}


@pytest.fixture(scope="module")
def points():
    if not _POINTS:
        for p in pool.points():
            _POINTS[p.key] = p
    return _POINTS


# --------------------------------------------------------------- 弹池结构


def test_pool_has_eleven_unique_entries():
    assert len(pool.POOL) == 11
    keys = pool.names()
    assert len(set(keys)) == 11
    natives = [e.native for e in pool.POOL]
    assert len(set(natives)) == 11, "vendor 预设名不能重复"


def test_default_standard_is_pl12():
    assert pool.standard_entry().key == "PL-12"
    assert pool.standard_entry("R-77-1").native == "su_r_77_1"


def test_resolve_is_case_and_separator_insensitive():
    assert pool.resolve("pl-12").key == "PL-12"
    assert pool.resolve("PL_12").key == "PL-12"
    assert pool.resolve(" r-77-1 ").key == "R-77-1"
    assert pool.resolve("mica").key == "MICA"


def test_resolve_unknown_raises_and_suggests():
    with pytest.raises(pool.PoolError):
        pool.resolve("AIM-9X")
    try:
        pool.resolve("PL-12B")
    except pool.PoolError as exc:
        assert "PL-12" in str(exc), "应该给出最接近的建议"


def test_resolve_many_accepts_string_and_dedupes_keeping_order():
    got = pool.resolve_many("R-77-1, 120A,R-77-1")
    assert [e.key for e in got] == ["R-77-1", "120A"]
    assert [e.key for e in pool.resolve_many(None)] == pool.names()
    assert [e.key for e in pool.resolve_many("")] == pool.names()
    with pytest.raises(pool.PoolError):
        pool.resolve_many("  ")


def test_points_follows_user_order(points):
    got = [p.key for p in pool.points("R-77-1,120A")]
    assert got == ["R-77-1", "120A"]


# --------------------------------------------------------------- 黄金值


def test_every_pool_missile_matches_authoritative_table(points):
    """现算值 vs 权威表 —— 这是"散点与求解器同源"的证据。"""
    assert set(points) == set(GOLD), "弹池成员与黄金表不一致"
    bad = []
    for key, (dv, bc) in GOLD.items():
        p = points[key]
        if not math.isclose(p.dv, dv, rel_tol=1e-4) or not math.isclose(p.bc, bc, rel_tol=1e-4):
            bad.append(f"{key}: 现算 {p.dv:.2f}/{p.bc:.1f} vs 权威 {dv}/{bc}")
    assert not bad, "ΔV/BC 与权威表不一致：\n  " + "\n  ".join(bad)


def test_two_stage_flags(points):
    """二阶装药的型号必须被识别出来（`massEnd1` 存在）—— 这是曾算错的那个坑。"""
    two = {k for k, p in points.items() if p.two_stage}
    assert two, "至少要有一型是两级的，否则说明 staging 判定失效"
    assert "120A" in two or "PL-12" in two


# --------------------------------------------------- 两种发动机写法的自适应
#
# 2026-12-04 用户口径：**内核要能自适应算双脉冲与普通两种输入的三要素**（ΔV / β=BC / γ），
# 只要它确实能用这三个数量化。下面这组就是那条口径的判据。

#: `propulsion*` 多脉冲族的黄金值（2.59.0.28 内核 blk 现算）。
#: ⚠ **PL-15 与社区名录对不上是版本差，不是算错**：本内核是 2.59.0.28（198 kg、
#: 34500 N×3.0 s + 17250 N×2.5 s ⇒ 889.66），而 2.6x 把它重做成 210 kg、
#: 28750 N×6.0 s + 23000 N×1.6 s ⇒ 1306.36。同一套公式，数据源版本不同。
#: **AIM-54 系则是逐位对上的**（我们 1005.95 / 1005.31，名录同为 1005.95 / 1005.31）。
PROPULSION_GOLD = {
    "cn_pl15": (889.66, 2664.9, 138.0, 2),
    "us_aim_54a": (1005.95, 2484.6, 283.3, 1),
    "us_aim_54b": (1005.95, 2484.6, 283.3, 1),
    "us_aim_54c": (1005.31, 2486.6, 283.5, 1),
    "us_aim_54c_plus": (1005.31, 2486.6, 283.5, 1),
}


def test_propulsion_family_yields_the_three_elements():
    """`propulsion*` 族必须能算出 **ΔV / BC / 干重** 三要素（以前直接抛 MetricsError）。"""
    from missile_sim import solver

    for native, (dv, bc, dry, n_segs) in PROPULSION_GOLD.items():
        prof = solver.profile(native)
        m = mapping.blk_metrics(prof)
        assert m.dv == pytest.approx(dv, rel=1e-4), native
        assert m.bc == pytest.approx(bc, rel=1e-4), native
        # dry 用 1e-3：黄金值是 4 位有效数的**记录值**（283.3 vs 真值 283.269），
        # ΔV/BC 那两项仍按 1e-4 咬死。
        assert m.dry_kg == pytest.approx(dry, rel=1e-3), (native, m.dry_kg)
        stages = mapping.stages_of(prof)
        assert len(stages) == n_segs, (native, stages)
        # 形状契约：每段 (m_start, m_end, force, time)，质量必须逐段严格递减且为正
        for a, b, _f, _t in stages:
            assert b > 0 and a > b, (native, a, b)


def test_propulsion_family_has_a_third_coordinate_too():
    """三要素里的 **γ（乃至 β–ginv 平面的 ginv）** 也必须能算 —— 只有 ΔV/BC 不算"量化"。"""
    from missile_sim import bg, solver

    for native in PROPULSION_GOLD:
        point = bg.point_of(_Entry(native))
        assert point.dry_kg > 0 and point.gamma > 0 and point.beta > 0, native
        assert bg.ginv_of(point.gamma) > 0, native
        # β ≡ BC（同一公式），这里顺带把它钉死：两条路必须给出同一个数
        assert point.beta == pytest.approx(mapping.blk_metrics(solver.profile(native)).bc,
                                           rel=1e-9), native


class _Entry:
    """`bg.point_of()` 只要求 `.key`/`.native` —— 不必造完整 `PoolEntry`。"""

    def __init__(self, native):
        self.key = self.native = native


def test_both_engine_families_share_one_formula():
    """**同一条公式**：把分级式写法手工折成"段"，结果必须与 `blk_metrics` 逐位相同。

    这条防的是"给新族偷偷另写一套口径"—— 那样两类弹的 ΔV 就不在一个尺度上了，
    图上并排比较会**静默失真**。
    """
    from missile_sim import solver

    prof = solver.profile("cn_pl12")            # 分级式：mass 198 / massEnd 153 / massEnd1 132
    m = mapping.blk_metrics(prof)
    hand = ((prof["mass"], prof["massEnd"], prof["force"], prof["timeFire"]),
            (prof["massEnd"], prof["massEnd1"], prof["force1"], prof["timeFire1"]))
    assert mapping.vacuum_dv(hand) == pytest.approx(m.dv, rel=1e-12)
    # 干重 = 末级结束质量。**不是** mass − massEnd1（那是两级合计的装药，曾算错过）
    assert float(prof["massEnd1"]) == pytest.approx(m.dry_kg, rel=1e-12)
    assert float(prof["mass"]) - float(prof["massEnd"]) == pytest.approx(m.fu1, rel=1e-12)


def test_caliber_is_metres_not_millimetres(points):
    """口径必须是米（0.17~0.23），不是毫米（170~230）。"""
    for key, p in points.items():
        assert 0.10 < p.caliber_m < 0.30, f"{key} 口径 {p.caliber_m} 不像米制"


def test_pool_table_columns():
    rows = pool.pool_table("PL-12,120C")
    assert len(rows) == 2
    for r in rows:
        for col in ("key", "label", "full_name", "native", "dv", "bc",
                    "dry_kg", "cxk", "caliber_m", "two_stage"):
            assert col in r, f"pool_table 缺列 {col}"


# --------------------------------------------------------------- 映射往返


def test_surface_area_matches_formula():
    assert mapping.surface_area_m2(0.2) == pytest.approx(math.pi * 0.1 ** 2, rel=1e-12)


def test_scaling_roundtrip_recovers_target(points):
    """乘数必须能反推回目标 (ΔV, BC) —— 不能反推的乘数就是错的乘数。"""
    m = pool.metrics_of(pool.resolve("PL-12"))
    sc = mapping.scaling_for(800.0, 3000.0, m)
    assert sc.thrust_scale == pytest.approx(800.0 / m.dv, rel=1e-9)
    sd = mapping.surface_area_m2(m.caliber_m)
    bc_back = m.dry_kg / (m.cxk * sc.cx_scale * sd)
    assert bc_back == pytest.approx(3000.0, rel=1e-9)


def test_scaling_at_nominal_is_one(points):
    """按标称值要乘数，乘数必须是 1 —— 否则金标工况会被悄悄改掉。"""
    m = pool.metrics_of(pool.resolve("R-77-1"))
    sc = mapping.scaling_for(m.dv, m.bc, m)
    assert sc.thrust_scale == pytest.approx(1.0, rel=1e-9)
    assert sc.cx_scale == pytest.approx(1.0, rel=1e-9)


def test_scaling_accepts_none(points):
    sc = mapping.scaling_for(None, None, pool.metrics_of(pool.resolve("PL-12")))
    assert sc.thrust_scale == 1.0 and sc.cx_scale == 1.0


def test_dv_scales_linearly_and_bc_inversely(points):
    m = pool.metrics_of(pool.resolve("PL-12"))
    a = mapping.scaling_for(m.dv * 2.0, m.bc, m)
    b = mapping.scaling_for(m.dv, m.bc * 2.0, m)
    assert a.thrust_scale == pytest.approx(2.0, rel=1e-12)
    assert b.cx_scale == pytest.approx(0.5, rel=1e-12), "BC 翻倍 ⇒ 阻力系数减半"


# --------------------------------------------------------------- 坐标系


def test_velocity_vector_directions():
    """零航向 +x、正航向 → +z、俯仰抬头为 +y，且 |v| 恒等于标量。"""
    cases = [
        ((100.0, 0.0, 0.0), (100.0, 0.0, 0.0)),
        ((100.0, 90.0, 0.0), (0.0, 0.0, 100.0)),
        ((100.0, 180.0, 0.0), (-100.0, 0.0, 0.0)),
        ((100.0, 0.0, 90.0), (0.0, 100.0, 0.0)),
        ((100.0, 0.0, -90.0), (0.0, -100.0, 0.0)),
    ]
    for args, want in cases:
        got = velocity_vector(*args)
        for g, w in zip(got, want):
            assert g == pytest.approx(w, abs=1e-9), f"{args} → {got}，期望 {want}"


def test_velocity_vector_preserves_magnitude():
    for speed in (0.0, 1.0, 300.0, 1200.0):
        for heading in (0.0, 37.0, 180.0, 359.0):
            for pitch in (-80.0, -10.0, 0.0, 45.0, 89.0):
                v = velocity_vector(speed, heading, pitch)
                assert math.sqrt(sum(x * x for x in v)) == pytest.approx(speed, abs=1e-9)
