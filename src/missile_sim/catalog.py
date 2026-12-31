# -*- coding: utf-8 -*-
"""全弹池目录：把内核认得的**全部**预设算成三张图要用的坐标（ΔV / β / γ / ginv）。

**为什么有这个东西**（用户 2026-10-04 口径）：三张图要能按"用户自选弹池"**实时**自适应，
就要求弹的坐标在**页面本地**可得。于是把全表在构建期算好、打成 `results/missile_catalog.json`
随包（也随静态站）发布 —— 静态站只发**派生数值**，**不发** Gaijin 的 blk 文件；
这份判定的两条阻塞见 `docs/STATIC-LAYER-REALTIME.md` §1。

**单一出处（第一原则）**：本模块**不写任何物理公式** ——
ΔV/BC 走 `mapping.blk_metrics()`，β/γ 走 `bg.point_of()`，预设名单走 `solver.preset_names()`，
参考工况走 `bg.reference()`。它只负责**枚举 / 折叠 / 打包 / 自校验**。

**命名与折叠规则**（写死，避免 UI 抖动）：

* `key` 是**内部标识**：11 弹沿用 `pool.POOL` 的短名，其余 `key = native`（图/表/判据都按它对齐，**永不改**）；
* `label` 是**给读者看的型号名**，来源是 `configs/weapon_display_names.json` ——
  那份表由 `scripts/build_display_names.py` 从游戏的语言表（`lang/units_weaponry.csv`）洗出来，
  用户 2026-12-04 口径「命名按上游来」；查不到的条目 `label = key`，并在 JSON 的 `missing` 里逐个列出。
  ⚠ **`label` 不参与任何计算与对齐**（现在只是显示名）；这一点保证「换名字」不会动到数值与判据。
* `*_default` 是同一型号的孪生条目 ⇒ 标 `duplicate_of = 去掉后缀的名字`、`default_hidden = True`，
  **保留在表里但默认不显示**（不删，删了总数就对不上内核预设表了）；
* 不可算的型号（当前是 `cn_pl15*` 与 `us_aim_54a/b/c/c_plus*`，`propulsion*` 多发动机族）
  进 `unsupported`，**带内核给出的原话原因**，不猜、不近似。
"""

from __future__ import annotations

import json
from collections import namedtuple
from datetime import datetime, timezone
from pathlib import Path

from . import bg, mapping, pool, solver
from .spec import RESULT_DIR, VERSION_28

#: 目录 schema：**加字段就 +1**（消费者据此判断能否直接吃）。
#: 2 = `label` 改成**游戏自己的显示名**（用户 2026-12-04「命名按上游来」）；`key` 不变，数值不变。
#: 3 = `solver` 块多一个 `data_version`（这份目录用的是哪一版数据）+ 上游版本时行里多一个
#:     `metadata_version`（seeker/resource 这类元信息仍取自内核那一版）。数值一个都没动。
#: 4 = cn_pl15 行多一个可选 `stage1`（「只烧第一脉冲」独立对照点，2026-12-31 用户紧急加更）；
#:     其余行与既有主字段不变。旧消费者/旧归档没有这个字段照常工作。
SCHEMA = 4

#: 产物名（`results/` 下）。
NAME = "missile_catalog.json"

#: 参考工况字段的顺序（与 `bg.reference()` 一一对应）。
_REF_FIELDS = ("alt_m", "speed_ms", "mach", "q_pa", "f_mach", "cap_f")

#: `bg.point_of()` 只要求对象有 `.key` / `.native`（见其 docstring）——
#: 全表枚举时不值得为每个预设构造 `pool.PoolEntry`，用一个轻量替身即可。
_Entry = namedtuple("_Entry", "key native")


class CatalogError(RuntimeError):
    """目录自校验失败（数值对不上、条目缺失、折叠规则坏了）。"""


def default_path() -> Path:
    return Path(RESULT_DIR) / NAME


#: 显示名表（`configs/weapon_display_names.json`，由 scripts/build_display_names.py 从语言表生成）。
#: ⚠ 这份表**只影响显示**：`key` 与全部数值都不看它（判据 `test_display_names_come_from_upstream` 钉着）。
DISPLAY_NAMES = "weapon_display_names.json"

_DISPLAY_CACHE = None


def display_names_path() -> Path:
    from .spec import ROOT
    return Path(ROOT) / "configs" / DISPLAY_NAMES


