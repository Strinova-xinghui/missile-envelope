# -*- coding: utf-8 -*-
"""(ΔV, BC) ↔ 求解器乘数：**全项目唯一的算法落点**。

两条公式与 `scripts/missile_metrics.py::metrics()`（权威口径）逐行同式；改动这里等于改动
"ΔV/BC 是什么"，必须同步 `docs/SOLVER-API.md` 与弹池回归。

    thrust_scale = ΔV_target / ΔV_blk
    cx_scale     = m_dry / (BC_target · SD · CxK_blk)        SD = π(d/2)²

**扫描时基准弹除推力与阻力系数之外一个量都不动** —— 乘数就是这么施加的：
`force`/`force1` 乘 `thrust_scale`（等价于改比冲），`CxK` 乘 `cx_scale`（等价于改阻力系数）。
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .spec import Scaling

G = 9.81                                     # 与权威口径同值（missile_metrics.G）


@dataclass(frozen=True)
class BlkMetrics:
    """从 vendor blk 现算出的权威量。**散点与乘数共用它**，不可能口径分叉。"""

    dv: float                # 真空等效总增速 [m/s]
    bc: float                # 简化弹道系数
    dry_kg: float            # 末级结束质量（= massEnd1，单级时 = massEnd）
    cxk: float
    caliber_m: float         # blk 里已是【米】，不要再当毫米
    sd_m2: float             # 迎面面积 π(d/2)²
    two_stage: bool
    fu1: float
    fu2: float
    isp1: float
    isp2: float

    def as_dict(self) -> dict:
        return {"dv": self.dv, "bc": self.bc, "dry_kg": self.dry_kg, "cxk": self.cxk,
                "caliber_m": self.caliber_m, "sd_m2": self.sd_m2,
                "two_stage": self.two_stage, "fu1": self.fu1, "fu2": self.fu2,
                "isp1": self.isp1, "isp2": self.isp2}


class MetricsError(ValueError):
    """blk 参数块缺少权威公式需要的字段。"""


def _num(profile: dict, key: str, *, required: bool = True) -> float | None:
    v = profile.get(key)
    if v is None:
        if required:
            raise MetricsError(f"blk 参数块缺 `{key}`，无法套权威公式")
        return None
    try:
        f = float(v)
    except (TypeError, ValueError) as exc:
        raise MetricsError(f"blk 参数块 `{key}` 不是数：{v!r}") from exc
    if not math.isfinite(f):
        raise MetricsError(f"blk 参数块 `{key}` 非有限值：{v!r}")
    return f


def surface_area_m2(caliber_m: float) -> float:
    """迎面面积 SD = π(d/2)²。`caliber` 在 blk 里已经是米。"""
    return math.pi * (float(caliber_m) / 2.0) ** 2


def vacuum_dv(stages, *, scale: float = 1.0) -> float:
    """逐级齐奥尔科夫斯基真空增速。`stages` = ((m_start, m_end, force, time_fire), …)。

    与 `scripts/missile_metrics.py` 的 dV1 + dV2 同式：每级
    `ve = force·timeFire/Δm`，`ΔV_i = ve·ln(m_start/m_end)`，逐级相加。
    """
    total = 0.0
    for m_start, m_end, force, time_fire in stages:
        dm = float(m_start) - float(m_end)
        if dm <= 0:
            continue                                  # 该级没有装药 ⇒ 不贡献
        ve = float(force) * float(scale) * float(time_fire) / dm
        if float(m_start) <= 0 or float(m_end) <= 0:
            raise MetricsError("质量必须是正数")
        total += ve * math.log(float(m_start) / float(m_end))
    return total


def propulsion_blocks(profile: dict) -> tuple:
    """`propulsion0..3` 的块名，按**数字序**（不是字符串序）。空元组 = 不是这一族。

    ⚠ 内核 `Engine` 硬校验块名必须连续为 `propulsion0..N`，顺序是**契约**；
    字符串排序会把 `propulsion10` 排到 `propulsion2` 前面，这里按数字排。
    """
    def _idx(name) -> int:
        tail = str(name)[len("propulsion"):]
        return int(tail) if tail.isdigit() else -1

    found = [k for k in profile if str(k).startswith("propulsion") and _idx(k) >= 0]
    return tuple(sorted(found, key=_idx))


def _stages_from_propulsion(profile: dict):
    """`propulsionN.impulseM{time, force, massLost}` → 逐段 `(m_start, m_end, force, time)`。

    2.6x 起的双脉冲/多脉冲写法：**没有** `massEnd`/`force`/`timeFire`，推力逐段放在
    `impulseN` 里。所以「没有 massEnd」**不等于**「没有动力」—— 早版就是在这里硬拒的。

    它与 `mass → massEnd → massEnd1` 那族说的是**同一件事**（每段烧掉多少装药、推多久、
    多大推力），只是编码不同 ⇒ 齐奥尔科夫斯基公式原样可用，不需要第二套口径。

    质量沿段**递减**（每段 `massLost`），最后剩下的就是干重；与内核 `Engine`
    「motor 依次点火、段内顺序燃烧」完全一致。
    """
    out, m = [], _num(profile, "mass")
    for name in propulsion_blocks(profile):
        blk = profile.get(name)
        if not isinstance(blk, dict):
            continue

        def _order(key) -> int:
            tail = str(key)[len("impulse"):]
            return int(tail) if tail.isdigit() else 0

        for key in sorted(blk, key=_order):
            seg = blk[key]
            if not isinstance(seg, dict):
                continue
            t = seg.get("time")
            force = seg.get("force")
            lost = seg.get("massLost")
            if not all(isinstance(x, (int, float)) and math.isfinite(float(x)) and float(x) > 0
                       for x in (t, force, lost)):
                raise MetricsError(
                    f"{name}.{key} 的 time/force/massLost 必须是正有限数，收到 "
                    f"{(t, force, lost)!r}")
            m_end = m - float(lost)
            if m_end <= 0:
                raise MetricsError(f"{name}.{key} 烧掉的装药超过弹重（{m} − {lost}）")
            out.append((m, m_end, float(force), float(t)))
            m = m_end
    if not out:
        raise MetricsError("propulsion* 块里没有任何有效推进段")
    return tuple(out)


def stages_of(profile: dict):
    """blk 参数块 → 逐段 `(m_start, m_end, force, time_fire)`。**两种发动机写法自适应。**

    | 写法 | 字段 | 谁在用 |
    | --- | --- | --- |
    | 分级式 | `mass → massEnd → massEnd1` + `force/timeFire` | 11 弹池与多数单级弹 |
    | 多脉冲式 | `propulsionN.impulseM{time, force, massLost}` | PL-15、AIM-54 系（2.6x 起） |

    两条都归一到同一形状，**公式只有一套**（`vacuum_dv` / `blk_metrics` 都不分叉）。
    """
    if propulsion_blocks(profile):
        return _stages_from_propulsion(profile)
    mass = _num(profile, "mass")
    mass_end = _num(profile, "massEnd")
    mass_end1 = _num(profile, "massEnd1", required=False)
    force = _num(profile, "force")
    time_fire = _num(profile, "timeFire")
    if mass_end1 is None:
        return ((mass, mass_end, force, time_fire),)
    force1 = _num(profile, "force1", required=False)
    time_fire1 = _num(profile, "timeFire1", required=False)
    if force1 and time_fire1:
        return ((mass, mass_end, force, time_fire),
                (mass_end, mass_end1, force1, time_fire1))
    return ((mass, mass_end, force, time_fire),)


def blk_metrics(profile: dict) -> BlkMetrics:
    """权威公式（`scripts/missile_metrics.py::metrics()` 的逐行复刻）。

    两个曾算错的坑记在这里，防止重建时再踩：
      * 二级装药在 `massEnd1` 里，`mass − massEnd` **只是**一级装药；
      * `caliber` 是**米**，不是毫米。
    """
    stages = stages_of(profile)
    mass = float(profile["mass"])
    # 逐段从 `stages` 里取，**不读 massEnd/massEnd1** —— 那样才对 propulsion* 那族也成立。
    # 对分级式老写法两条式子逐位相同：fu1 = mass − massEnd、fu2 = massEnd − massEnd1、
    # dry = mass − Σfu（实测 11 弹池 ΔV/BC 一位都没变，判据见 test_pool_mapping 的黄金值）。
    fu1 = float(stages[0][0]) - float(stages[0][1])
    isp1 = stages[0][2] * stages[0][3] / (G * fu1) if fu1 > 0 else math.nan
    dv = vacuum_dv(stages)

    rest = stages[1:]
    if rest:
        # fu2 = **第一段之后**的全部装药。只有一段时它就是那一段的装药（与旧口径逐位相同）；
        # N>2 的多脉冲弹也只有这里能表达。isp2 按装药量加权。
        fu2 = sum(float(a) - float(b) for a, b, _f, _t in rest)
        fuel = [(float(a) - float(b), f, t) for a, b, f, t in rest]
        isp2 = (sum(dm * (f * t / (G * dm)) for dm, f, t in fuel) / fu2
                if fu2 > 0 else math.nan)
        two_stage = True
    else:
        fu2, isp2, two_stage = 0.0, math.nan, False

    dry = mass - fu1 - fu2
    cxk = _num(profile, "CxK")
    caliber = _num(profile, "caliber")
    sd = surface_area_m2(caliber)
    if cxk <= 0 or sd <= 0:
        raise MetricsError(f"CxK 与口径都必须是正数（CxK={cxk}, caliber={caliber}）")
    return BlkMetrics(dv=dv, bc=dry / (cxk * sd), dry_kg=dry, cxk=cxk,
                      caliber_m=caliber, sd_m2=sd, two_stage=two_stage,
                      fu1=fu1, fu2=fu2, isp1=isp1, isp2=isp2)


# --------------------------------------------------------------------- 乘数


def thrust_scale_for(dv_target: float | None, dv_blk: float) -> float:
    """`ΔV_target / ΔV_blk`。未指定（None 或 0）⇒ 1.0（标称）。"""
    if not dv_target:
        return 1.0
    if not dv_blk or dv_blk <= 0:
        raise MetricsError("ΔV_blk 必须为正数才能反解推力乘数")
    return float(dv_target) / float(dv_blk)


def cx_scale_for(bc_target: float | None, metrics: BlkMetrics) -> float:
    """`m_dry / (BC_target · SD · CxK_blk)`。未指定 ⇒ 1.0（标称）。

    与 `io.cx_scale_for_bc` 同式 —— 反解的分子固定取**干重**，`--bc-anchor` 之类没有入口。
    """
    if not bc_target:
        return 1.0
    denom = float(bc_target) * metrics.sd_m2 * metrics.cxk
    if denom <= 0:
        raise MetricsError("BC_target · SD · CxK 必须为正数才能反解阻力乘数")
    return metrics.dry_kg / denom


def scaling_for(dv_target: float | None, bc_target: float | None,
                metrics: BlkMetrics) -> Scaling:
    """装配一次扫描格点要用的 `Scaling`（带自洽信息，进缓存与产物）。"""
    dv_t = float(dv_target) if dv_target else metrics.dv
    bc_t = float(bc_target) if bc_target else metrics.bc
    return Scaling(dv_target=dv_t, bc_target=bc_t, dv_blk=metrics.dv, bc_blk=metrics.bc,
                   thrust_scale=thrust_scale_for(dv_t, metrics.dv),
                   cx_scale=cx_scale_for(bc_t, metrics))
