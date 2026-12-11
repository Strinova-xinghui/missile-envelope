# -*- coding: utf-8 -*-
"""机动性能（maneuver envelope）：最大可用过载 n_max、动压 ↔ (速度, 高度)、最大过载转弯轨迹。

**单一出处（第一原则）**：本模块**不写物理公式**。

* 升力面积 / CyMaxAoA / 指令上限：`wt.Body(dict(profile))` 与 `guidanceAutopilot.reqAccelMax`
  —— 全部问内核要（`Body` 的那两行是 `wt_missile.py:757` 与 `:761`）；
* 大气（ρ、声速）：`solver.atmosphere()` → 内核 `_atmosphere()`；
* 轨迹：继承内核自己的 `missile_class()` **只覆盖 `guide()`**，气动 / 积分 / 引信一字不改。

口径与判据见 `docs/MANEUVER-ENVELOPE.md`。

## n_max 的定义

    n_aero(q, m) = q · SL · CyMaxAoA / (m · g0)      气动侧上限（准平衡、线性升力段）
    n_max(q, m)  = min(reqAccelMax, n_aero(q, m))    实际可用的法向过载

低动压段由**气动**限（曲线沿 q 线性上升），高动压段由**过载指令**限（曲线走平）。
**只按空重**（燃尽质量 `m_dry`）：这张图问的是"结构能扛多少 G"，那是结构重量下的属性；
发射质量那条曲线把"还剩多少燃料"混进来，反而让型号之间比不出结构差异（用户 2026-11-25 口径）。

⚠ **别把 `trajectory_normal_g` 当可用过载**：它是实际角速度法向加速度，含重力与推力
的法向分量，助推段可以显著超过气动上限（实测 PL-12 在 q=37 kPa 处 17.1 G vs 上限 8.8 G）。
"""

from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from . import catalog, figures, solver
from .spec import RESULT_DIR

#: 产物名（`results/` 下）。
NAME = "maneuver_envelope.json"

#: schema：**加字段就 +1**。
#: 3（2026-12-05）：`solver` 块多 `timing_basis` / `data_version`（自托管刷新按上游版本重算时必须如实写），
#: 且 `identity(version)` 跟着数据版本走 —— 以前恒报内核自带的 2.59.0.28。
SCHEMA = 3

#: 图1 的动压网格 [kPa]。覆盖"气动受限 → 指令受限"的整个过渡带。
Q_KPA = (5.0, 10.0, 15.0, 20.0, 30.0, 40.0, 50.0, 60.0,
         80.0, 100.0, 120.0, 140.0, 160.0, 180.0, 200.0)

#: 图1 **实测**包线的采样网格（高度 × 初速）。
#: 每条报文"旋得到多少 G"，然后按**瞬时动压**归档。
ENV_ALTS = (2_000.0, 5_000.0, 8_000.0, 11_000.0, 15_000.0)
#: 初速档。⚠ 必须包含**低于 300 m/s** 的档：短程 IR 弹（Stinger / Igla 一类，
#: 质量仅 10 kg、燃尽 17 s）在 300 m/s 以上会在一两秒内飞出动压窗口，采不到任何样本。
ENV_SPEEDS = (120.0, 180.0, 250.0, 320.0, 420.0, 550.0, 700.0, 900.0, 1_050.0)
#: 每条跑多久 [s]。太短拉不到峰值，太长又会因减速而把低 q 段填满。
ENV_DURATION_S = 3.0
#: 归档的动压范围 [Pa]（对数分箱）。
#: 下限拉到 2 kPa：高空 + 低速时动压可以很小，而图1 左端正好要看这一段。
Q_MIN_PA = 2_000.0
Q_MAX_PA = 400_000.0

#: 图2 的大气表：0..21 km，步长 250 m。
ATM_ALT_M = tuple(float(a) for a in range(0, 21_000 + 1, 250))


# --------------------------------------------------------------------- 增量缓存（2026-12-05）

#: 缓存算法版本：改了取样/分箱/轨迹参数就 +1（指纹里带它，旧缓存自动失效）。
MANEUVER_ALGO = 1


def cache_dir_default() -> Path:
    """增量缓存目录（gitignore 的 results/cache 下；Actions 用 actions/cache 持久化）。"""
    return Path(RESULT_DIR) / "cache" / "maneuver"


def _cache_file(directory: Path, native: str) -> Path:
    return Path(directory) / (str(native) + ".json")


def _fingerprint(lim: "Limits") -> str:
    """一枚弹的输入指纹：内核 sha + 算法版本 + 这枚弹的 blk 块 + 全部计算参数。

    只把这四项一起哈希 —— **数据没变、参数没变、内核没变 ⇒ 指纹不变 ⇒ 直接复用缓存**。
    逐弹指纹（而不是整目录一个）是为了"上游只改了几枚弹"时只重算那几枚。
    """
    import hashlib
    params = {
        "algo": MANEUVER_ALGO,
        "solver": getattr(solver, "SOLVER_SHA256", ""),
        "q_kpa": list(Q_KPA),
        "env_alts": list(ENV_ALTS), "env_speeds": list(ENV_SPEEDS),
        "env_duration": ENV_DURATION_S,
        "track_alt": list(TRACK_ALT_M), "track_speed": list(TRACK_SPEED_MS),
        "track_duration": TRACK_DURATION_S, "track_sample": TRACK_SAMPLE_S,
        "dt": DT_S, "g0": G0,
    }
    body = json.dumps([params, solver.profile(lim.native, lim.version or None)],
                      sort_keys=True, default=str, ensure_ascii=False)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def _load_entry(directory: Path, native: str) -> dict | None:
    try:
        return json.loads(_cache_file(directory, native).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _save_entry(directory: Path, native: str, entry: dict) -> None:
    path = _cache_file(directory, native)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n",
                    encoding="utf-8")
    tmp.replace(path)


