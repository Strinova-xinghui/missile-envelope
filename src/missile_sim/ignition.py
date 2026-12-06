# -*- coding: utf-8 -*-
"""双脉冲点火调度：按游戏口径的三道锁决定第二脉冲何时点火。

## 为什么要这个模块

内核（`vendor/wt-missile`）的 `unsupported()` 一看到 `guidance.propulsionAutopilot` 就拒绝整枚弹，
理由是「不做近似替代」。它自己的 limitations 里也写着：

> independent-motor game ignition triggers are not recovered.

但内核**基础设施是齐的**：`Engine(p, start_times)` 接受自定点火时刻，`launch.motor_start_times_s`
是现成入口，`Stage.start` 在 Rust 侧也有。缺的只是「何时点火」这一层判定。

## 游戏口径（用户 2026-12-01 定稿）

**第一道锁**：`age >= startTimeMin` —— 最早点火时刻，硬门限。

**第二道锁**：以下三者 **OR**，满足任一即放行：

- `speed < velocityMin`            —— 速度掉了（该补能量了）
- `closing < targetClosureRateMin` —— 接近率掉了（快追不上了）
- `tgo < timeToHitMin`             —— 剩余命中时间不够了

两道锁**同时**通过才点火。

## 两遍法

```
第一遍：只装 propulsion0，跑全程，逐行算 closing / tgo，找首次满足的时刻 T
第二遍：motor_start_times_s = [0, T]，重跑
```

这与 `workflow.run_traj()` 反求导引头开机时刻是同一个模式。

⚠ **条件点火 vs 冲压巡航**：本模块只处理「条件点火」（`startTimeMin` + 速度/接近率/命中时间）。
带 `cruiseVelocity` / `PidControllerCruise` 的是**冲压发动机速度保持**，语义完全不同，
不在这里处理、也仍然被 `unsupported()` 拒绝（用户 2026-11-26 已排除冲压弹）。
"""

from __future__ import annotations

from dataclasses import dataclass

#: 第二道锁认识的字段名（游戏 blk 里的原样拼写，注意 `cuiseVelocityDiffMax` 那个笔误是游戏自己的）。
_SECOND_LOCK_KEYS = ("velocityMin", "targetClosureRateMin", "timeToHitMin")

#: 只属于「冲压巡航」的字段 —— 见到它们就不接手（那是另一个模型）。
_RAMJET_KEYS = ("cruiseVelocity", "cuiseVelocityDiffMax", "PidControllerCruise")

#: 第一遍把「后面才点火的脉冲」推迟到这个 age [s]。
#: 内核 `validate()` 把 `motor_start_times_s` 夹在 `[0, 600]`，而实际时域是 150 s 量级，
#: 所以 600 s 等价于「这次不点火」，同时又**保留**了它的装药质量（燃料没烧就该还在弹上）。
DEFERRED_START_S = 600.0


class IgnitionError(ValueError):
    """点火调度无法进行（参数形态不认识 / 第一遍就命中）。"""


@dataclass(frozen=True)
class IgnitionRule:
    """一枚弹的**单个 motor** 的点火规则。

    `motor` 是 `propulsionAutopilot` 里的键名（`"propulsion1"` 之类）；
    `start_time_min` 是第一道锁，其余三个是第二道锁的 OR 分支（可以为 None = 该分支不参与）。
    """

    motor: str
    start_time_min: float
    velocity_min: float | None = None
    closure_min: float | None = None
    tgo_min: float | None = None
    altitude_range: tuple[float, float] | None = None

    def first_lock(self, age_s: float) -> bool:
        """第一道锁：最早点火时刻。"""
        return float(age_s) >= self.start_time_min

    def second_lock(self, *, speed_ms: float, closing_ms: float | None,
                    tgo_s: float | None, alt_m: float | None = None) -> str | None:
        """第二道锁：OR 关系。通过则返回 None，否则返回**未通过的原因**（便于报错与自检）。"""
        reasons = []
        if self.velocity_min is not None and float(speed_ms) < self.velocity_min:
            reasons.append("speed<%.1f" % self.velocity_min)
        if self.closure_min is not None and closing_ms is not None \
                and float(closing_ms) < self.closure_min:
            reasons.append("closing<%.1f" % self.closure_min)
        if self.tgo_min is not None and tgo_s is not None \
                and float(tgo_s) < self.tgo_min:
            reasons.append("tgo<%.1f" % self.tgo_min)
        if self.altitude_range is not None and alt_m is not None:
            lo, hi = self.altitude_range
            if not (lo <= float(alt_m) <= hi):
                reasons.append("alt outside [%.0f,%.0f]" % (lo, hi))
        return ",".join(reasons) if reasons else None

    def satisfied(self, *, age_s, speed_ms, closing_ms, tgo_s, alt_m=None) -> bool:
        """两道锁**同时**通过。"""
        if not self.first_lock(age_s):
            return False
        # 第二道锁一个分支都没配 = 只有时间门限（等价于固定 startTimeMin 点火）
        if not any(x is not None for x in (self.velocity_min, self.closure_min,
                                           self.tgo_min, self.altitude_range)):
            return True
        return self.second_lock(speed_ms=speed_ms, closing_ms=closing_ms,
                                tgo_s=tgo_s, alt_m=alt_m) is not None


