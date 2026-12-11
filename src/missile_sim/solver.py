# -*- coding: utf-8 -*-
"""**与 `vendor/wt-missile/` 的唯一接触面** —— 换求解器只需要改这一个文件。

对外只有四个函数：

    load_solver()                  懒加载 + SHA-256 校验（不符即 SolverUnavailable）
    identity()                     求解器与资源的身份块（不跑积分）
    profile(native_name)           读一份 blk 参数块（弹池现算 ΔV/BC 用）
    run(scene, …)                  跑一次，返回结构化 `Shot`

另有 `cpa_of(scene, …)`：**真最近接近距离**（关掉引信复跑一次量的几何量）。
这是 A5 缺陷的修复落点 —— 内核的 `minimum_separation_until_event_m` 在命中时**等于引信半径**，
不是脱靶量，见 `Shot` 的 docstring。

**乘数不在这里算**：`Scaling` 由 `mapping.py`（ΔV/BC）与 `bg.py`（β/γ）产出，本模块只负责施加 ——
把 `thrust_scale` 乘到 `force`/`force1`、`cx_scale` 乘到 `CxK`、`cxaoa_scale` 乘到 `CxAoA`，
再交给求解器。
施加方式是 monkeypatch 求解器的模块级 `load_profile`（`compiled_simulate` 与
`scene_simulate` 都走它，所以 C 档同样吃到乘数），调用结束在 `finally` 里还原。
"""

from __future__ import annotations

import hashlib
import importlib
import json
import math
import sys
import warnings
from dataclasses import replace
from pathlib import Path

from .spec import (HIT_EVENTS, SOLVER_DT, VENDOR_DIR, VERSION_28, Scaling, Scene, Shot)

# vendor 只读副本的身份。改这里等于改 vendor —— 升级流程见 vendor/wt-missile/VENDOR.md
SOLVER_FILE = "wt_missile.py"
SOLVER_SHA256 = "48e230c3da49e6e2cf146d90be70bf52aae0045c42a5b2ea154e7178d386fc55"
# ⚠ 2026-12-01：本轮改了 unsupported()（放行条件点火、仍拒绝冲压巡航），
#   按 VENDOR.md 协议同步哈希；fast 编译缓存需重建。

# 内核 `CxAoA` 的兜底值（`wt_missile.py:780`、`:1269`）。11 型 blk 里都没有这个字段，
# 所以实际生效值恒为 9.0 —— 但**不要**在别处硬写 9.0，一律走 `effective_cx_aoa()`。
KERNEL_CX_AOA_DEFAULT = 9.0

_SOLVER = None


class SolverUnavailable(RuntimeError):
    """vendor 求解器不可用：目录缺失、哈希不符、清单损坏或导入失败。"""


# --------------------------------------------------------------------- 加载与身份


def solver_file() -> Path:
    return VENDOR_DIR / SOLVER_FILE


def file_sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_solver(*, verify: bool = True):
    """把 vendor 目录挂上 `sys.path` 后 import；进程内只加载一次。

    目录名带连字符（`wt-missile`）不能当包名，但 `wt_missile.py` 本身是合法模块名，
    所以挂目录即可 —— 子进程里同样有效（worker 重新 import 本模块即完成加载）。
    """
    global _SOLVER
    if _SOLVER is not None:
        return _SOLVER
    p = solver_file()
    if not p.is_file():
        raise SolverUnavailable(f"vendor 求解器不在：{p}（见 vendor/wt-missile/VENDOR.md）")
    if verify:
        got = file_sha256(p)
        if got != SOLVER_SHA256:
            raise SolverUnavailable(
                f"vendor 求解器哈希不符：{got}（期望 {SOLVER_SHA256}）。"
                "该目录是只读副本，升级流程见 vendor/wt-missile/VENDOR.md")
    d = str(VENDOR_DIR)
    if d not in sys.path:
        sys.path.insert(0, d)
    try:
        _SOLVER = importlib.import_module("wt_missile")
    except Exception as exc:                                    # noqa: BLE001
        raise SolverUnavailable(f"vendor 求解器导入失败：{type(exc).__name__}: {exc}") from exc
    return _SOLVER


def release_solver() -> None:
    """丢掉本进程缓存的模块句柄（测试用；正常流程不需要）。

    ⚠ 必须**连点火规则缓存一起清**：那些规则是从 profile() 读出来的，换了内核句柄
    （或被测试桩替换过）之后旧规则就是另一个版本的说法，留着会静默错判。
    """
    global _SOLVER
    _SOLVER = None
    _IGNITION_RULES.clear()
    _MOTOR_BLOCKS.clear()


# --------------------------------------------------------------- 数据版本（2026-12-04）

#: 已经就「注册了新版本却没显式传 version」告过警的 `(内核默认版本, 其它版本)` 组合。
#: 只告一次：同一条静默路径不该在每个格点上刷屏，但**必须**有人看见过。
_WARNED_DEFAULT_VERSION: set = set()


def default_version() -> str:
    """内核自带的那个数据版本（= 内核 `VERSION`，本机是 `2.59.0.28`）。"""
    return str(getattr(load_solver(), "VERSION", VERSION_28))


def registered_versions() -> tuple:
    """内核当前**登记过**的版本（含自带的 2.59.0.28 / 2.59.0.22），按字面序。

    来源是 `wt_missile.PROFILES_BY_VERSION` —— 上游数据经 `upstream.register_*()` 进来之后
    它就变长，所以这个函数是「哪些版本现在真的能用」的唯一答案。
    """
    table = getattr(load_solver(), "PROFILES_BY_VERSION", {}) or {}
    return tuple(sorted(str(v) for v in table))