def display_names() -> dict:
    """{native: 显示名}。表不在 ⇒ 空 dict（目录仍可用，`label` 回落 `key`）。"""
    global _DISPLAY_CACHE
    if _DISPLAY_CACHE is not None:
        return _DISPLAY_CACHE
    path = display_names_path()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        names = raw.get("names") or {}
    except (OSError, ValueError):
        names = {}
    _DISPLAY_CACHE = {str(k): str(v) for k, v in names.items() if v}
    return _DISPLAY_CACHE


def display_name(native: str, fallback: str | None = None) -> str:
    """一个 native 的显示名。查不到就用 `fallback`（通常是 key），**绝不编造**。"""
    return display_names().get(str(native)) or str(fallback if fallback is not None else native)


def _pool_by_native() -> dict:
    return {e.native: e for e in pool.POOL}


def base_of(native: str) -> str:
    """`x_default` → `x`；其余原样。"""
    s = str(native)
    return s[: -len("_default")] if s.endswith("_default") else s


def key_of(native: str) -> str:
    """短名：11 弹池用池里的短名，其余用预设名本身。"""
    e = _pool_by_native().get(str(native))
    return e.key if e else str(native)


def stage1_point_of(native: str, version: str | None = None) -> dict | None:
    """PL-15 的「只烧第一级」对照坐标（独立点；2026-12-31 用户口径）。

    仅 cn_pl15：只燃第一段推进 ⇒ ΔV 用第一阶段的齐奥尔科夫斯基增量（mapping.vacuum_dv(第一段)），
    第一段烧完后第二段装药还在弹上 ⇒ 末质量取 stages[0][1]，β/γ 走 bg.point_of_mass()
    （分母照旧由内核 blk 的 SD/SL/CxK/CxAoA/CyK 决定）。非双脉冲/其它弹返回 None。
    """
    if str(native) != "cn_pl15":
        return None
    params = solver.profile(native, version)
    stages = mapping.stages_of(params)
    if len(stages) < 2:
        return None
    m1 = float(stages[0][1])
    point = bg.point_of_mass(_Entry(key=key_of(native), native=str(native)), m1, version)
    return {"dv": float(mapping.vacuum_dv(stages[:1])),
            "bc": float(point.beta), "gamma": float(point.gamma),
            "ginv": float(bg.ginv_of(point.gamma)), "dry_kg": m1}


def build(version: str | None = None) -> dict:
    """算全表并返回目录记录（不落盘）。实测 2.59.0.28：168 条里 159 可算，约 2~8 s。

    `version` = **数据版本**（上游登记的 2.61.0.64 之类）。不给就是内核自带那一版。
    ⚠ 给了它，`solver` 块里的 `data_version` 才是那份数值的来路；`version`（内核自报）
    永远只说物理常量/步长从哪来 —— 这两件事**必须分开**，否则用 2.61 建的目录会自称 2.59。
    """
    data_version = solver.resolve_version(version)
    # 名单跟着**这一版登记过什么**走（默认放行 AAM + 黑名单之后，登记集就是允许集）；
    # 不给 version 时仍是内核自带那张表（168 条）。
    names = list(solver.preset_names(data_version))
    if not names:
        raise CatalogError("内核没给出预设名单（solver.preset_names() 为空）—— 版本变了？")
    known = set(names)
    by_native = _pool_by_native()
    missiles, unsupported = [], []
    for native in names:
        info = solver.preset_info(native, data_version)
        key = key_of(native)
        entry = by_native.get(native)
        row = {
            "native": native,
            "key": key,
            "label": display_name(native, key),
            "full_name": (entry.full_name if entry else
                          (str(info.get("bullet_name") or "") or native)),
            "seeker": info.get("seeker"),
            "resource": str(info.get("resource") or ""),
            "resource_sha256": info.get("resource_sha256"),
            "in_pool11": bool(entry),
            "duplicate_of": (base_of(native)
                             if base_of(native) != native and base_of(native) in known else None),
        }
        row["default_hidden"] = row["duplicate_of"] is not None
        if str(data_version) != VERSION_28:
            # 元信息（seeker / bullet_name）来自内核那一版的 PRESETS 表；数值来自 data_version。
            # 写出来，读者才知道"名字是 2.59 的表、数是 2.61 的 blk"这件事。
            row["metadata_version"] = VERSION_28
        try:
            metrics = mapping.blk_metrics(solver.profile(native, version))
            point = bg.point_of(_Entry(key=key, native=native), version)
        except Exception as exc:                                # noqa: BLE001
            # 用户 2026-10-04 口径：**置灰原因就写「需要动态解算」**（面用户的话），
            # 内核/公式给的原话另存 `kernel_reason`（诊断与判据要用，别丢出处）。
            unsupported.append({**row, "reason": "需要动态解算",
                                "kernel_reason": f"{type(exc).__name__}: {exc}"})
            continue
        out_row = {**row, "dv": metrics.dv, "bc": metrics.bc,
                   "gamma": point.gamma, "ginv": bg.ginv_of(point.gamma)}
        extra = stage1_point_of(native, version)
        if extra is not None:
            out_row["stage1"] = extra
        missiles.append(out_row)
    ident = solver.identity(data_version)
    return {
        "schema": SCHEMA,
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "solver": {k: ident.get(k) for k in
                   ("solver", "model", "version", "timing_basis", "data_version",
                    "sha256", "archive_sha256", "n_profiles")},
        "archive_sha256": ident.get("archive_sha256"),
        "reference": dict(zip(_REF_FIELDS, (float(x) for x in bg.reference()))),
        "count": len(names),
        "computable": len(missiles),
        "unsupported": unsupported,
        "missiles": missiles,
    }