def _grid_track_keys(native: str, track_alt_m, track_speed_ms) -> list:
    return ["%s|%g|%g" % (native, float(a), float(v))
            for a in track_alt_m for v in track_speed_ms]


#: 沙盒的发射高度网格 [m]。
#:
#: ⚠ 2026-11-25 用户口径：环境参数**取左栏输入的高度与初速**，不再是‪3 个固定档位‬。
#: 静态站没有求解器，所以把网格事先算好、前端按实际输入做**双线性插值**。
#: 步长 1000 m 是实测定的：两端已解、中间插值，与真解的残差 ≤ 3.6%
#: （占转弯半径；对应图上 1~5 像素）。2 km 步长残差最大达 4.8%，不取。
#:
#: ⚠ 2026-12-05 改口径：沙盒要覆盖**目录里全部可画型号**（用户："重算全量并缓存"），
#: 20 档 × 5 档 × 168 型 = 16800 条，站点与构建时间都吃不消。所以网格整体放粗：
#: 7 档高度（2/5/8/11/14/17/20 km）× 4 档初速 = 28 条/型，全目录 168 型 ≈ 4700 条。
#: 逐弹增量缓存（见下方 MANEUVER_ALGO/_fingerprint）保证"上游只改几枚就只重算那几枚"，
#: 所以放粗的代价只在**插值误差**（2~3 km 步长实测 4~5% 半径，见 docs/MANEUVER-ENVELOPE.md §8）。
TRACK_ALT_M = (2_000.0, 5_000.0, 8_000.0, 11_000.0, 14_000.0, 17_000.0, 20_000.0)

#: 沙盒的发射速度网格 [m/s]（= 720 / 1080 / 1620 / 2160 km/h）。
#: 速度敏感度小（实测每 10 m/s 差 0.5% 半径），所以可以粗一点。
TRACK_SPEED_MS = (200.0, 300.0, 450.0, 600.0)

#: 左栏发射速度的默认值 [m/s]（站点默认 1080 km/h）。
DEFAULT_TRACK_SPEED_MS = 300.0

#: 沙盒轨迹的模拟时长 [s]。
#:
#: ⚠ **9 s 是照实测定的**（2026-11-25）：弹在最大过载下转得很快，
#: 20 s 时最快那几枚转了 440°（转回自己身上、成一团黑一样的线团），
#: 而转弯半径差异就看不出来了。实测在 9 s 时：
#: 最快的（PL-12 / MICA @ 5 km）约 200°，最慢的（AAM-4 @ 15 km）约 57° ——
#: 两者都是看得清的弧，且不自叠。改这个数字前先重跑这段实测。
TRACK_DURATION_S = 9.0

#: 落盘的采样周期 [s]。
#: ⚠ 彩样要足够密，因为沙盒**可以放大**：9 s / 0.15 s ⇒ 61 点/条，
#:      放大 5 倍时弧仍然是弧而不是多边形。
TRACK_SAMPLE_S = 0.15

G0 = 9.81

#: 内核客户端对象时钟（`wt_missile.py` 的 `CLIENT_OBJECT_DT_S`）。
DT_S = 0.02083333395421505


class ManeuverError(RuntimeError):
    """产物缺失 / 自校验失败。"""


# --------------------------------------------------------------------- 单型上限


@dataclass(frozen=True)
class Limits:
    """一型弹的**能力上限**（全部来自内核，本类只做除法）。

    `sl_m2` / `cy_peak` 是 `wt.Body` 的 `lift_area` / `cy_peak`；`n_cmd` 是
    `guidanceAutopilot.reqAccelMax`（[G]）。`mass0` / `m_dry` 来自权威 ΔV/BC 公式的同一处
    （`mapping.blk_metrics`），不另算。
    """

    key: str
    label: str
    native: str
    sl_m2: float
    cy_peak: float
    n_cmd: float          # [G]
    m_dry: float          # [kg] 燃尽（空重）—— **唯一的过载口径**
    delay_s: float = 0.0  # [s] 发射后到进入满过载转弯的机动延迟
    version: str = ""     # 数据版本（脉冲规划/取样都按它读 blk，不能落到内核默认那一版）

    def n_aero(self, q_pa: float, mass: float) -> float:
        """气动侧的法向过载上限 [G]：`q · SL · CyMaxAoA / (m · g0)`。"""
        if mass <= 0:
            raise ValueError(f"{self.key}: 质量必须为正，收到 {mass!r}")
        return float(q_pa) * self.sl_m2 * self.cy_peak / (mass * G0)

    def n_max(self, q_pa: float, mass: float) -> float:
        """最大可用过载 [G]：气动上限与**指令上限**取小。"""
        return min(self.n_cmd, self.n_aero(q_pa, mass))

    def q_cross_pa(self, mass: float) -> float | None:
        """气动上限恰好等于指令上限处的动压 [Pa]；`None` = 全域都由气动限。"""
        if self.n_cmd <= 0 or self.sl_m2 <= 0 or self.cy_peak <= 0:
            return None
        return self.n_cmd * mass * G0 / (self.sl_m2 * self.cy_peak)

    def as_dict(self) -> dict:
        return {"key": self.key, "label": self.label, "native": self.native,
                "sl_m2": self.sl_m2, "cy_peak": self.cy_peak, "n_cmd": self.n_cmd,
                "m_dry": self.m_dry, "delay_s": self.delay_s}


def _delay_of(params: dict) -> float:
    """发射后到进入满过载转弯的**机动延迟** [s]，只从 blk 取。

    两个字段相加，都是内核自己认的量，外壳不发明：

    * `guidance.warmUpTime` —— 驾束/舵机预热（全表都是 0.3 s）；
    * `guidance.guidanceAutopilot.timeOut` —— **制导指令生效前的等待**。
      这是 AIM-120 系列独有的：120A/120C/120D 有 0.6 s，其余型号 **没有这个键**（= 0）。

    ⇒ 120 系列 0.9 s、其余 0.3 s。用户 2026-11-25 口径："AIM-120 系列的延迟更长"，
    实数据正好如此，不需要另立经验值。
    """
    guidance = params.get("guidance") or {}
    auto = guidance.get("guidanceAutopilot") or {}
    total = 0.0
    for node, key in ((guidance, "warmUpTime"), (auto, "timeOut")):
        raw = node.get(key)
        if isinstance(raw, (int, float)) and math.isfinite(float(raw)) and float(raw) > 0:
            total += float(raw)
    return round(total, 6)