def _warn_default_version(base: str, others: tuple) -> None:
    key = (base, tuple(others))
    if key in _WARNED_DEFAULT_VERSION:
        return
    _WARNED_DEFAULT_VERSION.add(key)
    warnings.warn(
        "内核已登记别的数据版本 %s，但这次调用**没有显式传 version** —— "
        "实际用的是 %s 的数据（产物里记作 data_version）。要用新数据请传 version=…，"
        "否则「登记了 2.61 却在算 2.59」这件事只能靠这条警告发现。"
        % (", ".join(others), base),
        RuntimeWarning, stacklevel=3)


def resolve_version(version=None) -> str:
    """把调用方给的版本折成内核认的版本号。**三条纪律**：

    ① `version=None` ⇒ 内核自带的那个版本；但**只要登记过别的版本就告警**（见
       `_warn_default_version`）—— 这是「注册了 2.61 却仍在用 2.59」唯一不静默的出口；
    ② 给了没登记过的版本 ⇒ `SolverUnavailable`，**不回落、不猜**；
    ③ 只做解析，不碰数据、不读盘。
    """
    base = default_version()
    table = getattr(load_solver(), "PROFILES_BY_VERSION", {}) or {}
    if version is None or str(version) == "":
        others = tuple(sorted(str(v) for v in table if str(v) != base))
        if others:
            _warn_default_version(base, others)
        return base
    v = str(version)
    if v not in table:
        known = ", ".join(sorted(str(x) for x in table)) or "（空）"
        raise SolverUnavailable(
            "未登记的数据版本 %r —— 已登记的是：%s。上游数据先经 "
            "missile_sim.upstream.register_git_ref() / register_datamine_dir() 登记，"
            "内核侧对应 wt_missile.register_version()；未登记的版本一律拒绝，不回落。"
            % (v, known))
    return v

def _manifest() -> dict:
    try:
        wt = load_solver()
        path = VENDOR_DIR / "inputs" / "resources" / str(wt.VERSION) / "manifest.json"
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:                                           # noqa: BLE001
        return {}


def output_columns() -> tuple:
    """内核**逐采样输出列**的名字元组（`_CF_COLUMNS`）。换内核时这是硬契约之一。"""
    wt = load_solver()
    return tuple(getattr(wt, "_CF_COLUMNS", ()) or ())


def output_schema() -> dict:
    """输出 schema 的身份：列数 + 列名指纹 + 末三列。

    ⚠ **为什么不 bump `MODEL`**：`MODEL`（`python-game-6dof-v1`）描述的是**物理**。2026-10-02 那次
    扩列（65 → 68 列）物理逐位未变（同一进程里新旧内核各跑一遍，金标工况 2170 行 × 既有 65 列
    0 处差异），所以物理身份不该改；**变的是输出 schema**，那就单独给 schema 一个身份 ——
    这样"按列读产物"的消费者能自己发现 schema 变了，而不会看到物理模型莫名升了个版本号。
    """
    cols = output_columns()
    return {
        "output_columns": len(cols),
        "output_columns_sha256": hashlib.sha256(" ".join(cols).encode("utf-8")).hexdigest(),
        "output_columns_tail": list(cols[-3:]),
    }


def identity(version=None) -> dict:
    """身份块（不跑积分）。进每条记录的 `engine` 与 manifest。

    `version` 是**内核自报**的版本（物理/步长取证口径的来源），
    `data_version` 才是**这份产物用的数据**是哪一版 —— 两者可以不同（上游 2.61 的数据
    跑在 2.59 的物理常量上），所以**必须分开写**，别让产物自称成另一版（见 docs/SOLVER-API.md §2）。
    """
    wt = load_solver()
    data_version = str(version or getattr(wt, "VERSION", VERSION_28))
    try:
        rel = str(solver_file().relative_to(VENDOR_DIR.parent.parent))
    except ValueError:                                          # pragma: no cover
        rel = str(solver_file())
    return {
        "solver": "wt-missile",
        "model": str(getattr(wt, "MODEL", "")),
        "version": str(getattr(wt, "VERSION", "")),
        # 步长依据（2026-12-04）：上游数据可以换版本，但物理常量/步长仍标它从哪来。
        "timing_basis": str(getattr(wt, "TIMING_BASIS_BY_VERSION", {}).get(data_version)
                            or getattr(wt, "UPSTREAM_TIMING_BASIS",
                                       getattr(wt, "VERSION", ""))),
        # 这份产物**实际用的数据**是哪一版（= 调 load_profile 时传的 version）。
        "data_version": data_version,
        "file": rel,
        "sha256": SOLVER_SHA256,
        "archive_sha256": _manifest().get("archive_sha256"),
        "n_profiles": len(getattr(wt, "PROFILES", ()) or ()),
        "elf_executed": False,
        "formula_basis_elf_sha256": str(getattr(wt, "ELF_SHA256", "")),
        **output_schema(),
    }


def profile(native_name: str, version: str | None = None) -> dict:
    """读一份 blk 参数块。`native_name` 是求解器预设名（如 `cn_pl12`）。

    `version` 走 `resolve_version()`：没登记过的版本**当场拒绝**（不回落 2.59），
    没传版本而登记过别的版本**告警一次** —— 见该函数的 docstring。
    """
    wt = load_solver()
    params, _ident = wt.load_profile(str(native_name), resolve_version(version))
    return params