def write_json(path=None, version: str | None = None) -> Path:
    """算全表并落盘；返回写出的路径。行尾与其它 `results/*.json` 一致（Windows 上 CRLF）。"""
    rec = build(version)
    path = Path(path) if path is not None else default_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return path


def load(path=None) -> dict:
    path = Path(path) if path is not None else default_path()
    return json.loads(path.read_text(encoding="utf-8"))


def verify(rec: dict, *, version: str | None = None, full: bool = True) -> None:
    """自校验：形状 + **逐值重算**（默认全表；`full=False` 只核 11 弹池，快）。

    有齿的地方：**改了记录里的任何一个坐标值都会在这里炸**（反证用例就是靠这个）。
    没装游戏数据/内核不可用的机器上，本函数会抛出 `SolverUnavailable`（上层按需跳过）。
    """
    if int(rec.get("schema") or 0) != SCHEMA:
        raise CatalogError(f"schema 不是 {SCHEMA}：{rec.get('schema')!r}")
    # 数据版本必须与记录一致：用 2.61 的 blk 建的目录**不许自称** 2.59（反过来同理）。
    want_version = solver.resolve_version(version)
    got_version = str((rec.get("solver") or {}).get("data_version") or "")
    if got_version != want_version:
        raise CatalogError(
            f"目录的 data_version={got_version!r} 与校验用的 {want_version!r} 不一致")
    # 名单仍取**内核预设表**（168 条，那是 key/label 的命名宇宙）；data_version 只说数值来自哪版 blk。
    # 给了 version 时名单不跟着缩 —— 否则"只登记了 11 枚"会让目录条目数悄悄变成 11。
    names = list(solver.preset_names(want_version))
    if int(rec.get("count") or 0) != len(names):
        raise CatalogError(f"count={rec.get('count')} 与内核预设数 {len(names)} 不一致")
    rows = {str(m.get("native")): m for m in (rec.get("missiles") or [])}
    bad = {str(u.get("native")) for u in (rec.get("unsupported") or [])}
    if set(rows) | bad != set(names):
        miss = sorted(set(names) - set(rows) - bad)[:5]
        raise CatalogError(f"目录没有覆盖内核预设表；缺 {miss} 等")
    if sum(1 for m in rows.values() if m.get("in_pool11")) != len(pool.POOL):
        raise CatalogError("`in_pool11` 的条目数与我们 11 弹池不一致")
    for native in (list(rows) if full else [e.native for e in pool.POOL]):
        metrics = mapping.blk_metrics(solver.profile(native, version))
        want = bg.point_of(_Entry(key=key_of(native), native=native), version)
        got = rows[native]
        for field, expect in (("dv", metrics.dv), ("bc", metrics.bc),
                              ("gamma", want.gamma), ("ginv", bg.ginv_of(want.gamma))):
            if float(got.get(field, float("nan"))) != float(expect):
                raise CatalogError(
                    f"{native} 的 {field} 对不上：目录 {got.get(field)!r} vs 现算 {expect!r}")


def describe(rec: dict) -> str:
    """一行摘要（CLI 打印用）。"""
    return (f"全弹池目录：{rec.get('computable')}/{rec.get('count')} 可算，"
            f"不可算 {len(rec.get('unsupported') or [])} 条"
            f"（{', '.join(sorted({str(u.get('key')) for u in (rec.get('unsupported') or [])}))}）")