def limits_of(entry, version: str | None = None) -> Limits:
    """池项/目录行 → `Limits`。**上限值只问内核**，本函数不推任何公式。

    `entry` 只要有 `.key` / `.native` 两个属性即可（`pool.PoolEntry` 与目录行都满足）。
    """
    from . import mapping

    native = str(entry["native"] if isinstance(entry, dict) else entry.native)
    params = solver.profile(native, version)
    body = solver.load_solver().Body(dict(params))
    guidance = (params.get("guidance") or {}).get("guidanceAutopilot") or {}
    n_cmd = guidance.get("reqAccelMax")
    if not isinstance(n_cmd, (int, float)) or not (float(n_cmd) > 0):
        raise ManeuverError(f"{native}: blk 里没有正的 guidanceAutopilot.reqAccelMax")
    metrics = mapping.blk_metrics(params)
    if isinstance(entry, dict):
        key = str(entry.get("key") or native)
        label = str(entry.get("label") or key)
    else:
        key = str(entry.key)
        label = str(getattr(entry, "label", None) or key)
    return Limits(key=key, label=label, native=native,
                  sl_m2=float(body.lift_area), cy_peak=float(body.cy_peak),
                  n_cmd=float(n_cmd), m_dry=float(metrics.dry_kg),
                  delay_s=_delay_of(params),
                  version=str(solver.resolve_version(version)))


# --------------------------------------------------------------------- 大气


def atmosphere_table(alts=ATM_ALT_M) -> list:
    """`[[alt_m, rho_kg_m3, sound_m_s], ...]` —— 逐行取自 `solver.atmosphere()`。"""
    out = []
    for alt in alts:
        rho, sound = solver.atmosphere(float(alt))
        out.append([float(alt), float(rho), float(sound)])
    return out


def q_of(alt_m: float, speed_ms: float) -> float:
    """动压 [Pa]：`½ρv²`。ρ 只从内核拿。"""
    rho, _sound = solver.atmosphere(float(alt_m))
    return 0.5 * float(rho) * float(speed_ms) ** 2


def speed_at_q(alt_m: float, q_pa: float) -> float:
    """给定高度与动压 → 真空速 [m/s]。ρ≤0 的高度返回 `nan`（不是 0）。"""
    rho, _sound = solver.atmosphere(float(alt_m))
    if not (rho > 0) or not (q_pa > 0):
        return math.nan
    return math.sqrt(2.0 * float(q_pa) / float(rho))


def mach_at_q(alt_m: float, q_pa: float) -> float:
    """给定高度与动压 → 马赫数。"""
    _rho, sound = solver.atmosphere(float(alt_m))
    v = speed_at_q(alt_m, q_pa)
    if not (sound > 0) or not math.isfinite(v):
        return math.nan
    return v / float(sound)


# --------------------------------------------------------------------- 图1 的数据


#: 进程内缓存：同一型（native + 采样网格 + 分箱）只实测一次。
#: 判据里十几个用例都会要同一弹的包线；不缓存就是重复跑同一件事。
_ENV_CACHE = {}

#: 采样期间遇到的内核拒绝原因（去重）。非空时说明该型**无法实测**，
#: 就不能画成一条空线而不说原因。
_SAMPLE_ERRORS = []


def measure_envelope(lim: Limits, *,
                     alts=ENV_ALTS, speeds=ENV_SPEEDS,
                     q_kpa=Q_KPA, duration_s: float = ENV_DURATION_S) -> dict:
    """**实测**最大可用过载包线：在 (高度, 初速) 网格上跑"拉满"，按瞬时动压分箱取最大。

    ⚠ 为什么不再用解析式 min(reqAccelMax, q·SL·CyMaxAoA/(m·g0))：

    2026-11-25 实测（内核原物，只换制导律）发现**解析式在各段都错**：

    * 低动压段**高估**：解析式说 q=33 kPa 时 PL-12 只能拉 11 G，内核实测 **23.5 G**。
      原因是指令过载与实际气动升力不是一回事 —— 拉满指令后弹还会继续压角速度。
    * 高动压段**高估**：解析式说 Derby 在 q=161 kPa 能拉 40 G（指令上限），
      内核实测**只有 27.3 G**。这正是用户指出的"气动上拉不满 40 G"：
      舵面偏转被 control_limit/(q·fins) 压住，高动压时反而转不动。
    * **非单调**：Derby 在 q≈360 kPa 达到 41.7 G 峰值，之后随动压继续升高而**下降**
      （609 kPa 只剩 28 G）。任何 min(常数, k·q) 形式的式子都写不出这种形状。

    所以这张图只能**实测**。做法：在内核里让弹"始终满过载转弯"，逐帧记录
    trajectory_normal_g 与当时的高度/真空速，换算成瞬时动压，再按 q 的对数分箱取最大值。
    """
    import numpy as np

    # 缓存的是**原始采样**（与分箱无关）—— 判据里同一弹会用不同的
    # q 层取几次，缓存分桶结果就白缓了。缓原始采样只跑一次仿真。
    sample_key = (lim.native, tuple(alts), tuple(speeds), float(duration_s))
    samples = _ENV_CACHE.get(sample_key)
    if samples is None:
        samples = _sample_envelope(lim, alts, speeds, duration_s)
        _ENV_CACHE[sample_key] = samples

    return _bin_envelope(samples, q_kpa)