def profile_identity(native_name: str, version: str | None = None) -> dict:
    """连同资源出处一起返回（弹池要把它记进产物）。"""
    wt = load_solver()
    _params, ident = wt.load_profile(str(native_name), resolve_version(version))
    return dict(ident or {})


def supported(native_name: str, version: str | None = None) -> str | None:
    """返回拒绝原因；可算则返回 None。求解器对不支持的型号是**硬拒绝**，不做近似替代。"""
    wt = load_solver()
    return wt.unsupported(profile(native_name, version))


def preset_names(version=None) -> tuple:
    """**求解器预设全表**（顺序 = 内核 `PROFILES`；给了 `version` 就是那一版的登记名单）。

    ⚠ 与 `pool.POOL`（我们默认的 11 弹对比集）是两件事：这里是内核认得的**全部**预设
    （2.59.0.28 = 168 条，seeker 全是 IR/ARH 的对空弹）。要枚举"全弹池"就用它，
    不要在别处再抄一份名单。见 `catalog.py` 与 `docs/STATIC-LAYER-REALTIME.md`。
    """
    wt = load_solver()
    if version is None:
        return tuple(str(n) for n in (getattr(wt, "PROFILES", ()) or ()))
    fn = getattr(wt, "preset_names_for", None)
    if callable(fn):
        return tuple(str(n) for n in (fn(resolve_version(version)) or ()))
    table = getattr(wt, "PROFILES_BY_VERSION", {}) or {}
    return tuple(str(n) for n in (table.get(resolve_version(version), ()) or ()))


#: 上游登记的**预设元信息**旁表：{version: {native: {seeker, resource, …}}}。
#: 由 `upstream.register_profiles(metadata=…)` 填 —— 内核自带的 PRESETS 只有 2.59 那一份，
#: 新版本的新弹要靠这张旁表才写得出 seeker / 出处（catalog 会读）。
PRESET_INFO_EXTRA: dict = {}


def preset_info(native_name: str, version=None) -> dict:
    """预设的元信息（`seeker` / `resource` / `resource_sha256` / `bullet_name` …）。

    未知名字返回 `{}`（不抛错）—— 调用方按"没有元信息"处理，别猜。

    ⚠ 内核的 `PRESETS` 表**只有自带版本那一份**（2.59.0.28）。要另一版的数据时，
    `seeker`/`bullet_name` 这类**与数值无关**的元信息仍取自它（表本身不分版本），
    但 `resource` / `resource_sha256` 会被换成上游口径 —— 否则产物会把 2.59 那份
    blk 的出处挂在 2.61 的数值上（张冠李戴，而且看不出来）。
    """
    wt = load_solver()
    v = str(resolve_version(version))
    extra = (PRESET_INFO_EXTRA.get(v) or {}).get(str(native_name))
    table = getattr(wt, "PRESETS", {}) or {}
    info = dict(table.get(str(native_name)) or {})
    if extra:
        # 上游登记时写下的那一份**优先**：它是这一版数据的出处（内核表是 2.59 的）。
        info.update({k: val for k, val in extra.items() if val not in (None, "")})
        info.setdefault("metadata_version", str(getattr(wt, "VERSION", VERSION_28)))
        return info
    if info and v != str(getattr(wt, "VERSION", VERSION_28)):
        info["resource"] = "upstream/%s/%s" % (v, native_name)
        info["resource_sha256"] = ""        # 上游那份 blk 的哈希没登记 ⇒ 留空，不猜
        info["metadata_version"] = str(getattr(wt, "VERSION", VERSION_28))
    return info


# ---- 内核的阻力/大气子函数：β–γ 平面的派生指标要用，按本模块定位只在这里暴露 ----


def mach_function(mach: float) -> float:
    """内核的 `f(M)`：零升阻力的马赫修正因子（五段式）。

    `β–γ` 平面的 `Q = √(β·γ·F/f)`、`n*`、`R`、`β_eff` 都要用它，而它在内核里是**私有**
    实现（`wt_missile._mach_function`）。本模块是唯一与 vendor 的接触面，所以包在这里，
    业务模块不直接碰下划线函数 —— 内核升级改名时只有这一处要跟着动。
    """
    wt = load_solver()
    fn = getattr(wt, "_mach_function", None)
    if not callable(fn):
        raise SolverUnavailable("内核没有 _mach_function —— 版本变了？见 vendor/wt-missile/VENDOR.md")
    return float(fn(float(mach)))


def atmosphere(alt_m: float) -> tuple:
    """内核的标准大气：返回 `(rho_kg_m3, sound_speed_m_s)`。

    用于把 `β–γ` 的参考工况（高度 + 速度）换成动压 `q` 与马赫数 `M`。
    """
    wt = load_solver()
    fn = getattr(wt, "_atmosphere", None)
    if not callable(fn):
        raise SolverUnavailable("内核没有 _atmosphere —— 版本变了？见 vendor/wt-missile/VENDOR.md")
    rho, sound = fn(float(alt_m))
    return float(rho), float(sound)


def effective_cx_aoa(params: dict) -> float:
    """内核**实际生效**的 `CxAoA`：blk 缺省兜底 `KERNEL_CX_AOA_DEFAULT`，再按
    `applyWingAreaMultToCxAoA` 乘 `wingAreaMult²`（`wt_missile.py:780-782` 的逐行复刻）。

    为什么需要它：`_apply()` 施加 `cxaoa_scale` 时拿到的只有**原始 blk 字典**，
    而内核读的是「兜底 + 乘 wingAreaMult²」之后的**有效值**。用它把有效值算准，
    再把 `applyWingAreaMultToCxAoA` 一并关掉，内核就不会第二次乘。
    正确性由 `tests/test_solver_api.py` 对着 `body_aero()` 逐弹对拍守住。
    """
    raw = params.get("CxAoA")
    if not isinstance(raw, (int, float)):
        raw = KERNEL_CX_AOA_DEFAULT
    if params.get("applyWingAreaMultToCxAoA"):
        w = params.get("wingAreaMult")
        if isinstance(w, (int, float)):
            raw = float(raw) * float(w) ** 2
    return float(raw)


