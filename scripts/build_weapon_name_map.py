# -*- coding: utf-8 -*-
"""把权威名录（docs/GUIDED-WEAPONRY-INDEX.json）的型号名映射到 Datamine 的 .blkx 文件。

⚠ 名录**只是型号索引**：真正的物理参数一律从 Datamine 的 .blkx 读，
   这里只借名录的 (mass, calibre, length) 当**匹配指纹**。

匹配口径（从严到宽，给 confidence）：
  exact  = mass + calibre + length 三项都在容差内
  likely = mass + calibre
  guess  = 只有 mass（⚠ 必须人工复核：同 mass 的不同弹真实存在，如 AIM-120A 与瑞典 RB99）

用法：
  PYTHONUTF8=1 python scripts/build_weapon_name_map.py [--datamine <dir>]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
#: 名录在**主仓**（worktree 里没有）。这里给一条回退链，
#: 顺序：本仓 docs → 主仓 docs → 环境变量 MSIM_WEAPON_INDEX。
def _index_path() -> Path:
    import os
    env = os.environ.get("MSIM_WEAPON_INDEX")
    for cand in ([Path(env)] if env else []) + [
            ROOT / "docs" / "GUIDED-WEAPONRY-INDEX.json",
            Path(r"E:\导弹包线图") / "docs" / "GUIDED-WEAPONRY-INDEX.json",
    ]:
        if cand.is_file():
            return cand
    return ROOT / "docs" / "GUIDED-WEAPONRY-INDEX.json"


INDEX = _index_path()
OUT = ROOT / "results" / "weapon_name_map.json"

#: 扫描的两个目录（相对 Datamine 的 aces.vromfs.bin_u/gamedata/weapons/）
SUBDIRS = ("rocketguns", "groundmodels_weapons")

#: 容差。calibre 名录给 mm，Datamine 给 m，单位要统一。
TOL_MASS_REL = 0.005        # ±0.5%
TOL_CAL_MM = 0.5            # ±0.5 mm
TOL_LEN_M = 0.003           # ±3 mm（名录与 blk 都是 3 位小数；放到 15mm 会把 PL-12/PL-15/SD-10A 混成一堆）


def num(x):
    """把 "1,234" / "1.234" 这类文本转 float（名录是逗号小数点的德语格式混英文）。"""
    if x is None:
        return None
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x).strip().replace(",", ".")
    m = re.match(r"[-+]?\d*\.?\d+", s)
    return float(m.group(0)) if m else None


def blk_profile(path: Path) -> dict | None:
    """读一个 .blkx，返回参数块（rocketguns 看 rocket，groundmodels 看 bullet.rocket）。"""
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    r = d.get("rocket")
    if not isinstance(r, dict):
        b = d.get("bullet")
        r = b.get("rocket") if isinstance(b, dict) else None
    return r if isinstance(r, dict) else None


#: 双脉冲引擎的推力块名（游戏 2.6x 新加）。
#: 它们用 impulse0{time,force,massLost} 而**不是** force/timeFire/massEnd，
#: 所以“没有 massEnd”**不等于没有动力”。实测 PL-15：两段叠加算出 1306.4 m/s，
#: 名录给的是 1306.36 m/s（差 0.04，纯舍入）。
_PROPULSION_BLOCKS = ("propulsion0", "propulsion1", "propulsion2", "propulsion3")


def dv_from_propulsion(rocket: dict) -> tuple(float, float) | None:
    """从 propulsionN 块算（总 ΔV, 燃尽质量）。没有这种块就返回 None。"""
    m0 = num(rocket.get("mass"))
    if not m0:
        return None
    segs = []
    for blk in _PROPULSION_BLOCKS:
        b = rocket.get(blk)
        if not isinstance(b, dict):
            continue
        for seg in b.values():
            if not isinstance(seg, dict):
                continue
            t, F, ml = num(seg.get("time")), num(seg.get("force")), num(seg.get("massLost"))
            if t and F and ml and ml > 0:
                segs.append((t, F, ml))
    if not segs:
        return None
    import math as _math
    m, dv = m0, 0.0
    for t, F, ml in segs:
        if m - ml <= 0:
            return None
        isp = F * t / (9.81 * ml)
        # 合理性链：固体火箭 Isp 实测 200~260 s。超出就不是固体火箭
        # （实测 is_delilah：time=1300s 写成了巡航时间，算出 7037 m/s 的废话）。
        if not (80.0 <= isp <= 400.0):
            return None
        dv += isp * 9.81 * _math.log(m / (m - ml))
        m -= ml
    return dv, m


def scan(datamine: Path) -> list[dict]:
    """扫两个目录，收集每份文件的物理指纹。"""
    rows = []
    for sub in SUBDIRS:
        d = datamine / "aces.vromfs.bin_u" / "gamedata" / "weapons" / sub
        if not d.is_dir():
            print(f"  ⚠ 目录不存在：{d}")
            continue
        for f in sorted(d.glob("*.blkx")):
            r = blk_profile(f)
            if not r:
                continue
            rows.append({
                "path": str(f.relative_to(datamine)).replace("\\", "/"),
                "sub": sub,
                "stem": f.stem,
                "bullet_name": r.get("bulletName"),
                "mass": num(r.get("mass")),
                "caliber_m": num(r.get("caliber")),
                "length_m": num(r.get("length")),
            })
            row = rows[-1]
            prop = dv_from_propulsion(r)
            if prop is not None:
                row["dv_from_propulsion"], row["dry_from_propulsion"] = prop
    return rows


#: 名称里这些词不参与比较。
#: ⚠ 只能放**国别前缀与通用类别词**，不能放型号本身
#:   （早版把 derby/darter/python 当噪声剔了，结果 Derby 对 il_derby 的名称分变成 0，
#:   反而被标成 physical-only）。
_NAME_NOISE = frozenset("aim aam pl rv us cn su fr jp il swd uk gr ir sws flz lwf ll"
                      " missile sam msl rocket missile launcher aarm sraam bvraam".split())


def _name_tokens(text) -> set:
    """把型号拆成可比的 token：字母数字分开，去掉噪声词。"""
    if not text:
        return set()
    raw = re.sub(r"([a-z])(\d)", r"\1 \2", str(text).lower())
    raw = re.sub(r"(\d)([a-z])", r"\1 \2", raw)
    return {t for t in re.split(r"[^a-z0-9]+", raw) if t and t not in _NAME_NOISE}


def _name_score(display: str, pool_row: dict) -> float:
    """名称相似度（越大越像）：型号里的数字/字母越吻合越高。

    ⚠ 这是**打平手**用的：兩枚弹物理参数一模一样时（如 AIM-120A 与瑞典 RB99），
    只能靠名字分辪。它**不**能单独决定匹配。
    """
    want = _name_tokens(display)
    if not want:
        return 0.0
    for cand in (pool_row.get("bullet_name"), pool_row.get("stem")):
        got = _name_tokens(cand)
        if got:
            want = want - got if False else want
            inter = len(want & got)
            if inter:
                return inter / float(len(want))
    return 0.0


#: 显示名 → Datamine stem 的**人工别名表**。
#: 只放“名字上看不出同一个东西”的：缩写、国别代号、译名差异。
#: 命中这张表就直接定为 exact（不再走物理叁子猜）。
_ALIAS = {
    "Red Top": "uk_redtop",
    "SRAAM": "uk_sraam",
    "Python 5": "il_python_5",
    "RB 98": "swd_rb98",
    "9M36": "su_9m36",
    "HQ-11": "250mm_fm_3000_user_cannon",
    "Python 5": "160mm_spyder_launcher_user_cannon",
    "RB 98": "127mm_iris_t_user_cannon",
    "9M36": "72mm_hn_6_launcher_user_cannon",
}


#: 变体后缀（同一枚弹的副本，参数一模一样）。目录里它们是**重复项**，
#: 匹配时应优先裸名。
_VARIANT_SUFFIX = ("_default", "_bol_pod", "_group", "_cwp", "_left", "_right",
                   "_atas_tiger", "_switzerland", "_fleet", "_export", "_late", "_early")


def _is_variant(stem) -> bool:
    """是不是同一枚弹的副本（后缀形式）。"""
    import re as _re
    s = str(stem or "")
    if s.endswith(_VARIANT_SUFFIX):
        return True
    return bool(_re.search(r"_f_?\d+$", s))      # _f_14 / _f14 这类载机专属


def _rank(cands: list[dict], display: str) -> list[dict]:
    """先按名称相似度降序，再按 native 名长度升序（优先裸名，不优先变体）。"""
    return sorted(cands, key=lambda r: (-_name_score(display, r),
                                        _is_variant(r.get("stem")),
                                        len(r.get("stem") or ""),
                                        r.get("stem") or ""))


def match_one(want: dict, pool: list[dict], display: str = "") -> tuple[dict | None, str]:
    """给名录里的一条，在池里找最可能的文件。返回 (candidate, confidence)。"""
    wm, wc, wl = want["mass"], want["caliber_mm"], want["length_m"]
    if not wm:
        return None, "no-mass"
    tol = wm * TOL_MASS_REL
    by_mass = _rank([p for p in pool if p["mass"] and abs(p["mass"] - wm) <= tol], display)
    if not by_mass:
        return None, "unmatched"
    if wc:
        by_mc = _rank([p for p in by_mass
                    if p["caliber_m"] and abs(p["caliber_m"] * 1000.0 - wc) <= TOL_CAL_MM], display)
    else:
        by_mc = []
    def pick(cands: list[dict], base: str) -> tuple[dict, str]:
        """从并列候选里挑一个，并决定要不要标 ambiguous。

        判定顺序（先强后弱）：
        1. 只有一个候选 -> base
        2. 名称相似度明显领先（>= 0.3）-> base
        3. 其余候选**全是同一枚弹的变体后缀**（_default/_bol_pod/_f_14 …）-> base
           （目录里同一枚弹常有多份副本，参数与名称都一样，不算歧义）
        4. 否则 -> base + "-ambiguous"（如 AIM-120A 与瑞典 RB99 真的同参数不同弹）
        """
        if len(cands) == 1:
            return cands[0], base
        top = _name_score(display, cands[0])
        second = max((_name_score(display, c) for c in cands[1:]), default=0.0)
        if top - second >= 0.3 and top > 0:
            return cands[0], base
        lead = cands[0].get("stem") or ""
        others = [c.get("stem") or "" for c in cands[1:]]
        if all(o == lead or o.startswith(lead) for o in others):
            return cands[0], base          # 全是同一 stem 的变体
        return cands[0], base + "-ambiguous"

    if by_mc and wl:
        by_mcl = _rank([p for p in by_mc if p["length_m"] and abs(p["length_m"] - wl) <= TOL_LEN_M], display)
        if by_mcl:
            # exact 还得有名字依据：物理三项吻合但名字一点不像（score=0）
            # 往往是“不同弹恰好同参数”（如 PL-15 vs 瑞典 rb75）。
            scored = [c for c in by_mcl if _name_score(display, c) > 0]
            if scored:
                return pick(scored, "exact")
            return pick(by_mcl, "physical-only")
    if by_mc:
        return pick(by_mc, "likely")
    return pick(by_mass, "guess")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--datamine", default=None, help="Datamine 根目录")
    ap.add_argument("--out", default=None, help="输出路径")
    args = ap.parse_args(argv)

    datamine = Path(args.datamine) if args.datamine else _default_datamine()
    out = Path(args.out) if args.out else OUT
    if not datamine.is_dir():
        print(f"Datamine 目录不存在：{datamine}", file=sys.stderr)
        return 2
    print(f"Datamine: {datamine}")

    pool = scan(datamine)
    print(f"扫到带参数的 .blkx：{len(pool)}")
    cat = json.loads(INDEX.read_text(encoding="utf-8"))
    print(f"名录型号：{len(cat)}")

    result, unmatched = {}, []
    for name, ent in cat.items():
        prm = ent.get("params") or {}
        want = {
            "mass": num(prm.get("Mass: [kg]")),
            "caliber_mm": num(prm.get("Calibre: [mm]")),
            "length_m": num(prm.get("Length: [m]")),
        }
        alias = _ALIAS.get(name)
        if alias:
            hit = next((x for x in pool if x["stem"] == alias), None)
            if hit is not None:
                result[name] = {"path": hit["path"], "native": hit["stem"],
                                "bullet_name": hit["bullet_name"], "sub": hit["sub"],
                                "mass": hit["mass"], "caliber_m": hit["caliber_m"],
                                "length_m": hit["length_m"], "confidence": "alias",
                                "pages": ent.get("pages") or []}
                continue
        got, conf = match_one(want, pool, display=name)
        if got:
            result[name] = {"path": got["path"], "native": got["stem"],
                            "bullet_name": got["bullet_name"], "sub": got["sub"],
                            "mass": got["mass"], "caliber_m": got["caliber_m"],
                            "length_m": got["length_m"], "confidence": conf,
                            "pages": ent.get("pages") or []}
        else:
            unmatched.append({"name": name, "reason": conf, "want": want,
                              "pages": ent.get("pages") or []})

    from collections import Counter
    dist = Counter(v["confidence"] for v in result.values())
    print()
    print("命中 %d / %d" % (len(result), len(cat)))
    for k, v in sorted(dist.items()):
        print("  %-18s %d" % (k, v))
    print("未命中 %d" % len(unmatched))
    if unmatched:
        print("  前 8 个：")
        for u in unmatched[:8]:
            print("    %-26s %s mass=%s" % (u["name"][:26], u["reason"], u["want"]["mass"]))

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"matched": result, "unmatched": unmatched},
                              ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print()
    print(f"写出 {out}  ({out.stat().st_size} B)")
    return 0 if result else 1


def _default_datamine() -> Path:
    """优先环境变量，其次盘上已有的几个候选。"""
    import os
    env = os.environ.get("MSIM_DATAMINE")
    if env:
        return Path(env)
    for cand in (r"E:\WT\War-Thunder-Datamine-2.61",
                 r"E:\WT\War-Thunder-Datamine"):
        p = Path(cand)
        if p.is_dir():
            return p
    return Path(r"E:\WT\War-Thunder-Datamine")


if __name__ == "__main__":
    raise SystemExit(main())