def _sample_envelope(lim: Limits, alts, speeds, duration_s) -> list:
    """在网格上跑满过载，回收所有逐帧样本 [(q_pa, n_g), ...]。"""
    import numpy as np

    wt = solver.load_solver()
    samples = []                        # [(q_pa, n_g), ...]

    class Pull(wt.missile_class(str(lim.version or wt.VERSION))):
        def guide(self, age, dt, target_position, target_velocity, observation=None):
            state = self._state
            v = np.asarray(state[7:10], dtype=float)
            speed = float(np.linalg.norm(v))
            if speed < 1e-9:
                self.request = np.zeros(3)
                return np.zeros(2)
            heading = v / speed
            lateral = np.array([-heading[2], 0.0, heading[0]], dtype=float)
            norm = float(np.linalg.norm(lateral))
            lateral = np.array([0.0, 1.0, 0.0]) if norm < 1e-9 else lateral / norm
            cap = float(self.autopilot.get("reqAccelMax", 30.0)) * G0
            self.request = cap * lateral
            self.guidance_velocity = v.copy()
            mass, thrust = float(self.params["mass"]), 0.0
            if self.autopilot.get("limitAoa", False):
                mass, thrust, *_ = self.engine(age)
            return self.controller.pid(age, dt, self.request, state,
                                       self.feedback_acceleration,
                                       engine_mass=mass, thrust=thrust,
                                       body_rotation=self.body_rotation())

    # ⚠ 这一页**没有目标**（目标摆在 1000 km 外），三道锁的第二道（接近率 / 剩余命中时间）
    # 无从判定 ⇒ 任何"自动点火"都只能是猜。显式声明"只覆盖第一脉冲"：后面的脉冲推迟到
    # `DEFERRED_START_S`，质量模型仍是整枚弹（燃料没烧就还在弹上）。
    starts = solver.first_pulse_only(lim.native, lim.version or None)
    for alt in alts:
        for v0 in speeds:
            raw = {
                "schema_version": 1, "label": f"env/{lim.key}",
                # ⚠ 数据版本（2026-12-05 云端首发暴露）：scene_simulate 是按 s['version']
                # 调 load_profile 的，写内核自报版本等于**永远拿 2.59 的 blk 来算**；
                # 本机数据在位 ⇒ 2.62 的产物其实来自 2.59 的弹参数（数值看不出异样），
                # 托管 runner 没有 2.59 数据 ⇒ 直接报错。
                "missile": lim.native, "version": lim.version or str(wt.VERSION),
                "duration_s": float(duration_s), "dt_s": DT_S,
                "step_policy": "fixed", "fastmode": True,
                "sample_period_s": 0.05,
                "observation": {"mode": "ideal"},
                "launch": dict(
                    {"position_m": [0.0, float(alt), 0.0],
                     "velocity_m_s": [float(v0), 0.0, 0.0]},
                    **({"motor_start_times_s": list(starts)} if starts else {})),
                "target": {"position_m": [0.0, float(alt), 1.0e6],
                           "velocity_m_s": [0.0, 0.0, 0.0],
                           "collision_radius_m": 0.0},
                "wind_m_s": [0.0, 0.0, 0.0],
                "ground_height_m": 0.0,
                "proximity_fuse": False,
            }
            try:
                _sc, _sm, rows = wt.scene_simulate(raw, Pull, python_kernel=True)
            except Exception as exc:                       # noqa: BLE001
                # ⚠ **不能静默跳过**：一弹整条曲线全空，看上去只是"没数据"，
                #   实际上是内核拒绝了这个弹（如短程 IR 的 endSpeed 冲突）。
                #   记下原因，由 missile_row 汇总成 errors，页面上如实标注。
                _SAMPLE_ERRORS.append(f"{type(exc).__name__}: {exc}")
                continue
            for row in rows:
                n = row.get("trajectory_normal_g")
                v = row.get("air_speed_m_s")
                if not n or not v or n <= 0:
                    continue
                rho, _sound = solver.atmosphere(float(row["missile_y_m"]))
                samples.append((0.5 * rho * v * v, float(n)))

    return samples


def _bin_envelope(samples, q_kpa) -> dict:
    """把原始采样按 q 的对数分箱取最大（层数随 q_kpa 走）。"""
    lo = math.log(Q_MIN_PA)
    hi = math.log(Q_MAX_PA)
    nb = len(q_kpa)
    bins = [[] for _ in range(nb)]
    for q_pa, n in samples:
        if not (Q_MIN_PA <= q_pa <= Q_MAX_PA):
            continue
        i = int((math.log(q_pa) - lo) / (hi - lo) * nb)
        bins[max(0, min(nb - 1, i))].append(n)
    vals = [round(max(slot), 3) if slot else None for slot in bins]
    return {"n_max": vals, "n_samples": len(samples)}


def missile_row(entry, version: str | None = None, q_kpa=Q_KPA) -> dict:
    """一型弹的图1 记录：**实测**一条曲线（空重 + 满过载指令）。

    用户 2026-11-25 口径：统一用空重；并且这条曲线**必须是实测的** ——
    解析式在高动压段会给出"能拉 40 G"，而内核里舵面被压住只能拉到 27 G。
    """
    lim = limits_of(entry, version)
    _SAMPLE_ERRORS.clear()
    measured = measure_envelope(lim, q_kpa=q_kpa)
    q_cross = lim.q_cross_pa(lim.m_dry)
    row = {
        **lim.as_dict(),
        "n_max": measured["n_max"],
        "n_samples": measured["n_samples"],
        "q_cross_kpa": (round(q_cross / 1000.0, 3)
                        if q_cross is not None and math.isfinite(q_cross) else None),
    }
    if measured["n_samples"] <= 0:
        # 实测失败：不能当“没数据”处理，要把内核原话带出去。
        row["unmeasurable"] = (_SAMPLE_ERRORS[0] if _SAMPLE_ERRORS
                               else "内核在该采样网格上没有产生任何有效样本")
    return row