def motor_blocks(profile: dict) -> tuple:
    """profile 里的发动机块，按**数字序**（`propulsion0`、`propulsion1`、…）。

    内核 `Engine` 硬校验块名必须连续，且 `motor_start_times_s` 要「一个 motor 一个 age」，
    顺序与这里一致 —— 所以这个顺序是**契约**，不要在别处另写一份（`propulsion10` 用字符串
    排序会排到 `propulsion2` 前面）。
    """
    def _idx(name: str) -> int:
        tail = str(name)[len("propulsion"):]
        return int(tail) if tail.isdigit() else -1

    found = [str(k) for k in profile
             if str(k).startswith("propulsion") and _idx(k) >= 0]
    return tuple(sorted(found, key=_idx))


def rules_of(propulsion_autopilot) -> tuple[list[IgnitionRule], str | None]:
    """把 `guidance.propulsionAutopilot` 解析成规则列表。

    返回 `(rules, note)`：`note` 非空表示这块**不是条件点火**（多半是冲压巡航），调用方应放弃。
    `propulsion0: {}` 这种空规则**跳过**（第一脉冲按资源自身的延迟走，不需要调度）。
    """
    if not isinstance(propulsion_autopilot, dict):
        return [], "propulsionAutopilot 不是 dict"
    # 冲压巡航：整块都不接手
    blob = repr(propulsion_autopilot)
    hit = [k for k in _RAMJET_KEYS if k in blob]
    if hit:
        return [], "冲压巡航模型（%s），不属条件点火" % "/".join(hit)
    rules = []
    for motor, cond in propulsion_autopilot.items():
        if not isinstance(cond, dict) or not cond:
            continue                      # 空规则 = 无需调度
        unknown = set(cond) - set(_SECOND_LOCK_KEYS) - {"startTimeMin", "altitudeRange",
                                                         "terminalTimeToHit"}
        if unknown:
            return [], "motor %s 有未识别字段 %r" % (motor, sorted(unknown))
        rng = cond.get("altitudeRange")
        rules.append(IgnitionRule(
            motor=str(motor),
            start_time_min=float(cond.get("startTimeMin") or 0.0),
            velocity_min=(float(cond["velocityMin"]) if "velocityMin" in cond else None),
            closure_min=(float(cond["targetClosureRateMin"])
                         if "targetClosureRateMin" in cond else None),
            tgo_min=(float(cond["timeToHitMin"]) if "timeToHitMin" in cond else None),
            altitude_range=(tuple(float(v) for v in rng) if rng else None),
        ))
    return rules, None


def closing_and_tgo(rows) -> list[dict]:
    """给解算行补上 `closing`（接近率，m/s）与 `tgo`（剩余命中时间，s）。

    内核的 `rows` 里没有这两列，这里用**中心差分**从 `range` 现算：

    ```
    closing = -d(range)/dt      # range 在变小 ⇒ closing 为正
    tgo     = range / closing
    ```

    ⚠ `tgo` 在 `closing <= 0` 时是 `None`（已不再接近，没有意义）。这与
    `maneuver` 里对 `linear_time_to_go_s` 的处理保持一致：**病态量就是 None，不给假数字**。
    """
    out = []
    prev = None
    for r in rows:
        t = float(r.get("t") or 0.0)
        rng = r.get("range")
        rec = dict(r)
        rec["closing"] = None
        rec["tgo"] = None
        if prev is not None and rng is not None and prev[1] is not None and t > prev[0]:
            closing = -(float(rng) - float(prev[1])) / (t - prev[0])
            rec["closing"] = closing
            if closing > 1e-9:
                rec["tgo"] = float(rng) / closing
        out.append(rec)
        prev = (t, rng)
    return out


