# -*- coding: utf-8 -*-
"""把「AAM 默认放行 + 黑名单例外」落成 configs/aam_candidates.json（2026-12-05 用户口径）。

以前这份清单是**手写的 19 枚白名单**：测试服一更新大版本，新导弹永远进不来，而「不在名单里」
与「这枚不存在」在页面上长得一模一样。现在反过来 —— 清单是**生成物**：

    扫快照 -> 判 AAM（游戏自己的 bulletType / iconType）-> 默认放行
           -> 去 _default 孪生 -> 减 configs/aam_blacklist.json -> 逐枚验算 -> 写盘

用法::

    python scripts/build_aam_candidates.py                    # 默认扫 master
    python scripts/build_aam_candidates.py --ref 2.62.0.21    # 扫一个 tag（可复现）
    python scripts/build_aam_candidates.py --check            # 只核对现有清单是否过期
    python scripts/build_aam_candidates.py --summary          # 只看统计，不写盘

三条纪律（与 tests/test_aam.py 一一对应）：

1. **默认放行**：判据命中就进，不靠人记名单；例外只能写进黑名单，且必须写 reason。
2. **清单不含参数**：只写弹名 / 引导头类型 / 出处；算出来的 ΔV、BC 一律不进这份文件
   （那是派生数值，不是清单；清单要能公开、能随站发）。
3. **放行 = 算得出来**：写盘前逐枚用 mapping.blk_metrics() 验算；有算不出来的就**不写**，
   把可以直接粘进黑名单的条目打出来 —— 宁可停，也不要让页面悄悄少一枚。

⚠ 它**不联网**（没有网络请求）：只读本地 Datamine 检出的 git 对象。partial clone 下
   git 会按需取 blob，那是 git 自己在取，本脚本只调 git。
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from missile_sim import aam, mapping, upstream  # noqa: E402

CANDIDATES = ROOT / "configs" / "aam_candidates.json"
BLACKLIST = ROOT / "configs" / "aam_blacklist.json"
DATAMINE = Path(__import__("os").environ.get("WT_DATAMINE") or r"E:/WT/War-Thunder-Datamine")

SOURCE_DIR = "aces.vromfs.bin_u/gamedata/weapons/rocketguns"
RAW_BASE = "https://raw.githubusercontent.com/gszabi99/War-Thunder-Datamine/"

README = [
    "这份清单是**生成物**：python scripts/build_aam_candidates.py --ref <tag>（默认 master）。",
    "判据 = AAM 默认放行（火箭块 bulletType=aam，或 iconType 含 air_to_air）；例外只写在 configs/aam_blacklist.json（每条必须写 reason）。",
    "清单只带弹名与引导头类型，**不含任何参数** —— 发出去也不含游戏数据字节。",
    "改名单请改黑名单，别手改本文件（下一次生成会覆盖）。",
]


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True)
    if proc.returncode != 0:
        raise SystemExit("git %s 失败：%s" % (" ".join(args),
                                             proc.stderr.decode("utf-8", "replace")[:300]))
    return proc.stdout.decode("utf-8", "replace").strip()


def _resolve_ref(repo: Path, want: str) -> str:
    """把 --ref 归成 git 认的 ref；不存在就报错并列出近的几个 tag。

    ⚠ 顺序是 **tag -> origin/<分支> -> 本地分支**（2026-12-05 踩过）：本地 checkout 常年停在旧版本，
    "--ref master" 若先命中本地 master，就会拿**旧快照**生成清单而看不出来。
    origin/master 才是"上游现在是什么"。
    """
    for cand in ("refs/tags/" + want, "origin/" + want, want):
        try:
            _git(repo, "rev-parse", "--verify", "--quiet", cand + "^{commit}")
            return cand
        except SystemExit:
            continue
    tags = [t for t in _git(repo, "tag", "--sort=-v:refname").splitlines() if t][:5]
    raise SystemExit("本地 Datamine 里没有 ref %r。近的几个 tag：%s\n"
                     "（partial clone 需要先 git fetch origin refs/tags/<tag>）"
                     % (want, ", ".join(tags) or "（无）"))


def scan(repo: Path, ref: str):
    """扫一个 ref -> (rockets, stats)。"""
    names = upstream.list_rockguns(repo, ref)
    if not names:
        raise SystemExit("%s 里没有 %s/*.blkx（ref 对不对？）" % (ref, SOURCE_DIR))
    blobs = upstream.load_blkx_many_from_ref(repo, ref, names)
    rockets = aam.rockets_from_blobs(blobs)
    return names, blobs, rockets


def build(repo: Path, ref: str, blacklist_path: Path) -> dict:
    names, blobs, rockets = scan(repo, ref)
    rows = aam.rows_from_rockets(rockets)
    black = aam.load_blacklist(blacklist_path)
    allowed, blocked = aam.partition(rows, black)

    # 逐枚验算：放行 = 算得出来（只借用公式，**不把结果写进清单**）
    failures = []
    for native in sorted(allowed):
        try:
            got = mapping.blk_metrics(rockets[native])
            if not (got.dv > 0 and got.bc > 0):
                failures.append((native, "算出来不是正量（dv=%r bc=%r）" % (got.dv, got.bc)))
        except Exception as exc:                            # noqa: BLE001
            failures.append((native, "%s: %s" % (type(exc).__name__, exc)))

    # excluded：黑名单 + 内置去重（_default 孪生）
    excluded = [{"native": n, "reason": r} for n, r in sorted(blocked)]
    kept = set(allowed)
    for native in sorted(set(rows) - kept):
        if aam.twin_of(native) and aam.blacklisted_by(native, black) is None:
            excluded.append({"native": native,
                             "reason": "_default 孪生：与 %s 同源，不重复拉" % aam.twin_of(native)})

    candidates = [{"key": n, "native": n, "seeker": (allowed[n].get("seeker") or "UNKNOWN")}
                  for n in sorted(allowed)]
    commit = _git(repo, "rev-parse", "--short", ref + "^{commit}")
    return {
        "_readme": README,
        "schema": 2,
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "generated_from": {"ref": ref, "commit": commit, "scanned": len(names),
                           "blobs": len(blobs), "aam": len(rows), "kept": len(candidates)},
        "source": {"repo": "https://github.com/gszabi99/War-Thunder-Datamine",
                   "ref": "master", "dir": SOURCE_DIR,
                   "raw_base": RAW_BASE + "master/",
                   "note": "下载地址 = raw_base + dir + / + native + .blkx；单份约 29 KB。"},
        "fields": ["key", "native", "seeker"],
        "count": len(candidates),
        "candidates": candidates,
        "excluded": excluded,
    }, failures


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="按「AAM 默认放行 + 黑名单」重生成候选清单")
    ap.add_argument("--datamine", default=str(DATAMINE))
    ap.add_argument("--ref", default="master")
    ap.add_argument("--out", default=str(CANDIDATES))
    ap.add_argument("--blacklist", default=str(BLACKLIST))
    ap.add_argument("--check", action="store_true", help="只核对现有清单是否与快照一致")
    ap.add_argument("--summary", action="store_true", help="只打印统计，不写盘")
    args = ap.parse_args(argv)

    repo = Path(args.datamine)
    if not (repo / ".git").exists():
        raise SystemExit("不是 git 检出：%s" % repo)
    blacklist = Path(args.blacklist)
    ref = _resolve_ref(repo, args.ref)
    rec, failures = build(repo, ref, blacklist)
    g = rec["generated_from"]
    print("快照 %s @ %s：扫 %d 个 blkx -> AAM %d -> 去黑名单/孪生后放行 %d"
          % (ref, g["commit"], g["scanned"], g["aam"], rec["count"]))
    if args.summary:
        kinds = {}
        for row in rec["candidates"]:
            kinds[row["seeker"]] = kinds.get(row["seeker"], 0) + 1
        print("引导头分布：%s" % kinds)
    if failures:
        print("\n有 %d 枚放行了却**算不出来**（不写盘）。把下面几行粘进 %s 再跑："
              % (len(failures), blacklist))
        print('  {"native": "<name>", "reason": "<为什么>"},')
        for native, why in failures:
            print("  %-28s %s" % (native, why))
        return 2

    if args.check:
        cur = json.loads(Path(args.out).read_text(encoding="utf-8"))
        same = ([r["native"] for r in cur.get("candidates") or []]
                == [r["native"] for r in rec["candidates"]])
        if not same or int(cur.get("count") or 0) != rec["count"]:
            print("清单已过期：现有 %d 枚，快照里 %d 枚 —— 跑一次不带 --check 的重生成"
                  % (int(cur.get("count") or 0), rec["count"]))
            return 1
        print("清单与快照一致（%d 枚）" % rec["count"])
        return 0

    Path(args.out).write_text(json.dumps(rec, ensure_ascii=False, indent=1) + "\n",
                              encoding="utf-8")
    print("已写出：%s（%d 枚候选，%d 条排除）" % (args.out, rec["count"], len(rec["excluded"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