def body_aero(native_name: str, version: str | None = None) -> tuple:
    """内核实际使用的 `(cx_aoa, CyK)`，直接问内核要。

    这两个量在 11 型 blk 里**都不存在**，内核分别兜底 `9.0` / `2.2`
    （`wt_missile.py:780`、`:760`），而且 `cx_aoa` 还会按 `applyWingAreaMultToCxAoA`
    乘 `wingAreaMult²`。与其在业务代码里把这几条规则抄一遍（抄错也不报错），
    不如构造一次内核的 `Body` 把值读出来 —— 规则只有内核一处权威。
    """
    wt = load_solver()
    body = wt.Body(dict(profile(native_name, version)))
    return float(body.cx_aoa), float(body.cy)


# --------------------------------------------------------------------- 场景装配


def _launch_dict(scene: Scene) -> dict:
    """`Scene` 的发射段。

    `motor_start_times_s` 只在双脉冲（多 motor）时才传；它控制各 motor 的点火 age，
    由 `ignition.plan_two_pass()` 算出来。不传就走内核默认（顺序串联）。
    """
    out = {"position_m": [float(x) for x in scene.launch_position_m],
           "velocity_m_s": [float(x) for x in scene.launch_velocity_m_s]}
    starts = getattr(scene, "motor_start_times_s", None)
    if starts:
        out["motor_start_times_s"] = [float(x) for x in starts]
    return out

def scenario_dict(scene: Scene, *, missile: str, tier: str = "standard",
                  version=None) -> dict:
    """`Scene` + 基准弹 → 求解器的高级场景 dict。

    三个刻意的选择：
      * `sample_period_s=None` —— 逐物理步输出；给显式周期会让求解器放弃 C 快路径；
      * `step_policy="fixed"` + 客户端时钟 —— 同上，是快路径条件；
      * `fastmode = (tier == "fast")` —— 档位只影响算术路径，不影响物理。

    `Scaling` 不参与本 dict：乘数走 `load_profile` 那条路施加（见 `run`）。

    `version` 是**数据版本**（不是内核自报版本）：它原样写进 `"version"`，内核据此
    走 `load_profile(name, version)`。默认 = 内核自带那一版，但**登记过别的版本又没显式传**时
    会告警（`resolve_version()`）—— 2026-12-04 之前这里硬编码 `VERSION_28`，
    于是登记了 2.61 的数据、解算却静默读 2.59（最要紧的那种"看起来一切正常"）。
    """
    _raise_scene(scene)
    raw = {
        "schema_version": 1,
        "label": f"wtgame/{tier}/{missile}",
        "missile": str(missile),
        "version": resolve_version(version),
        "duration_s": float(scene.duration_s),
        "dt_s": float(scene.dt_s or SOLVER_DT),
        "step_policy": "fixed",
        "fastmode": tier == "fast",
        "sample_period_s": None,
        "observation": {"mode": str(scene.observation)},
        "launch": _launch_dict(scene),
        "target": {"position_m": [float(x) for x in scene.target_position_m],
                   "velocity_m_s": [float(x) for x in scene.target_velocity_m_s],
                   "collision_radius_m": float(scene.hit_radius_m)},
        "wind_m_s": [float(x) for x in (scene.wind_m_s or (0.0, 0.0, 0.0))],
        "ground_height_m": float(scene.ground_height_m),
        "proximity_fuse": bool(scene.proximity_fuse),
    }
    if scene.maneuvers:
        raw["target"]["maneuvers"] = [
            {"time_s": float(t), "acceleration_m_s2": [float(x) for x in a]}
            for t, a in scene.maneuvers]
    return raw


#: `ignition_rules()` 的进程内缓存：`(missile, version)` → 规则元组。
#: 空元组 = 这枚弹**没有**条件点火（传统单脉冲 / 冲压巡航），`run()` 直接走一遍。
_IGNITION_RULES: dict = {}

#: `motor_blocks()` 的进程内缓存：`(missile, version)` → 发动机块名元组。
_MOTOR_BLOCKS: dict = {}


def motor_blocks(missile: str, version: str | None = None) -> tuple:
    """这枚弹的发动机块名（**缓存**），数量 = `motor_start_times_s` 要给的个数。"""
    key = (str(missile), str(version or VERSION_28))
    hit = _MOTOR_BLOCKS.get(key)
    if hit is not None:
        return hit
    from . import ignition as _ign

    try:
        blocks = _ign.motor_blocks(profile(key[0], version))
    except Exception:                                           # noqa: BLE001
        blocks = ()
    _MOTOR_BLOCKS[key] = blocks
    return blocks