def find_ignition(rows, rule: IgnitionRule) -> tuple[float | None, str]:
    """在第一遍的行里找**首次满足两道锁**的时刻。

    返回 ``(时刻秒, 触发原因)``；未触发返回 ``(None, 原因)``。
    """
    enriched = closing_and_tgo(rows)
    for r in enriched:
        age = float(r.get("t") or 0.0)
        if not rule.first_lock(age):
            continue
        why = rule.second_lock(speed_ms=float(r.get("v") or 0.0),
                               closing_ms=r.get("closing"), tgo_s=r.get("tgo"),
                               alt_m=r.get("y"))
        if rule.velocity_min is None and rule.closure_min is None \
                and rule.tgo_min is None and rule.altitude_range is None:
            return age, "仅时间门限"
        if why:
            return age, why
    last = enriched[-1] if enriched else {}
    return None, ("全程未触发（末行 t=%.2f v=%.1f closing=%s tgo=%s）" % (
        float(last.get("t") or 0.0), float(last.get("v") or 0.0),
        last.get("closing"), last.get("tgo")))

def describe(rule: IgnitionRule) -> str:
    """给人看的一行摘要（报错与文档用）。"""
    parts = ["age>=%g" % rule.start_time_min]
    second = []
    if rule.velocity_min is not None:
        second.append("speed<%g" % rule.velocity_min)
    if rule.closure_min is not None:
        second.append("closing<%g" % rule.closure_min)
    if rule.tgo_min is not None:
        second.append("tgo<%g" % rule.tgo_min)
    if rule.altitude_range is not None:
        second.append("alt in [%g,%g]" % rule.altitude_range)
    if second:
        parts.append("(" + " 或 ".join(second) + ")")
    return " 且 ".join(parts)

def plan_two_pass(profile: dict, solve_first_pass, *, scene_start_times=None) -> dict:
    """两遍法调度：给定 profile（含 propulsionAutopilot）与「第一遍求解」回调，
    返回调度结果。

    参数
    ----
    profile : 内核 profile（`parse_blk(...)["rocket"]` 那种 dict）
    solve_first_pass : `(profile_without_later_motors) -> rows`，
        只装第一脉冲解算一遍，返回带 `t` / `v` / `range` / `y` 的行。
    scene_start_times : 场景里**已经给定**的 `motor_start_times_s`。给了就以它为准
        （用户钉死/复现用），不再做两遍法 —— 否则外壳会覆盖用户的显式输入。

    返回 dict：

    ```
    {"status": "no-rules"      , "note": …}                      # 没有可调度的 motor
    {"status": "not-conditional", "note": …}                    # 冲压巡航，不接手
    {"status": "given"         , "start_times": [...]}           # 场景已给定，照用
    {"status": "no-ignition"   , "note": …}                     # 两道锁全程未通过
    {"status": "ok", "start_times": [0.0, T], "rules": [...], "fired": [...]}
    ```
    """
    guidance = profile.get("guidance") or {}
    rules, note = rules_of(guidance.get("propulsionAutopilot"))
    if note:
        return {"status": "not-conditional", "note": note}
    if not rules:
        return {"status": "no-rules", "note": "propulsionAutopilot 里没有需要调度的 motor"}
    if scene_start_times:
        return {"status": "given",
                "note": "场景已给定 motor_start_times_s，按给定值解算",
                "start_times": [float(x) for x in scene_start_times]}

    # 第一遍：把所有「后面脉冲」的 propulsionN 摘掉，只留最早的
    later = {r.motor for r in rules}
    first = dict(profile)
    for motor in later:
        first.pop(motor, None)
    g = dict(first.get("guidance") or {})
    g.pop("propulsionAutopilot", None)          # 绕开 unsupported() 的安全闸
    first["guidance"] = g

    rows = solve_first_pass(first)
    if not rows:
        return {"status": "no-ignition", "note": "第一遍没有任何解算行"}

    fired, times = [], []
    for r in rules:
        t, why = find_ignition(rows, r)
        fired.append({"motor": r.motor, "rule": describe(r), "ignition_s": t, "why": why})
        if t is None:
            return {"status": "no-ignition",
                    "note": "motor %s 全程未满足：%s" % (r.motor, why),
                    "fired": fired}
        times.append(float(t))

    # motor_start_times_s 要求「每个 motor 一个起始 age」，顺序与 profile 里
    # propulsion0/1/2/3 一致。第一个脉冲固定 0.0，其余按 find_ignition 求出的时刻。
    motors = motor_blocks(profile)
    rule_motors = {r.motor for r in rules}
    start_times = []
    for m in motors:
        if m in rule_motors:
            idx = [r.motor for r in rules].index(m)
            start_times.append(float(times[idx]))
        else:
            start_times.append(0.0)
    if not start_times:
        start_times = [0.0] + [float(t) for t in times]
    return {"status": "ok", "start_times": start_times, "rules": [describe(r) for r in rules],
            "fired": fired}