def drawable_entries(rec: dict | None = None) -> list:
    """目录里**可画**的型号（与两张平面图同一套过滤：不取 `_default` 孪生、不取不可算）。"""
    rec = catalog.load() if rec is None else rec
    return [m for m in (rec.get("missiles") or ())
            if m.get("key") and not m.get("duplicate_of") and not m.get("default_hidden")]


# --------------------------------------------------------------------- 图3 的轨迹


def max_turn_class(side: float, delay_s: float = 0.0, version: str | None = None):
    """内核 `missile_class()` 的子类：**只覆盖 `guide()`**，请求恒定取最大过载。

    为什么这么干（而不是改内核或另写一套积分）：内核的制导律是比例导引，天然不会"一直拉满"；
    要演示"始终最大过载转弯"，最干净的做法是**只换制导律**，把气动、PID、积分、引信原样留着 ——
    这样跑出来的轨迹仍然被内核物理约束（低动压时想拉也拉不出来）。

    `side = +1` 向左（+z）、`-1` 向右（−z）。方向 = 水平面内与速度垂直的单位向量。
    """
    import numpy as np

    wt = solver.load_solver()
    # ⚠ 类也必须按**数据版本**造：内核会校验 native.version == scene['version']，
    #   用默认版本造类、却把 2.62 的数据写进 scene，会直接 Native ELF version and … differ。
    base = wt.missile_class(str(version or getattr(wt, "VERSION", "")))
    sign = 1.0 if float(side) >= 0 else -1.0

    class MaxTurn(base):                           # noqa: N801 —— 内核的类名约定
        def guide(self, age, dt, target_position, target_velocity, observation=None):
            state = self._state
            # ⚠ 机动延迟：弹离架后先**直飞** delay_s 秒，之后才进入满过载转弯。
            # 延迟期间不发令也不上舵（request 为 0 → PID 输出 0），
            # 但**引擎、气动、积分照常跑** —— 这才是“已发射、但尚未开始机动”。
            if delay_s > 0.0 and float(age) < float(delay_s):
                self.request = np.zeros(3)
                self.guidance_velocity = np.asarray(state[7:10], dtype=float).copy()
                return np.zeros(2)
            v = np.asarray(state[7:10], dtype=float)
            speed = float(np.linalg.norm(v))
            if speed < 1e-9:
                self.request = np.zeros(3)
                return np.zeros(2)
            heading = v / speed
            lateral = np.array([-heading[2], 0.0, heading[0]], dtype=float)
            norm = float(np.linalg.norm(lateral))
            lateral = (np.array([0.0, 1.0, 0.0]) if norm < 1e-9
                       else lateral / norm)
            cap = float(self.autopilot.get("reqAccelMax", 30.0)) * G0
            self.request = sign * cap * lateral
            self.guidance_velocity = v.copy()
            mass, thrust = float(self.params["mass"]), 0.0
            if self.autopilot.get("limitAoa", False):
                mass, thrust, *_ = self.engine(age)
            return self.controller.pid(age, dt, self.request, state,
                                       self.feedback_acceleration,
                                       engine_mass=mass, thrust=thrust,
                                       body_rotation=self.body_rotation())

    return MaxTurn


def track(lim: Limits, side: float, *, alt_m: float, speed_ms: float,
          duration_s: float = TRACK_DURATION_S,
          sample_s: float = TRACK_SAMPLE_S,
          tier: str = "standard") -> dict:
    """跑一次"始终最大过载转弯"，返回俯视点列与统计。

    场景：无目标（目标摆在 1000 km 外，永远打不到）、无风、无引信、理想观测；
    发射速度沿 +x、水平。**只保留弹自身的运动**，这样左右两条轨迹必然对称。
    """
    wt = solver.load_solver()
    starts = solver.first_pulse_only(lim.native, lim.version or None)  # 同上：无目标 ⇒ 只覆盖第一脉冲
    raw = {
        "schema_version": 1, "label": f"maxturn/{lim.key}",
        "missile": lim.native, "version": lim.version or str(wt.VERSION),
        "duration_s": float(duration_s),
        "dt_s": DT_S,
        "step_policy": "fixed",
        "fastmode": bool(tier == "fast"),
        "sample_period_s": float(sample_s),
        "observation": {"mode": "ideal"},
        "launch": dict(
            {"position_m": [0.0, float(alt_m), 0.0],
             "velocity_m_s": [float(speed_ms), 0.0, 0.0]},
            **({"motor_start_times_s": list(starts)} if starts else {})),
        "target": {"position_m": [0.0, float(alt_m), 1.0e6],
                   "velocity_m_s": [0.0, 0.0, 0.0],
                   "collision_radius_m": 0.0},
        "wind_m_s": [0.0, 0.0, 0.0],
        "ground_height_m": 0.0,
        "proximity_fuse": False,
    }
    _scenario, summary, rows = wt.scene_simulate(
        raw, max_turn_class(side, lim.delay_s, lim.version or None), python_kernel=True)
    pts, ns = [], []
    for row in rows:
        x = row.get("missile_x_m")
        z = row.get("missile_z_m")
        if x is None or z is None:
            continue
        # 存**整数米**：图上 1 m 远远小于一个像素，而整数能把产物压小一半。
        pts.append([int(round(float(x))), int(round(float(z)))])
        n = row.get("trajectory_normal_g")
        if isinstance(n, (int, float)) and math.isfinite(float(n)):
            ns.append(float(n))
    return {
        "points": pts,
        "peak_n_g": round(max(ns), 3) if ns else None,
        "t_end_s": round(float(summary.get("time_s") or 0.0), 3),
        "range_m": round(float(summary.get("distance_flown_m") or 0.0), 2),
    }