# --------------------------------------------------------------------- 轴 oracle
#
# **为什么有这一段**（Lead 派单 2026-10-04，用户口径"三张图按自选弹池实时自适应"）：
# 静态层（`webui_static/figs2d.js`）要在**浏览器里**算同一根轴，就得有一个**可核对的基准**。
# oracle 把"给定弹子集 → 坐标轴"这件事在 Python 侧算一遍并打印成一行 JSON，
# 静态层拿它对拍。**轴算法一个字都不在这里** —— 范围完全由现成的
# `figures.adaptive_axis()` / `figures.bg_axis()` 算出来（第一原则：单一出处）。

#: `--axes` 支持的三张图。`plane` = 图1（ΔV–BC），`bg` = 图2（β–ginv），
#: `fig3` = 图3（**三根轴**：ΔV–β–ginv，静态化那一块要用）。
AXIS_KINDS = ("plane", "bg", "fig3")

#: 轴函数的**输入替身**：只带轴真正读的那几列。
#: ⚠ 这不是"另写一套轴算法"：图1 的 `figures.adaptive_axis()` 只读 `.dv`/`.bc`，
#: 图2 的 `figures.bg_axis()` 只读 `.beta`/`.ginv`，图3 的 `figures.fig3_axes()` 三列全读
#: （见三者的源码），这里只负责把目录里的列喂进去 —— 边界值仍然是那些函数算的、
#: 按它们各自的规则四舍五入。
_AxisPoint = namedtuple("_AxisPoint", "dv bc")
_AxisRow = namedtuple("_AxisRow", "beta ginv")
_Fig3Row = namedtuple("_Fig3Row", "dv beta ginv")


def _index_of(rec: dict) -> dict:
    """{别名（小写）: (规范短名, 行)} —— `key`（短名）与 `native`（内核预设名）都能查到。"""
    idx = {}
    for m in rec.get("missiles") or []:
        for alias in (m.get("key"), m.get("native")):
            if alias:
                idx.setdefault(str(alias).strip().lower(), (str(m["key"]), m))
    return idx


def _unsupported_index(rec: dict) -> dict:
    """{别名（小写）: 不可算条目} —— "内核认得但算不了"要与"查无此名"分开报。"""
    out = {}
    for u in rec.get("unsupported") or []:
        for alias in (u.get("key"), u.get("native")):
            if alias:
                out.setdefault(str(alias).strip().lower(), u)
    return out


def resolve_keys(keys, *, rec: dict | None = None) -> list:
    """把「短名 / 内核预设名」折成**规范短名**：去重、保用户给的顺序。

    `keys=None` ⇒ **11 弹池**（与 `--missiles` 的默认一致，图1/图2 的常规形态）。
    **空字符串或空序列当场报错** —— 空集合画不出轴，静默给一根空轴只会让页面画一张空图。
    查无此名、以及内核认得但算不了的型号，都给可读错误（前者列出可用名）。
    """
    r = load() if rec is None else rec
    if keys is None:
        return [str(m["key"]) for m in (r.get("missiles") or []) if m.get("in_pool11")]
    raw = ([s for s in str(keys).replace(",", " ").split() if s]
           if isinstance(keys, str)
           else [str(s).strip() for s in keys if str(s).strip()])
    if not raw:
        raise CatalogError("一个弹都没选：`--axes` 至少要给一个短名或内核预设名（逗号分隔）")
    idx, bad = _index_of(r), _unsupported_index(r)
    out, seen = [], set()
    for item in raw:
        low = str(item).strip().lower()
        hit = idx.get(low)
        if hit is None:
            if low in bad:
                u = bad[low]
                raise CatalogError(
                    f"{item!r} 算不了 —— 面用户的原因「{u.get('reason')}」；"
                    f"内核原话：{u.get('kernel_reason')}")
            raise CatalogError(_unknown_message(str(item), r, idx))
        key = hit[0]
        if key not in seen:
            seen.add(key)
            out.append(key)
    return out