def first_pulse_only(missile: str, version: str | None = None):
    """「只用第一脉冲」的 `motor_start_times_s`（单 motor 弹返回 `None` = 内核默认）。

    给**没有目标**的口径用（机动页的最大过载包线与最大过载转弯）：那里目标摆在 1000 km 外，
    三道锁的第二道（接近率 / 剩余命中时间）**无从判定**，任何"自动点火"都会变成猜。
    与其猜，不如显式声明"这一页只覆盖第一脉冲"，把后面的脉冲推迟到 `DEFERRED_START_S` ——
    这样质量模型仍然是**整枚弹**（燃料没烧就还在弹上），而动力只有第一段。
    """
    blocks = motor_blocks(missile, version)
    if len(blocks) < 2:
        return None
    from . import ignition as _ign

    return (0.0,) + (_ign.DEFERRED_START_S,) * (len(blocks) - 1)


def ignition_rules(missile: str, version: str | None = None) -> tuple:
    """这枚弹的条件点火规则（**缓存**）。空元组 ⇒ 不需要两遍法。

    只有 `guidance.propulsionAutopilot` 是**条件点火**（`startTimeMin` + 速度/接近率/命中时间）
    时才返回规则；冲压巡航（`cruiseVelocity` / `PidControllerCruise`）返回空元组 ——
    那是另一个模型，交给内核 `unsupported()` 用自己的原话拒绝，错误文案保持单一来源。

    ⚠ **为什么要缓存**：`run()` 现在是统一入口，每个格点都会问一次。实测一次
    `profile()` ≈ 3 ms，1032 个格点就是 3 s；而规则只取决于型号。
    """
    key = (str(missile), str(version or VERSION_28))
    hit = _IGNITION_RULES.get(key)
    if hit is not None:
        return hit
    from . import ignition as _ign

    rules: tuple = ()
    try:
        prof = profile(key[0], version)
        found, note = _ign.rules_of((prof.get("guidance") or {}).get("propulsionAutopilot"))
        rules = () if note else tuple(found)
    except Exception:                                           # noqa: BLE001
        rules = ()
    _IGNITION_RULES[key] = rules
    return rules


def _rows_for_ignition(shot) -> list:
    """把 `Shot.rows`（短名行）转成 ignition 要的形状。"""
    out = []
    for r in shot.rows or ():
        out.append({"t": r.get("t"), "v": r.get("v"), "range": r.get("range"),
                    "y": r.get("y")})
    return out


def plan_ignition(scene: Scene, *, missile: str, tier: str = "standard", enabled=True,
                  scaling: Scaling | None = None, version=None):
    """把 `Scene` 落成**真正要解算的那一个**（含双脉冲点火时刻）。

    返回 `(scene_to_run, plan, error)`：

    * 传统单脉冲 / 冲压巡航 / 用户已给定点火时刻 ⇒ `(原 scene, None | "given", None)`，
      **一次额外解算都没有**；
    * 双脉冲条件点火 ⇒ 先做一遍**推迟点火**的探测（`motor_start_times_s=(0, 600, …)`），
      按三道锁求出真实点火时刻，再返回带时刻的 scene 与 `plan`。

    ⚠ 第一遍为什么用「推迟到 600 s」而不是「把 propulsion1 从 profile 里摘掉」：
    摘块会让内核算出的**燃尽质量少一段**（PL-15 实测 153 kg vs 138 kg，差的正是第二脉冲
    那 15 kg 装药），于是第一遍的弹重、减速与 closing 全都偏了。推迟点火则**燃料照旧挂在弹上**，
    两遍的质量模型完全一致，而且不用猴补 `load_profile`，也就没有「补丁没卸干净」的窟窿。
    实测两条路给出的 PL-15 点火时刻**逐位相同**（31.9167 s）、2830 行解算行也逐位相同 ——
    但只有这条路在语义上是对的，摘块那条只是恰好数值相同。

    `version` 必须**跟着数据走**：点火规则与发动机块名都来自 blk，读错版本等于拿另一枚弹的
    点火时序去解这一枚（`ignition_rules()` 的缓存键本来就带版本，所以这里传下去就够了）。
    """
    from . import ignition as _ign

    if enabled is False:
        return scene, None, None
    if not ignition_rules(missile, version):
        return scene, None, None
    if scene.motor_start_times_s:
        return scene, {"status": "given",
                       "note": "场景已给定 motor_start_times_s，外壳不覆盖",
                       "start_times": [float(x) for x in scene.motor_start_times_s]}, None

    motors = motor_blocks(missile, version)
    if len(motors) < 2:
        return scene, None, None

    prof = profile(missile, version)
    first = (0.0,) + (_ign.DEFERRED_START_S,) * (len(motors) - 1)
    # `ignition=False`：探测这一遍**就是**第一遍，不能再让它自己去调度（自指）。
    # 只靠"scene 已带 motor_start_times_s"那句短路也能停，但那要靠读代码才发现。
    # `scaling` 必须一起传：β–γ 平面扫的是推力/阻力乘数，第一遍若用标称弹求点火时刻，
    # 得到的时刻落不到第二条弹道上（图上完全看不出来，只是每个格点都差一点）。
    probe = run(replace(scene, motor_start_times_s=first), missile=missile, scaling=scaling,
                tier=tier, want_rows=True, want_cpa=False, ignition=False, version=version)
    if not probe.ok or not probe.rows:
        return scene, None, ("点火调度：第一遍失败（%s）" % (probe.error or "无解算行"))

    plan = _ign.plan_two_pass(prof, lambda _p: _rows_for_ignition(probe))
    if plan.get("status") == "given":
        return scene, plan, None
    if plan.get("status") != "ok":
        # 三道锁全程没通过 ⇒ **不能**退回串行点火：那是另一套物理，而图上看不出区别
        return scene, plan, ("点火调度：%s（%s）"
                             % (plan.get("status"), plan.get("note", "")))
    return replace(scene, motor_start_times_s=tuple(plan["start_times"])), plan, None

