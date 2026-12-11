# -*- coding: utf-8 -*-
"""机动包线：实测 vs 理论的审计脚本（2026-12-05 探究，不进交付链路）。

跑法::

    python spikes/maneuver_theory_audit.py            # 审计现有产物
    python spikes/maneuver_theory_audit.py --raw PL-12   # 顺带看一枚弹的原始样本

回答两个问题：

1. 现产物里的"实测包线"（maneuver_envelope.json 的 n_max）**物理上可能吗**？
   —— 用纯气动绝对上界 n ≤ q·SL·CyMaxAoA/(m_dry·g0) 逐点比。
2. 一条**准稳态理论**能对到多少？
   —— n = min(n_cmd, q·SL·CL(δ)/(m·g0))，δ = min(fins, control_limit/q)，
      CL = cy·sin(δ)（超过 cy_peak 折回）。

⚠ 结论写在 docs/MANEUVER-THEORY-VS-MEASURED.md，本脚本只出数。
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from missile_sim import maneuver, pool, solver  # noqa: E402

G0 = 9.81


def measured_rows() -> tuple:
    rec = json.loads((ROOT / "results" / "maneuver_envelope.json").read_text(encoding="utf-8"))
    return rec, rec["q_kpa"]


def audit_bound(rec, qs) -> dict:
    """逐点与纯气动上界比（含推力/重力的 n_g 可以超过它 —— 那正是问题所在）。"""
    pts = over = over2 = 0
    worst = []
    for row in rec["missiles"]:
        sl, peak, m = row.get("sl_m2"), row.get("cy_peak"), row.get("m_dry")
        if not (sl and peak and m):
            continue
        for q_k, n in zip(qs, row["n_max"]):
            if n is None:
                continue
            bound = (q_k * 1000.0) * sl * peak / (m * G0)
            pts += 1
            if n > bound * 1.02:
                over += 1
                worst.append((n / bound if bound > 0 else 99.0, row["key"], q_k, n, bound))
                if n > bound * 2.0:
                    over2 += 1
    worst.sort(reverse=True)
    return {"points": pts, "over": over, "over2x": over2, "worst": worst[:10]}


def theory_vs_measured(rec, qs) -> dict:
    wt = solver.load_solver()
    errs = []
    for row in rec["missiles"]:
        try:
            body = wt.Body(dict(solver.profile(row["native"])))
        except Exception:                                        # noqa: BLE001
            continue
        sl, cy, peak = body.lift_area, body.cy, body.cy_peak
        fins, climit = float(body.fins[0]), float(body.control_limit)
        m, n_cmd = float(row.get("m_dry") or 0.0), float(row.get("n_cmd") or 0.0)
        if not (m > 0 and n_cmd > 0):
            continue
        for q_k, meas in zip(qs, row["n_max"]):
            if meas is None:
                continue
            q = q_k * 1000.0
            delta = min(fins, climit / q) if q > 0 else fins
            cl = cy * math.sin(delta)
            if cl > peak:
                cl = max(0.0, 2.0 * peak - cl)
            n_th = min(n_cmd, q * sl * cl / (m * G0))
            errs.append((abs(n_th - meas) / max(meas, 1e-6), row["key"], q_k, meas, n_th))
    errs.sort(reverse=True)
    rel = sorted(e[0] for e in errs)
    return {
        "points": len(errs),
        "median": rel[len(rel) // 2] if rel else None,
        "p90": rel[int(len(rel) * 0.9)] if rel else None,
        "worst": errs[:10],
    }


def raw_samples(key: str) -> None:
    """一枚弹在 (5 km, 250 m/s) 的原始样本：n_g 随 q 的爬升过程。"""
    lim = maneuver.limits_of(pool.resolve(key))
    samples = maneuver._sample_envelope(lim, (5000.0,), (250.0,), 3.0)
    print("%s @ 5 km / 250 m/s：%d 个样本" % (key, len(samples)))
    for q, n in samples[:12]:
        print("   q=%8.0f Pa  n=%6.2f G" % (q, n))
    if samples:
        third = max(1, len(samples) // 3)
        for i in range(3):
            part = samples[i * third:(i + 1) * third]
            if part:
                ns = [n for _q, n in part]
                print("   第 %d 段：max %.2f / mean %.2f" % (i + 1, max(ns), sum(ns) / len(ns)))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="机动包线：实测 vs 理论审计")
    ap.add_argument("--raw", default=None, help="顺带打印这枚弹的原始样本（如 PL-12）")
    args = ap.parse_args(argv)
    rec, qs = measured_rows()
    print("产物 schema=%s，%d 型弹，%d 个 q 层" % (rec.get("schema"), len(rec["missiles"]), len(qs)))
    b = audit_bound(rec, qs)
    print("\n[1] 超过纯气动上界（+2%%）：%d/%d 点，其中 >2x 的 %d 点"
          % (b["over"], b["points"], b["over2x"]))
    for ratio, key, q, n, bound in b["worst"]:
        print("    %.1fx  %-10s q=%-6s n=%.1f  上界=%.1f" % (ratio, key, q, n, bound))
    t = theory_vs_measured(rec, qs)
    print("\n[2] 准稳态理论 vs 实测：median %.1f%% / p90 %.1f%%（%d 点）"
          % (100 * (t["median"] or 0), 100 * (t["p90"] or 0), t["points"]))
    for rel, key, q, meas, th in t["worst"]:
        print("    %5.0f%%  %-10s q=%-6s 实测=%-6.1f 理论=%-6.1f" % (100 * rel, key, q, meas, th))
    if args.raw:
        print()
        raw_samples(args.raw)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