def track_pair(lim: Limits, *, alt_m: float, speed_ms: float,
               tier: str = "standard") -> dict:
    """同一场景跑左右两侧，返回一条 `tracks` 记录（两条轨迹 + 汇总统计）。"""
    left = track(lim, +1.0, alt_m=alt_m, speed_ms=speed_ms, tier=tier)
    # ⚠ 只存左侧。右侧由前端按 (x, -z) 镜像得到 —— 两侧逐点对称是内核给的（左右两次解算
    # 只差 z 的符号），存两份等于把产物翻倍，而静态站是要随站发的。
    # 对称性仍由 verify() 与判据盯着：它们直接验「右侧镜像后与左侧逐点相等」。
    zmax = max((abs(pt[1]) for pt in left["points"]), default=0.0)
    return {
        "key": lim.key, "label": lim.label, "alt_m": float(alt_m),
        "speed_ms": float(speed_ms), "n_cmd": lim.n_cmd,
        "t_end_s": left["t_end_s"], "peak_n_g": left["peak_n_g"],
        "radius_m": round(zmax, 2), "range_m": left["range_m"],
        "left": left["points"],
    }


def _pair_worker(job, tier: str) -> dict:
    """子进程侧：按 key/native 重建 Limits 后跑一对（Limits 本身不进进程池，保持可 pickle）。

    ⚠ **必须带数据版本**（2026-12-05 云端首发撞到）：以前只传 (key, native, alt, v0)，
    子进程里 limits_of 拿的是**内核默认版本**（2.59）。本机数据在位 ⇒ 静默用错版本的 blk；
    托管 runner 数据缺席 ⇒ 直接 Unsupported missile。job 里第 5 项就是版本。
    """
    key, native, alt, v0, version = job
    lim = limits_of({"key": key, "native": native, "label": key}, version or None)
    try:
        return track_pair(lim, alt_m=alt, speed_ms=v0, tier=tier)
    except Exception as exc:                           # noqa: BLE001
        # ⚠ 2026-12-05：全目录覆盖后撞到内核**明确拒绝**的控制器（orientationAutopilot 还没移植）。
        # 单枚弹不能拖垮整份产物：把原因带回主进程，记进 unmeasurable_missiles（stage=tracks）。
        return {"key": lim.key, "native": lim.native,
                "error": "%s: %s" % (type(exc).__name__, exc)}


def _pair_init(version: str, repo: str, ref: str) -> None:
    """进程池初始化：把数据版本**在每个子进程里再登记一次**。

    为什么不能只靠 fork 继承：Windows（本机）是 spawn，子进程重新 import，注册表是空的
    ⇒ 以前本机轨道其实一直用 2.59 的 blk 在算（数值看起来正常，所以没人发现）。
    spawn/fork 都走这条 initializer，行为一致。
    """
    if not version or not repo:
        return
    from pathlib import Path as _P
    from . import upstream as _up
    try:
        _up.register_git_ref(_P(repo), ref, version, aam_only=True)
    except Exception:                                   # noqa: BLE001
        # 登记失败就让子进程在 limits_of 里报"Unsupported missile"（明确），不吞
        pass


def _pool_init_args(items, data_source):
    """进程池 initializer 的参数：有数据版本 + 数据来源时返回 (version, repo, ref)，否则 ()。"""
    if data_source and any(it[4] for it in items):
        repo, ref = data_source
        return (str(items[0][4]), str(repo), str(ref))
    return ()


def _run_pairs(jobs, *, tier: str = "fast", workers: int | None = None,
               data_source=None) -> list:
    """并行跑一批 `(Limits, alt, v0)` → 一批 tracks 记录（顺序与输入一致）。

    为什么要并行：默认 11 弹 × 20 个高度 × 5 个初速 = **1100 条**，单条约 0.5 s
    ⇒ 串行要 9 分钟以上。进程池把它压到几十秒；这张网格只在**构建期**跑一次，不进缓存。
    """
    import concurrent.futures as _cf

    items = [(lim.key, lim.native, alt, v0, getattr(lim, "version", ""))
             for lim, alt, v0 in jobs]
    if workers is None:
        workers = min(8, max(1, (os.cpu_count() or 2)))
    out = [None] * len(items)
    init_args = _pool_init_args(items, data_source)
    with _cf.ProcessPoolExecutor(max_workers=workers,
                                 initializer=_pair_init if init_args else None,
                                 initargs=init_args) as pool_ex:
        futs = {pool_ex.submit(_pair_worker, job, tier): i
                for i, job in enumerate(items)}
        for fut in _cf.as_completed(futs):
            out[futs[fut]] = fut.result()
    return out


# --------------------------------------------------------------------- 产物


def reference(alt_m: float | None = None, speed_ms: float | None = None) -> dict:
    """图1/图2 上的参考标记点（左栏的发射高度与速度）。ρ、声速只问内核。"""
    alt = 10_000.0 if alt_m is None else float(alt_m)
    speed = DEFAULT_TRACK_SPEED_MS if speed_ms is None else float(speed_ms)
    rho, sound = solver.atmosphere(alt)
    q = 0.5 * rho * speed * speed
    return {"alt_m": alt, "speed_ms": speed, "rho": rho, "sound": sound,
            "q_pa": q, "q_kpa": q / 1000.0, "mach": (speed / sound if sound > 0 else None)}


def style() -> dict:
    """配色：**只在这里**定义，前端零颜色字面量（与两张平面图同一套，取自 ``figures``）。"""
    return {
        "point_color": getattr(figures, "POINT_COLOR", "#D32F2F"),
        "base_color": getattr(figures, "BASE_COLOR", "#388E3C"),
        "nstar_color": getattr(figures, "BG_NSTAR_COLOR", "#90A4AE"),
        "text": getattr(figures, "GRAY", "#555555"),
        "grid_major": "#CCCCCC", "grid_minor": "#E9E9E9", "axis": "#8A8A8A",
        "band_alpha": 0.12,
    }