def _raise_scene(scene: Scene) -> None:
    bad = scene.check()
    if bad:
        raise ValueError("场景不自洽：" + "；".join(bad))


# --------------------------------------------------------------------- 乘数施加


def _patch_profile(p, updates: dict):
    """按 key 名**就地**改写 profile（嵌套 dict / list 全走一遍）。

    求解器的 profile 是嵌套 dict，`force`/`CxK` 可能出现多次；这里命中所有同名标量叶，
    与求解器自己的解析顺序一致（只乘一次，不会累积 —— 因为每次 `load_profile` 都重新解析）。

    ⚠ **`walk()` 只能改"已经存在的键"**（它遍历的是 `node.items()`）。所以 blk 里根本没有的
    字段（`CxAoA` 就是：11 型一个都没有）必须走最后的"补缺"分支显式写进**顶层** ——
    否则注入是**静默 no-op**：不报错、不生效，结果看起来完全正常。
    这个坑曾经真的踩过（β–γ 扫描的 γ 轴在图上完全不动，逐位相同才发现）。
    """
    if not updates:
        return p

    def walk(node):
        if isinstance(node, dict):
            for k, v in node.items():
                if k in updates and not isinstance(v, dict):
                    node[k] = updates[k]
                else:
                    walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(p)
    for k, v in updates.items():                 # blk 缺失的键：补在顶层（内核就从顶层读）
        if k not in p:
            p[k] = v
    return p


def _apply(wt, orig, scaling: Scaling | None):
    """返回一个替代 `load_profile` 的闭包；乘数全为 1 时直接透传原函数。"""
    s, cx, aoa = ((1.0, 1.0, 1.0) if scaling is None
                  else (float(scaling.thrust_scale), float(scaling.cx_scale),
                        float(getattr(scaling, "cxaoa_scale", 1.0))))
    if abs(s - 1.0) < 1e-15 and abs(cx - 1.0) < 1e-15 and abs(aoa - 1.0) < 1e-15:
        return orig

    def complete(name, version=None):
        params, ident = orig(name, version or wt.VERSION)
        upd, direct = {}, {}
        if abs(s - 1.0) >= 1e-15:
            # 两种发动机写法都要乘：`force`/`force1`（mass→massEnd→massEnd1 那族）
            # 与 `propulsionN.impulseM.force`（2.6x 双脉冲那族）。
            # ⚠ 只乘前者的话，PL-15 这类弹的推力乘数是**静默 no-op**（实测 ΔV 1200 与 889
            # 给出逐位相同的 t_hit）—— 这正是"看起来一切正常"的那一类坑。
            for k in ("force", "force1"):
                v = params.get(k)
                if isinstance(v, (int, float)) and v > 0:
                    upd[k] = float(v) * s
            for name in params:
                if not str(name).startswith("propulsion"):
                    continue
                blk = params.get(name)
                if not isinstance(blk, dict):
                    continue
                segs = {}
                for key, seg in blk.items():
                    if (isinstance(seg, dict) and isinstance(seg.get("force"), (int, float))
                            and float(seg["force"]) > 0):
                        segs[key] = {**seg, "force": float(seg["force"]) * s}
                    else:
                        segs[key] = seg
                if segs != blk:
                    # ⚠ **不能**塞进 `upd` 让 `_patch_profile()` 去改：它的 `walk()` 遇到
                    # 字典值会**继续往下走**而不是替换（`if k in updates and not isinstance(v, dict)`），
                    # 于是"整块替换"会被静默跳过 —— 又是同一族的"看起来一切正常"。
                    direct[str(name)] = segs
        if abs(cx - 1.0) >= 1e-15:
            v = params.get("CxK")
            if isinstance(v, (int, float)) and v > 0:
                upd["CxK"] = float(v) * cx
        if abs(aoa - 1.0) >= 1e-15:
            # `CxAoA` 在 11 型 blk 里**都不存在**（内核兜底 9.0，见 docs/BETA-GAMMA.md §2.2），
            # 但 `_patch_profile` 是直接赋值 `node[k] = v`，能新增 blk 没有的键。
            # 写进去的是**有效值**，所以同时关掉 `applyWingAreaMultToCxAoA`（否则内核再乘一次
            # wingAreaMult²）。11 型实测该开关全是 False，这一步对它们是恒等的。
            upd["CxAoA"] = effective_cx_aoa(params) * aoa
            if params.get("applyWingAreaMultToCxAoA"):
                upd["applyWingAreaMultToCxAoA"] = False
        if upd:
            params = _patch_profile(params, upd)
        for key, block in direct.items():          # 整块替换：顶层直接赋值
            params[key] = block
        if not upd and not direct:
            return params, ident
        return params, ident

    return complete


# --------------------------------------------------------------------- 输出归一


