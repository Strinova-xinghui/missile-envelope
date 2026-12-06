# -*- coding: utf-8 -*-
"""上游更新 -> 本地重算（自托管站点的**计算入口**，2026-12-05 用户口径）。

一条命令做完一次刷新：

    读快照版本 -> 与状态文件比（没变就早退）-> 重生成候选清单（AAM 默认放行 + 黑名单）
    -> 按快照登记数据（内存，不落盘游戏数据）-> 写三要素目录 -> 写机动性能 -> 落状态文件

三条纪律：

1. **不联网**：只读本地 Datamine 检出的 git 对象（partial clone 会按需取 blob，那是 git 的事）；
2. **不发布**：只写 results/ 与 configs/aam_candidates.json；发布是 refresh_site.py 的事；
3. **失败就停**：任何一步抛错都非零退出，状态文件不更新 —— 宁可这次不刷新，也不留半套产物。

用法（Windows，自托管机器上由计划任务/runner 调）::

    python scripts/refresh_from_upstream.py                     # 默认 master，算目录+机动
    python scripts/refresh_from_upstream.py --ref 2.62.0.21     # 钉一个 tag（可复现）
    python scripts/refresh_from_upstream.py --no-maneuver       # 只算三要素目录（秒级）
    python scripts/refresh_from_upstream.py --force             # 忽略状态文件，强制重算
    python scripts/refresh_from_upstream.py --check             # 只核对现有产物与快照一致
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import build_aam_candidates as bac  # noqa: E402
import build_display_names as bdn  # noqa: E402
from missile_sim import aam, catalog, maneuver, upstream  # noqa: E402

#: 上游语言表（型号显示名）。缺失不算错：页面回落 native，判据会列出缺的。
LANG_CSV = "lang.vromfs.bin_u/lang/units_weaponry.csv"

DEFAULT_DATAMINE = Path(os.environ.get("WT_DATAMINE") or r"E:/WT/War-Thunder-Datamine")
STATE = ROOT / "build" / "refresh-state.json"


def _version_of(repo: Path, ref: str) -> str:
    """快照的版本号：git 里的 version 文件（上游每次更新都会改它）。"""
    try:
        return bac._git(repo, "show", ref + ":version").strip()
    except SystemExit:
        return ""


def _commit_of(repo: Path, ref: str) -> str:
    return bac._git(repo, "rev-parse", ref + "^{commit}")


def load_state(path: Path = STATE) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_state(state: dict, path: Path = STATE) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return path


def same_snapshot(state: dict, commit: str, version: str) -> bool:
    return (str(state.get("commit") or "") == str(commit)
            and str(state.get("version") or "") == str(version))


def covers_steps(state: dict, need) -> bool:
    """状态文件里**已经算过**这次要求的每一步吗？

    ⚠ 2026-12-05 踩过：先跑 --no-maneuver（只写 candidates/catalog），状态文件就记了
    "这个快照已刷新"；下一次完整跑若只比 commit+version，就会**跳过去**，
    于是机动性能永远停在旧版本而日志说"已是最新"。所以门控必须带上"要求了哪几步"。
    """
    have = set((state.get("steps") or {}).keys())
    return set(need or ()) <= have


def refresh_names(repo: Path, ref: str) -> dict:
    """从快照里取语言表 -> 重生成 configs/weapon_display_names.json（失败只告警，不阻断）。"""
    import tempfile
    local = Path(repo) / LANG_CSV
    if local.is_file():
        # 工作树里有就直接用（partial clone 下取这个 blob 可能要联网，能省则省）
        return _write_names(local)
    try:
        text = bac._git(repo, "show", ref + ":" + LANG_CSV)
    except SystemExit:
        return {"skipped": "快照里取不到 %s（partial clone 缺 blob 且网络不可用？）" % LANG_CSV}
    with tempfile.TemporaryDirectory(prefix="lang-") as tmp:
        csv_path = Path(tmp) / "units_weaponry.csv"
        csv_path.write_text(text + "\n", encoding="utf-8")
        return _write_names(csv_path)


def _write_names(csv_path: Path) -> dict:
    path = bdn.write(path=None, lang_path=Path(csv_path))
    rec = json.loads(Path(path).read_text(encoding="utf-8"))
    return {"path": str(Path(path).relative_to(ROOT)), "names": len(rec.get("names") or {})}


def refresh(datamine: Path, ref: str, *, state_path: Path = STATE, force: bool = False,
            do_candidates: bool = True, do_catalog: bool = True, do_maneuver: bool = True,
            do_names: bool = True, tier: str = "fast", quiet: bool = False,
            use_cache: bool = True) -> dict:
    """跑一次刷新，返回台账（不发布）。没变化/没算任何东西时 changed=False。"""
    repo = Path(datamine)
    if not (repo / ".git").exists():
        raise SystemExit("不是 git 检出：%s" % repo)
    resolved = bac._resolve_ref(repo, ref)
    commit = _commit_of(repo, resolved)
    version = _version_of(repo, resolved)
    state = load_state(state_path)
    out = {"ref": resolved, "commit": commit, "version": version, "changed": False,
           "steps": {}, "started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}

    need = set()
    if do_candidates:
        need.add("candidates")
    if do_catalog:
        need.add("catalog")
    if do_maneuver:
        need.add("maneuver")
    if same_snapshot(state, commit, version) and covers_steps(state, need) and not force:
        out["skipped"] = "状态文件里已经是这个快照（--force 可强制重算）"
        if not quiet:
            print("快照没变：%s @ %s（%s）—— 跳过" % (resolved, commit[:10], version))
        return out

    t0 = time.time()
    if not quiet:
        print("刷新：%s @ %s（%s）" % (resolved, commit[:10], version or "version 文件缺失"))

    # 1) 候选清单（AAM 默认放行 + 黑名单）：新弹必须先能进清单，否则后面永远算不到
    if do_candidates:
        rec, failures = bac.build(repo, resolved, bac.BLACKLIST)
        if failures:
            raise SystemExit("有 %d 枚 AAM 算不出来，先改黑名单再跑：%r"
                             % (len(failures), [n for n, _w in failures]))
        bac.Path(bac.CANDIDATES).write_text(
            json.dumps(rec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        out["steps"]["candidates"] = {"count": rec["count"], "excluded": len(rec["excluded"])}
        if not quiet:
            print("  候选清单：%d 枚（排除 %d 条）" % (rec["count"], len(rec["excluded"])))

    # 1.5) 显示名（可选；失败只告警）——必须在算目录之前，目录会读它
    if do_names:
        try:
            step = refresh_names(repo, resolved)
            out["steps"]["names"] = step
            if not quiet:
                why = step.get("skipped") or step.get("error")
                if why:
                    print("  显示名：跳过（%s）" % why)
                else:
                    print("  显示名：%d 条 -> %s" % (step.get("names", 0), step.get("path")))
        except Exception as exc:                              # noqa: BLE001
            out["steps"]["names"] = {"error": "%s: %s" % (type(exc).__name__, exc)}
            if not quiet:
                print("  显示名：跳过（%s）" % exc)

    # 2) 登记（内存；不写任何 blk 字节）
    names = upstream.register_git_ref(repo, resolved, version or resolved, aam_only=True)
    if not names:
        raise SystemExit("登记后一枚都没有：黑名单是不是把整族都挡了？")
    out["steps"]["registered"] = len(names)
    if not quiet:
        print("  登记：%d 枚 AAM（timing_basis 默认仍是 2.59.0.28）" % len(names))

    # 3) 三要素目录
    if do_catalog:
        path = catalog.write_json(version=version or resolved)
        rec = catalog.load(path)
        catalog.verify(rec, version=version or resolved, full=False)
        out["steps"]["catalog"] = {"path": str(path.relative_to(ROOT)), "count": rec["count"]}
        if not quiet:
            print("  三要素目录：%d 型 -> %s" % (rec["count"], path.relative_to(ROOT)))

    # 4) 机动性能（包线 + 沙盒网格）—— 本机 fast 档约 380 s，别在交互里跑
    if do_maneuver:
        cache = maneuver.cache_dir_default() if use_cache else None
        path = maneuver.write_json(version=version or resolved, tier=tier,
                                   data_source=(str(repo), resolved), cache_dir=cache)
        rec = maneuver.load(path)
        out["steps"]["maneuver"] = {"path": str(path.relative_to(ROOT)),
                                    "missiles": len(rec["missiles"]),
                                    "tracks": len(rec["tracks"])}
        if not quiet:
            print("  机动性能：%d 型 / %d 条轨迹 -> %s"
                  % (len(rec["missiles"]), len(rec["tracks"]), path.relative_to(ROOT)))

    out["changed"] = True
    out["elapsed_s"] = round(time.time() - t0, 1)
    out["finished_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    # 合并旧步骤：这次没算的那几步（--no-maneuver）保持上一次的记录，别把它们抹掉
    merged = dict(state.get("steps") or {})
    merged.update(out["steps"])
    out["steps"] = merged
    save_state(out, state_path)
    if not quiet:
        print("完成：%.1f s（状态写入 %s）" % (out["elapsed_s"], state_path))
    return out


def check(datamine: Path, ref: str, *, state_path: Path = STATE) -> int:
    """只核对：状态文件、候选清单、目录的 data_version 是否与快照一致（不重算机动）。"""
    repo = Path(datamine)
    resolved = bac._resolve_ref(repo, ref)
    commit = _commit_of(repo, resolved)
    version = _version_of(repo, resolved)
    state = load_state(state_path)
    problems = []
    if not same_snapshot(state, commit, version):
        problems.append("状态文件落后：它记的是 %s @ %s，快照是 %s @ %s"
                        % (state.get("version"), str(state.get("commit"))[:10],
                           version, commit[:10]))
    rec = catalog.load()
    got = str((rec.get("solver") or {}).get("data_version") or "")
    if got != (version or resolved):
        problems.append("目录的 data_version=%r 与快照 %r 不一致" % (got, version or resolved))
    cand = json.loads(bac.CANDIDATES.read_text(encoding="utf-8"))
    gen = cand.get("generated_from") or {}
    if str(gen.get("ref") or "") != resolved:
        problems.append("候选清单是用 %r 生成的，快照是 %r" % (gen.get("ref"), resolved))
    for p in problems:
        print("  x " + p)
    if problems:
        return 2
    print("一致：%s @ %s（%s），目录 %d 型、候选 %d 枚"
          % (resolved, commit[:10], version, rec.get("count"), cand.get("count")))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="上游更新 -> 本地重算（三要素 + 机动性能）")
    ap.add_argument("--datamine", default=str(DEFAULT_DATAMINE))
    ap.add_argument("--ref", default="master")
    ap.add_argument("--state", default=str(STATE))
    ap.add_argument("--force", action="store_true", help="忽略状态文件强制重算")
    ap.add_argument("--no-maneuver", action="store_true", help="只算三要素目录（秒级）")
    ap.add_argument("--no-candidates", action="store_true", help="不重生成候选清单")
    ap.add_argument("--no-catalog", action="store_true", help="不算三要素目录")
    ap.add_argument("--no-names", action="store_true", help="不重生成型号显示名")
    ap.add_argument("--no-cache", action="store_true",
                    help="不用逐弹增量缓存（默认用 results/cache/maneuver，云端由 actions/cache 持久化）")
    ap.add_argument("--tier", default="fast", choices=("fast", "standard"))
    ap.add_argument("--check", action="store_true", help="只核对，不重算")
    ap.add_argument("--dry-run", action="store_true", help="只打印快照与版本，不写任何东西")
    args = ap.parse_args(argv)

    datamine = Path(args.datamine)
    repo = datamine
    if args.dry_run:
        resolved = bac._resolve_ref(repo, args.ref)
        print("ref=%s commit=%s version=%s" % (resolved, _commit_of(repo, resolved)[:10],
                                               _version_of(repo, resolved)))
        return 0
    if args.check:
        return check(datamine, args.ref, state_path=Path(args.state))
    refresh(datamine, args.ref, state_path=Path(args.state), force=args.force,
            do_candidates=not args.no_candidates, do_catalog=not args.no_catalog,
            do_maneuver=not args.no_maneuver, do_names=not args.no_names, tier=args.tier,
            use_cache=not args.no_cache)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
