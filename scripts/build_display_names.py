# -*- coding: utf-8 -*-
"""生成 `configs/weapon_display_names.json`：内核预设名 → **游戏自己的显示名**。

用户 2026-12-04 口径：「命名按上游来」。上游指的是游戏本体，也就是 Datamine 的
`lang.vromfs.bin_u/lang/units_weaponry.csv`（第一列是内部 id，第二列是英文显示名）。

为什么不运行时读：

1. **可复现**：站点/产物必须能用仓库里的字节重建。CSV 是游戏数据（权利归 Gaijin），
   不能进仓库；而**型号名本身不是参数** —— 它是「这东西叫什么」，与 blk 里的质量推力是两回事，
   写一份 JSON 进仓库既满足「按上游来」，也不分发任何游戏数据字节。
2. **不依赖本机**：CI 与分发包里都没有 `E:/WT`（改成正斜杠，免得触发转义告警）。

来源优先级（从严到宽）：

1. `lang/units_weaponry.csv` 的英文列（去掉 `air-to-air missiles` 这类复数后缀）；
2. 没有语言条目时退回 `results/weapon_name_map.json`（名录人工核对过的名字）；
3. 再没有 ⇒ **不写进 JSON**（页面回落 `native`，并在判据里逐个列出，不静默编造）。

用法：
  PYTHONUTF8=1 python scripts/build_display_names.py [--lang <csv>] [--out <json>]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

OUT = ROOT / "configs" / "weapon_display_names.json"
NAME_MAP = ROOT / "results" / "weapon_name_map.json"


def _lang_path(explicit: str | None = None) -> Path | None:
    """语言表的位置。显式给了就用；否则按常见布局找，找不到返回 None。"""
    import os
    cands = []
    if explicit:
        cands.append(Path(explicit))
    env = os.environ.get("MSIM_DATAMINE_LANG")
    if env:
        cands.append(Path(env))
    for base in (Path(r"E:\WT\War-Thunder-Datamine"),
                 Path(r"E:\WT\War-Thunder-Datamine-2.61"),
                 Path(r"E:\导弹包线图\vendor\wt-missile")):
        cands.append(base / "lang.vromfs.bin_u" / "lang" / "units_weaponry.csv")
    for c in cands:
        if c.is_file():
            return c
    return None


#: 游戏名里的复数后缀：`Python 4 air-to-air missiles` → `Python 4`。
#: 只去这一族后缀，别的字**一个都不动**（AMRAAM / Sidewinder 是名字的一部分）。
_SUFFIXES = (r"\s+air-to-air\s+missiles?$", r"\s+missiles?$")


def clean_name(raw: str) -> str:
    """把语言表那条英文名洗成适合写在图上的短名。"""
    out = str(raw).replace("\u200b", "").replace("\xa0", " ")
    for pat in _SUFFIXES:
        out = re.sub(pat, "", out, flags=re.I)
    return " ".join(out.split()).strip()


def read_lang(path: Path) -> dict:
    """`id;"name";…` ⇒ {id: 英文名}。**两种 key 都收**（这是个真踩过的坑）。

    语言表里同一枚弹通常有两条：`cn_pl15`（表头/挂载名）与 `weapons/cn_pl15`（飞行器挂载条目），
    而且**只有后者带正经名字**。第一版把 `weapons/` 开头的整行跳过，结果 109 条只认到 93 条、
    连 `br_maa_1` / `su_r_3s` 这些常见弹都没有名字 —— 页面回落成 `native`，看起来像「上游没名字」。
    ⇒ 现在两种都收，`build()` 里两种都查。
    """
    out = {}
    with path.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            parts = line.rstrip("\n").split(";")
            if len(parts) < 2:
                continue
            key = parts[0].strip().strip('"')
            name = parts[1].strip().strip('"')
            if not key or not name:
                continue
            if name.startswith("weapons/") or name.startswith("units/"):
                # 值本身是路径 ⇒ 这是「这是谁的挂载」而不是名字，跳过。
                continue
            bare = key[len("weapons/"):] if key.startswith("weapons/") else key
            cleaned = clean_name(name)
            # 裸 key 优先（它就是这枚弹自己的条目）；两种写法都留着，谁先谁算。
            if bare and bare == key:
                out[key] = cleaned
            else:
                out.setdefault(key, cleaned)
    return out


#: 孪生后缀：`cn_pl15_default` 与 `cn_pl15` 是同一枚弹的两个 preset，名字也一样。
_TWIN_SUFFIX = "_default"


def build(lang_path: Path | None = None) -> tuple:
    """返回 `(names, report)`。`names` 是 {native: display}，只含**查得到**的。"""
    from missile_sim import solver

    natives = list(solver.preset_names())
    lang = read_lang(lang_path) if lang_path else {}
    fallback = {}
    if NAME_MAP.is_file():
        raw = json.loads(NAME_MAP.read_text(encoding="utf-8"))
        for key, val in (raw.get("matched") or {}).items():
            native = str(val.get("native") or "")
            if native and key:
                fallback.setdefault(native, clean_name(key))

    names, from_lang, from_map, missing = {}, [], [], []
    for native in natives:
        hit = lang.get(native) or lang.get("weapons/" + native)
        # 孪生条目（`*_default`）自己没名字 ⇒ 借本体那一枚的。
        if not hit and native.endswith(_TWIN_SUFFIX):
            body = native[: -len(_TWIN_SUFFIX)]
            hit = lang.get(body) or lang.get("weapons/" + body)
        if hit:
            names[native] = hit
            from_lang.append(native)
            continue
        hit = fallback.get(native)
        if hit:
            names[native] = hit
            from_map.append(native)
            continue
        missing.append(native)
    report = {"total": len(natives), "from_lang": from_lang, "from_name_map": from_map,
              "missing": missing, "lang_file": str(lang_path) if lang_path else None}
    return names, report


def write(path: Path | None = None, lang_path: Path | None = None) -> Path:
    target = Path(path) if path is not None else OUT
    names, report = build(lang_path if lang_path is not None else _lang_path())
    payload = {
        "_readme": [
            "内核预设名 → 游戏自己的显示名（用户 2026-12-04：「命名按上游来」）。",
            "来源：Datamine 的 lang/units_weaponry.csv 英文列；查不到时退回 results/weapon_name_map.json。",
            "这里只有名字，**没有任何物理参数**；参数一律由内核 blk 现算。",
            "重新生成：python scripts/build_display_names.py",
        ],
        "schema": 1,
        "count": len(names),
        "missing": list(report["missing"]),
        "names": dict(sorted(names.items())),
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return target


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="生成 configs/weapon_display_names.json（型号显示名）")
    ap.add_argument("--lang", default=None, help="units_weaponry.csv 路径（缺省自动找）")
    ap.add_argument("--out", default=None, help=f"输出（缺省 {OUT}）")
    args = ap.parse_args(argv)
    path = write(Path(args.out) if args.out else None, Path(args.lang) if args.lang else None)
    data = json.loads(path.read_text(encoding="utf-8"))
    print(f"写出 {path}：{data['count']} 条显示名，缺 {len(data['missing'])} 条")
    if data["missing"]:
        print("  缺名（页面回落 native）：" + "、".join(data["missing"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