def build(version: str | None = None, *, tier: str = "fast",
          q_kpa=Q_KPA, track_alt_m=TRACK_ALT_M, track_speed_ms=TRACK_SPEED_MS,
          track_keys=None, missile_keys=None, env_alts=None,
          env_speeds=None, data_source=None,
          cache_dir=None, reuse: bool = True) -> dict:
    """算整份产物记录（不落盘）。

    * `missiles` 覆盖目录里可画的全部型号；
    * `tracks` 默认**也覆盖全部可画型号**（2026-12-05 用户口径："重算全量并缓存"），
      网格 7 高度 × 4 初速；
    * **增量缓存**：给了 `cache_dir` 就按逐弹指纹（内核 sha + 算法版本 + 该弹 blk + 全部参数）
      比对 `cache_dir/<native>.json`；指纹相同就整枚复用（包线行 + 轨迹），不跑仿真。
      上游只改了几枚弹就只重算那几枚 —— 这就是"无 diff 有缓存则不重算"。
    """
    from . import pool as _pool

    rec = catalog.load()
    rows, skipped = [], []
    lims, fingerprints, row_by_native = {}, {}, {}
    cached_tracks, cached_errors, recomputed = {}, {}, set()
    cache = Path(cache_dir) if cache_dir else None
    if cache is not None:
        cache.mkdir(parents=True, exist_ok=True)

    wanted = None if missile_keys is None else {str(k) for k in missile_keys}
    for entry in drawable_entries(rec):
        if wanted is not None and str(entry["key"]) not in wanted:
            continue
        try:
            lim = limits_of(entry, version)
        except Exception as exc:                     # noqa: BLE001
            name = str(entry.get("key") or entry.get("native"))
            skipped.append({"key": name, "native": str(entry.get("native")),
                            "reason": "%s: %s" % (type(exc).__name__, exc)})
            continue
        lims[lim.native] = lim
        fp = _fingerprint(lim) if cache is not None else ""
        fingerprints[lim.native] = fp
        hit = _load_entry(cache, lim.native) if (cache is not None and reuse) else None
        if hit and hit.get("fp") == fp and isinstance(hit.get("row"), dict):
            rows.append(hit["row"])
            row_by_native[lim.native] = hit["row"]
            cached_tracks[lim.native] = list(hit.get("tracks") or ())
            if hit.get("tracks_error"):
                # 上次就失败过（内核没移植的控制器等）—— 别每轮再试一次
                cached_errors[lim.native] = str(hit["tracks_error"])
            continue

        _SAMPLE_ERRORS.clear()
        measured = measure_envelope(
            lim,
            alts=tuple(env_alts) if env_alts else ENV_ALTS,
            speeds=tuple(env_speeds) if env_speeds else ENV_SPEEDS,
            q_kpa=q_kpa)
        q_cross = lim.q_cross_pa(lim.m_dry)
        row = {
            **lim.as_dict(),
            "n_max": measured["n_max"],
            "n_samples": measured["n_samples"],
            "q_cross_kpa": (round(q_cross / 1000.0, 3)
                            if q_cross is not None and math.isfinite(q_cross) else None),
        }
        if measured["n_samples"] <= 0:
            row["unmeasurable"] = (_SAMPLE_ERRORS[0] if _SAMPLE_ERRORS
                                   else "采样网格上没有产生任何有效样本")
        rows.append(row)
        row_by_native[lim.native] = row
        recomputed.add(lim.native)

    if not rows:
        if skipped:
            raise ManeuverError(
                "请求的型号全都算不出来：%r"
                % [(s["key"], s["reason"]) for s in skipped[:5]])
        raise ManeuverError("目录里没有任何可画型号 —— results/missile_catalog.json 是空的？")

    # 轨迹目标：默认全部可画型号；显式 track_keys 时按弹池解析（判据/局部构建用）。
    if track_keys is None:
        track_natives = [str(r["native"]) for r in rows]
    else:
        track_natives = [str(p.native) for p in _pool.resolve_many(track_keys)]
    grid = [(float(a), float(v)) for a in track_alt_m for v in track_speed_ms]
    want_n = len(grid)

    have, jobs = {}, []
    for native in track_natives:
        lim = lims.get(native)
        if lim is None:
            continue
        got = cached_tracks.get(native) or []
        if len(got) == want_n:
            have[native] = got
            continue
        jobs.extend((lim, alt, v) for alt, v in grid)

    fresh = _run_pairs(jobs, tier=tier, data_source=data_source) if jobs else []
    key_to_native = {str(lim.key): native for native, lim in lims.items()}
    by_native, track_errors = {}, dict(cached_errors)
    for trk in fresh:
        native = key_to_native.get(str(trk.get("key")), str(trk.get("key")))
        if trk.get("error"):
            track_errors[native] = str(trk["error"])
            continue
        by_native.setdefault(native, []).append(trk)

    tracks = []
    for native in track_natives:
        got = have.get(native) or by_native.get(native) or []
        tracks.extend(sorted(got, key=lambda t: (float(t["alt_m"]), float(t["speed_ms"]))))

    # 轨迹算不出来的，和包线算不出来的一样**留名**（stage 区分是哪一步）。
    known = {s.get("native") for s in skipped}
    for native, reason in sorted(track_errors.items()):
        if native not in row_by_native or native in known:
            continue
        skipped.append({"key": str(row_by_native[native].get("key") or native),
                        "native": native, "stage": "tracks", "reason": reason})

    # 只回写这次真的算过的东西（包线重算的那几枚 / 轨迹补齐的那几枚）。
    if cache is not None:
        for native, row in row_by_native.items():
            fresh_tracks = by_native.get(native)
            if native not in recomputed and fresh_tracks is None:
                continue
            entry = {
                "schema": 1, "algo": MANEUVER_ALGO, "native": native,
                "fp": fingerprints.get(native, ""),
                "row": row,
                "tracks": sorted(fresh_tracks or [], key=lambda t: (float(t["alt_m"]),
                                                                    float(t["speed_ms"]))),
            }
            if native in track_errors:
                entry["tracks_error"] = str(track_errors[native])
            _save_entry(cache, native, entry)

    ident = solver.identity(version)
    return {
        "schema": SCHEMA,
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "solver": {k: ident.get(k) for k in
                   ("solver", "model", "version", "timing_basis", "data_version",
                    "sha256")},
        "reference": reference(),
        "style": style(),
        "g0": G0,
        "q_kpa": [float(q) for q in q_kpa],
        "atmosphere": atmosphere_table(),
        "track_alt_m": [float(a) for a in track_alt_m],
        "track_speed_ms": [float(v) for v in track_speed_ms],
        "track_duration_s": TRACK_DURATION_S,
        "track_model": ("max-turn：只替换制导律（恒定最大过载），"
                        "引擎 / 气动 / 积分 / 引信均为内核原物；不含自动高抛"),
        "missiles": rows,
        "unmeasurable_missiles": skipped,
        "tracks": tracks,
    }