def _unknown_message(name: str, rec: dict, idx: dict) -> str:
    """查无此名时的可读错误：**列出可用名**（11 弹池全列 + 近似建议 + 全表出处）。"""
    pool_keys = [str(m["key"]) for m in (rec.get("missiles") or []) if m.get("in_pool11")]
    low = name.strip().lower()
    near = sorted({k for alias, (k, _row) in idx.items()
                   if low and (low in alias or alias in low)})[:5]
    n_known = len(rec.get("missiles") or [])
    return (f"目录里没有 {name!r}。11 弹池短名：{' / '.join(pool_keys)}；"
            f"另有 {n_known} 个可算预设（短名或内核名都收，如 `uk_redtop`）"
            + (f"；是否想写 {' / '.join(near)}？" if near else "")
            + "。全部可用名见 results/missile_catalog.json 的 missiles[].key")


def _rows_for(keys, *, rec: dict | None = None) -> list:
    r = load() if rec is None else rec
    idx = _index_of(r)
    return [idx[k.lower()][1] for k in resolve_keys(keys, rec=r)]


def _kind_of(kind) -> str:
    """归一 + 校验 kind（三处调用点共用一处口径，错误信息只写一遍）。"""
    k = str(kind or "").strip().lower()
    if k not in AXIS_KINDS:
        raise CatalogError(f"kind 只能是 {' / '.join(AXIS_KINDS)}，收到 {kind!r}")
    return k


def axis_for(kind: str, keys=None, *, rec: dict | None = None):
    """**轴 oracle**：一个弹子集在图1/图2/图3 上的轴域。

    数值**直接来自** `figures.adaptive_axis()`（`kind="plane"`，图1）、
    `figures.bg_axis()`（`kind="bg"`，图2）、`figures.fig3_axes()`（`kind="fig3"`，图3）
    —— 本模块不含任何轴算法，只负责"选行 → 喂进去"。
    默认从**落盘的目录**（`results/missile_catalog.json`）取数，所以静态层能在没有内核数据的
    机器上复现同一根轴。

    返回**就是那些轴函数的返回值**：`plane`/`bg` 是 `spec.AxisSpec`，
    `fig3` 是 `{"dv": (lo, hi), "beta": (lo, hi), "ginv": (lo, hi)}` 的 dict
    （图3 三根轴不同名，硬包成 `AxisSpec` 反而丢信息、还得发明一套命名）。

    ⚠ 图2/图3 的 β 取目录里的 `bc` 列：两者是**同一个数**（`m_dry/(SD·CxK)` 的两种写法，
    实测逐型 |Δ| ≤ 1e-12、相对 ≤ 3e-16 的浮点路径差），而 `bg_axis()` 的边界按 **6 位小数**
    落定 ⇒ 与现算 β 得到的轴**逐值相同**。目录 schema 里没有单独的 `beta` 列
    （要不要补一列由 Lead 定，见回报）；补上之后这里改指向它即可。
    """
    from . import figures                              # 惰性：本模块默认不拖 matplotlib

    k = _kind_of(kind)
    rows = _rows_for(keys, rec=rec)
    if k == "plane":
        return figures.adaptive_axis([_AxisPoint(dv=float(r["dv"]), bc=float(r["bc"]))
                                      for r in rows])
    if k == "bg":
        return figures.bg_axis([_AxisRow(beta=float(r["bc"]), ginv=float(r["ginv"]))
                                for r in rows])
    return figures.fig3_axes([_Fig3Row(dv=float(r["dv"]), beta=float(r["bc"]),
                                       ginv=float(r["ginv"])) for r in rows])


def axis_payload(kind: str, keys=None, *, rec: dict | None = None) -> dict:
    """`--axes` 打印的那**一行 JSON**（消费者照这个契约吃，别加别减）：

    * `plane`：`{"kind","keys","n","xlim","ylim"}`（固定 5 个字段）
    * `bg`   ：同上（`xlim` 是 β、`ylim` 是 ginv）
    * `fig3` ：`{"kind","keys","n","dv","beta","ginv"}`（三根轴各自一个名字，顺序同上）
    """
    r = load() if rec is None else rec
    ks = resolve_keys(keys, rec=r)
    k = _kind_of(kind)
    ax = axis_for(k, ks, rec=r)
    out = {"kind": k, "keys": ks, "n": len(ks)}
    if k == "fig3":
        for name in ("dv", "beta", "ginv"):            # 顺序与 `figures.fig3_axes()` 同源
            lo, hi = ax[name]
            out[name] = [float(lo), float(hi)]
        return out
    out["xlim"] = [float(ax.xlim[0]), float(ax.xlim[1])]
    out["ylim"] = [float(ax.ylim[0]), float(ax.ylim[1])]
    return out