def _f(x):
    """float 化；缺失/非有限 → None（**刻意不产出 nan** —— nan 会被读成"算出来是 nan"）。"""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def trajectory(rows) -> tuple:
    """求解器的逐采样行 → 精简轨迹（键名固定，供弹道类图与产物用）。

    ⚠ 坐标口径（画 3D/俯视图必须知道）：**水平面是 `(x, z)`**，对应内核的
    `missile_x_m` / `missile_z_m`（`heading 0 = +x`、`90 = +z`）；**`y` 是高度**
    （`missile_y_m`）。`t?` 前缀的是**目标**同一时刻的位置 —— 一个想定要同时画
    弹与目标两条航迹，所以两组都在这一份精简行里出，不再各算一遍（曾想让出图
    自己积分目标运动，那样画出来的轨迹和求解器真正拦的那条不是同一条）。
    """
    out = []
    for r in rows:
        out.append({
            "t": _f(r.get("time_s")), "x": _f(r.get("missile_x_m")),
            "y": _f(r.get("missile_y_m")), "z": _f(r.get("missile_z_m")),
            "v": _f(r.get("speed_m_s")),
            "mass": _f(r.get("mass_kg")), "thrust": _f(r.get("thrust_N")),
            "range": _f(r.get("range_m")),
            # 内核输出列（2026-10-02 扩列）：马赫数与两个攻角，外壳**不自己派生**。
            # 定义与判据见 docs/SOLVER-API.md §3.1 与 tests/test_solver_api.py 的"输出列契约"。
            "mach": _f(r.get("mach")), "aoa_deg": _f(r.get("aoa_deg")),
            "aoa_eff_deg": _f(r.get("aoa_eff_deg")),
            # 图3 沙盒（回放页）的读数：真空速 / 速度三分量 / 加速度三分量 / 三个过载 /
            # 已行驶距离 / 目标速度 —— **全部是内核输出列**（`_CF_COLUMNS`），外壳只搬运，
            # 不做二次加工（加速度的"速度方向投影"在数据层 `traj3d` 里做，口径见
            # `docs/SANDBOX.md` §9 与 `docs/SOLVER-API.md` §3.1）。
            "air_speed": _f(r.get("air_speed_m_s")),
            "vx": _f(r.get("missile_vx_m_s")), "vy": _f(r.get("missile_vy_m_s")),
            "vz": _f(r.get("missile_vz_m_s")),
            "ax": _f(r.get("accel_x_m_s2")), "ay": _f(r.get("accel_y_m_s2")),
            "az": _f(r.get("accel_z_m_s2")),
            "n_g": _f(r.get("trajectory_normal_g")), "sf_g": _f(r.get("specific_force_g")),
            "req_g": _f(r.get("requested_g")),
            "dist_flown": _f(r.get("distance_flown_m")),
            "tv_mag": _f(r.get("target_speed_m_s")),
            "tx": _f(r.get("target_x_m")), "ty": _f(r.get("target_y_m")),
            "tz": _f(r.get("target_z_m")),
        })
    return tuple(out)


def backend_of(summary: dict) -> str:
    """算术后端：`compiled-c` / `python-legacy`；标准档没有这个键。"""
    fm = (summary or {}).get("fastmode") or {}
    return str(fm.get("backend") or "") if fm.get("enabled") else ""


def fallback_of(summary: dict) -> str | None:
    fm = (summary or {}).get("fastmode") or {}
    return fm.get("compiled_fallback_reason") or fm.get("fallback_reason") or None


def _min_sep_of(summary: dict) -> float:
    """内核 `minimum_separation_until_event_m` → float（缺失/非数 ⇒ `nan`）。"""
    try:
        v = float((summary or {}).get("minimum_separation_until_event_m", math.nan))
    except (TypeError, ValueError):
        return math.nan
    return v if math.isfinite(v) else math.nan


def shot_from(scene: Scene, summary: dict, rows, *, tier: str = "standard",
              want_rows: bool = False, version=None) -> Shot:
    """求解器 `(summary, rows)` → `Shot`。**所有字段语义都在这里定型。**"""
    if not rows:
        return Shot(ok=False, error="求解器没有返回任何轨迹行")
    event = str(summary.get("terminal_event") or "")
    hit = event in HIT_EVENTS
    min_sep = _min_sep_of(summary)
    if hit and scene.hit_radius_m > 0.0 and math.isfinite(min_sep) \
            and min_sep > scene.hit_radius_m:
        hit = False                                   # 近炸半径外不算命中
    t_end = _f(summary.get("time_s")) or math.nan

    thrusts = [r.get("thrust_N") or 0.0 for r in rows]
    speeds = [float(r.get("speed_m_s") or 0.0) for r in rows]
    masses = [float(r.get("mass_kg") or 0.0) for r in rows]
    powered = [i for i, t in enumerate(thrusts) if t and t > 0.0]
    i_burn = powered[-1] if powered else 0

    # `cpa_m` 只在**引信可能提前触发**（命中 + 引信开着）时才未知；其余两种情形
    # 事件前最近距离就是真 CPA：未命中（飞完了）与"引信本来就关着"（没有提前触发）。
    # 命中且引信开着的那一支由 `run(want_cpa=True)` 复跑补上，见 `cpa_of()`。
    cpa = min_sep if (not hit or not scene.proximity_fuse) else math.nan
    fuse = _f(summary.get("fuse_radius_m"))           # 缺键 ⇒ None ⇒ nan（**不是 0**）

    backend = backend_of(summary) or ("python-standard" if tier == "standard" else "")
    # 这份结果**实际用的是哪一版数据**：跟着解算走，不再恒定 2.59.0.28（2026-12-04）。
    data_version = str(version or VERSION_28)
    return Shot(
        ok=True, event=event, hit=hit, t_end=t_end,
        t_hit=(t_end if hit else math.nan),
        min_separation_m=min_sep,
        cpa_m=cpa,
        fuse_radius_m=(math.nan if fuse is None else fuse),
        max_alt_m=max((_f(r.get("missile_y_m")) or 0.0) for r in rows),
        v_impact=_f(summary.get("final_speed_m_s")) or math.nan,
        dv_measured=speeds[i_burn] - speeds[0],
        t_burnout=(_f(rows[i_burn].get("time_s")) or math.nan),
        m_launch=masses[0], m_dry=min(masses),
        backend=backend,
        fallback_reason=fallback_of(summary),
        resource=f"wt-missile/{data_version}+{backend or 'unknown'}",
        data_version=data_version,
        rows=(trajectory(rows) if want_rows else ()),
    )