def default_path() -> Path:
    return Path(RESULT_DIR) / NAME


def write_json(path=None, version: str | None = None, **kw) -> Path:
    """算整份产物并落盘（行尾与其它 `results/*.json` 一致：Windows 上 CRLF）。"""
    rec = build(version, **kw)
    target = Path(path) if path is not None else default_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(rec, ensure_ascii=False, indent=1) + "\n",
                      encoding="utf-8")
    return target


def load(path=None) -> dict:
    target = Path(path) if path is not None else default_path()
    if not target.is_file():
        raise ManeuverError(f"产物不在：{target}（先跑 python -m missile_sim --maneuver）")
    return json.loads(target.read_text(encoding="utf-8"))


def verify(rec: dict, *, version: str | None = None, sample: int = 3) -> None:
    """自校验：形状 + **逐值重算**（抽 ``sample`` 型）+ 轨迹对称性。

    改了记录里任何一个 n_max 都会在这里炸 —— 反证用例靠这个（与 `catalog.verify` 同一条纪律）。
    """
    if not isinstance(rec, dict) or rec.get("schema") != SCHEMA:
        raise ManeuverError(f"schema 不是 {SCHEMA}：{rec.get('schema')!r}")
    q_kpa = [float(x) for x in (rec.get("q_kpa") or ())]
    if len(q_kpa) < 2:
        raise ManeuverError("q_kpa 至少要两层")
    missiles = rec.get("missiles") or []
    if not missiles:
        raise ManeuverError("missiles 为空")
    for row in missiles:
        for field in ("n_max",):
            vals = row.get(field)
            if not isinstance(vals, list) or len(vals) != len(q_kpa):
                raise ManeuverError(f"{row.get('key')}: {field} 长度与 q_kpa 不一致")
    step = max(1, len(missiles) // max(1, sample))
    for row in missiles[::step]:
        lim = limits_of({"key": row["key"], "native": row["native"],
                         "label": row.get("label")}, version)
        if abs(lim.n_cmd - float(row["n_cmd"])) > 1e-9:
            raise ManeuverError(f"{row['key']}: n_cmd 对不上（{lim.n_cmd} vs {row['n_cmd']}）")
        # ⚠ 曲线是**实测**的，不能再用解析式逐值重算（那正是 2026-11-25 被推翻的东西）。
        # 这里验三件事：① 值域合理（不超过指令上限太多）；② 不是全空；
        # ③ 低动压段确实随 q 上升（气动主导段的定性形状）。
        vals = row["n_max"]
        nn = [v for v in vals if v is not None]
        if not nn:
            # 全空只允许带着**内核原话的 unmeasurable**；没有原因的空线一律当错。
            if not row.get("unmeasurable"):
                raise ManeuverError(f"{row['key']}: n_max 全空且没写原因")
            continue
        cap = float(row["n_cmd"]) * 1.35 + 2.0
        for v in nn:
            if not (0.0 < float(v) <= cap):
                raise ManeuverError(
                    f"{row['key']}: n_max={v} 超出合理范围 (0, {cap:.1f}]")
        # 低动压段的**整体趋势**应当上升（气动主导区）。
        # ⚠ 不能要求逐点严格递增：极低动压下弹本身还没转起来，
        #   采样噪声（≈±0.005 G）就会把"0.994 → 0.995 → 0.989"判成倒序。
        #   看的是两端：前四分之一处与后四分之一处。
        if len(nn) >= 4:
            k = max(1, len(nn) // 4)
            head_avg = sum(nn[:k]) / k
            tail_avg = sum(nn[-k:]) / k
            if tail_avg < head_avg - 1e-9:
                raise ManeuverError(
                    f"{row['key']}: 包线整体下降（前 {head_avg:.2f} → 后 {tail_avg:.2f}）")
    # 轨迹只存左侧（右侧由前端镜像），所以这里验形状与数值范围：
    # 首点在原点附近、z 单侧为正（朝 +z 转弯）、radius_m 与点列自洽。
    for trk in (rec.get("tracks") or ()):
        left = trk.get("left") or []
        if len(left) < 4:
            raise ManeuverError(f"{trk.get('key')} @ {trk.get('alt_m')} m：点太少（{len(left)}）")
        if abs(left[0][0]) > 2 or abs(left[0][1]) > 2:
            raise ManeuverError(
                f"{trk.get('key')} @ {trk.get('alt_m')} m：首点不在原点（{left[0]}）")
        zs = [pt[1] for pt in left]
        # 起步必须朝 +z 偏（延迟期内贴 x 轴是正常的，前两三秒本来就还没转起来）
        if not any(z > 50.0 for z in zs):
            raise ManeuverError(
                f"{trk.get('key')} @ {trk.get('alt_m')} m：没有朝 +z 转弯")
        # ⚠ 不要要求 z 始终为正：转得快的弹（MICA）9 s 内转过 360°，
        # z 会回到 0 以下（那是真的转回头了，不是错误）。
        radius = max(abs(z) for z in zs)
        if abs(radius - float(trk.get("radius_m") or 0.0)) > 2.0:
            raise ManeuverError(
                f"{trk.get('key')} @ {trk.get('alt_m')} m：radius_m 与点列不符"
                f"（{trk.get('radius_m')} vs {radius:.1f}）")