# --------------------------------------------------------------------- 运行


def _simulate(wt, scene: Scene, missile: str, scaling: Scaling | None, tier: str,
              version=None):
    """跑一次内核（含乘数补丁的装/卸）。异常由调用方接。"""
    raw = scenario_dict(scene, missile=missile, tier=tier, version=version)
    orig = wt.load_profile
    wt.load_profile = _apply(wt, orig, scaling)
    try:
        # `python_simulate` 是两档的统一入口：fastmode=False 直接走 scene_simulate，
        # fastmode=True 先试 compiled_simulate，缺编译器时自行回退并给出原因。
        _scenario, summary, rows = wt.python_simulate(raw)
    finally:
        wt.load_profile = orig
    return summary, rows


def cpa_of(scene: Scene, *, missile: str, scaling: Scaling | None = None,
           tier: str = "standard", wt=None, version=None) -> float:
    """**真最近接近距离**：把引信关掉（`proximity_fuse=False`，其余一字不改）复跑一次，
    取那一次的"事件前最近距离"。

    为什么必须复跑：命中时内核的 `minimum_separation_until_event_m` 是**引信半径**
    （引信一进半径就触发，后面不走了），量不出"打得多准"。关掉引信后没有提前触发，
    弹飞完全程，那次的最小距离才是几何上真正到过多近。

    **代价 = 一次额外解算**（与主解算同档同量级）。拿不到 ⇒ `nan`（**不是 0**）。
    未命中工况**不要**调它：`Shot.cpa_m` 已经等于 `min_separation_m` 了。

    ⚠ 传进来的 `scene` 必须是**已经定好点火时刻的那一个**（即 `plan_ignition()` 的返回值）。
    否则双脉冲弹会退回内核默认的串行点火，量出来的 CPA 与主结果**不是同一条弹道** ——
    而且两个数都"看起来正常"，谁也不会发现。`run()` 已经在内部这么做了。
    """
    quiet = scene if not scene.proximity_fuse else replace(scene, proximity_fuse=False)
    try:
        if wt is None:
            wt = load_solver()
        summary, _rows = _simulate(wt, quiet, missile, scaling, tier, version)
    except Exception:                                   # noqa: BLE001
        return math.nan                                 # 量 CPA 失败不该毁掉主结果
    return _min_sep_of(summary)


def run(scene: Scene, *, missile: str, scaling: Scaling | None = None,
        tier: str = "standard", want_rows: bool = False,
        want_cpa: bool = True, ignition: bool = True, version=None) -> Shot:
    """跑一次。**失败不抛异常**，返回 `Shot(ok=False, error=…)`，由调用方决定怎么处置。

    `scaling=None` ⇒ 标称（不施加任何乘数）。

    `want_cpa=True`（默认）⇒ **命中工况**额外跑一次关引信的虚警工况量真 CPA（见 `cpa_of`）；
    **未命中工况零成本**（`cpa_m` 直接等于 `min_separation_m`）。
    ⚠ 网格路径（`engine.Engine`）默认**关掉**它 —— 上千个格点翻倍不值，而且图上不用这个数；
    单工况（WebUI 单算、图3 的两遍法、逐型对比表）开着才有意义。

    `ignition=True`（默认）⇒ **统一入口**：这枚弹带条件点火（`propulsionAutopilot`）时，
    自动按游戏三道锁做两遍法；传统单脉冲弹`ignition_rules()` 返回空，**一次额外解算都不做**，
    行为与从前逐位相同。求出的调度记在 `Shot.ignition` 里（传统弹是 `None`）。
    三道锁全程没通过 ⇒ **返回失败**，不退回串行点火（那是另一套物理，而图上看不出区别）。

    `data_version` = **数据版本**（不是内核版本）：没传 ⇒ 内核自带那一版；登记过别的版本又没传
    ⇒ 告警一次（见 `resolve_version()`）；传了没登记过的版本 ⇒ 直接返回失败，**不回落旧数据**。
    """
    try:
        data_version = resolve_version(version)
        wt = load_solver()
    except SolverUnavailable as exc:
        return Shot(ok=False, error=str(exc), data_version=str(version or ""))
    _raise_scene(scene)
    target, plan, why = plan_ignition(scene, missile=missile, tier=tier,
                                      enabled=ignition, scaling=scaling,
                                      version=data_version)
    if why:
        return Shot(ok=False, error=why, data_version=data_version)
    try:
        summary, rows = _simulate(wt, target, missile, scaling, tier, data_version)
    except Exception as exc:                                    # noqa: BLE001
        return Shot(ok=False, error=f"{type(exc).__name__}: {exc}",
                    data_version=data_version)
    # `shot_from` 收的是**原始** scene（含其中的几何与引信口径）；点火时刻不影响它的任何字段。
    shot = shot_from(scene, summary, rows, tier=tier, want_rows=want_rows,
                     version=data_version)
    shot.ignition = plan
    if want_cpa and shot.ok and shot.hit and scene.proximity_fuse:
        # 复跑量 CPA 时**必须带上点火时刻**（传 `target` 而不是 `scene`），否则两条弹道不同源。
        shot.cpa_m = cpa_of(target, missile=missile, scaling=scaling, tier=tier, wt=wt,
                            version=data_version)
    return shot
