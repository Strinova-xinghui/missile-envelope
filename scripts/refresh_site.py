# -*- coding: utf-8 -*-
"""自托管静态站：**算 -> 建 -> 发布**（用户 2026-12-05 口径：线上静态站自托管）。

分工：

    refresh_from_upstream.py   只算（三要素 + 机动性能；不发布）
    sitebuild.build_static_app 只建（lite 档，28 个文件）
    refresh_site.sync_tree     只发（镜像到目标目录，逐文件字节核对）

三条纪律：

1. **发布目录里不许出现游戏数据**：出站前扫一遍，见到 .blk/.blkx/inputs/ 直接失败；
2. **失败不发布**：算失败、建失败、核对不一致，都非零退出且不动目标目录；
3. **只在最后一步动目标目录**：先拷到目标下的临时目录核对，再整体换位。

用法（自托管机器上由计划任务 / self-hosted runner 调）::

    python scripts/refresh_site.py --deploy-to D:/www/missile-envelope
    python scripts/refresh_site.py --skip-refresh --deploy-to ...     # 只重建+发布
    python scripts/refresh_site.py --dry-run                          # 只算+建，不发布
    python scripts/refresh_site.py --check                            # 核对产物与快照一致
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import refresh_from_upstream as rfu  # noqa: E402
from missile_sim import sitebuild  # noqa: E402

#: 发布目录里**不许出现**的东西（游戏数据 / 内核资源目录）。
FORBIDDEN_SUFFIXES = (".blk", ".blkx", ".vromfs", ".bin_u")
FORBIDDEN_NAMES = ("presets.json", "manifest.json")

#: 发布目标里的**保留项**：Git 元数据与仓库级文件不参与镜像。
#: ⚠ 2026-12-05 差点踩上：gh-pages worktree 的 `.git` 是一个**文件**（gitdir 指针），
#: 镜像会把它当"多余文件"删掉 —— 目标仓当场变成普通目录，而且看起来只是"发布成功"。
#: 另：`.github/` 也保留 —— 云端刷新（GitHub Actions）的 workflow 与它一起住在 gh-pages 上，
#: 发布时把它删掉等于把"自动刷新"自己关掉（而且下次 cron 就没入口了）。
KEEP_TOP = {".git", ".gitattributes", ".gitkeep", "README.md", ".github", "versions"}


def _kept(rel: str) -> bool:
    return rel.split("/", 1)[0] in KEEP_TOP


class PublishError(RuntimeError):
    """发布前闸门没过（有游戏数据 / 字节不一致 / 源目录不存在）。"""


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_no_game_data(root: Path) -> None:
    """出站闸门：发布目录里一个游戏数据文件都不许有。"""
    root = Path(root)
    bad = []
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        if p.suffix.lower() in FORBIDDEN_SUFFIXES or p.name in FORBIDDEN_NAMES:
            bad.append(str(p.relative_to(root)))
        elif "inputs" in p.parts and "wt-missile" in p.parts:
            bad.append(str(p.relative_to(root)))
    if bad:
        raise PublishError("发布目录里出现了不该发的文件：%r" % bad[:5])


def _files(root: Path) -> list:
    return sorted(p for p in Path(root).rglob("*") if p.is_file())


def sync_tree(src: Path, dst: Path, *, dry_run: bool = False) -> dict:
    """把 src **镜像**到 dst：多余删除、内容不同才拷、拷完逐文件对 sha。

    目标目录只在整棵拷好并核对通过之后才替换 —— 中途失败不会留下半个站点。
    """
    src, dst = Path(src), Path(dst)
    if not src.is_dir():
        raise PublishError("源目录不存在：%s（先构建）" % src)
    check_no_game_data(src)
    plan = {p.relative_to(src).as_posix(): p for p in _files(src)
            if not _kept(p.relative_to(src).as_posix())}
    stale = []
    if dst.exists():
        stale = [p.relative_to(dst).as_posix() for p in _files(dst)
                 if p.relative_to(dst).as_posix() not in plan
                 and not _kept(p.relative_to(dst).as_posix())]
    staged = dst.with_name(dst.name + ".staging")
    report = {"src": str(src), "dst": str(dst), "files": len(plan),
              "removed": sorted(stale), "copied": [], "unchanged": [], "dry_run": dry_run}
    if dry_run:
        report["would_copy"] = sorted(plan)
        return report
    if staged.exists():
        shutil.rmtree(staged)
    for rel, p in plan.items():
        target = staged / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, target)
        want, got = file_sha256(p), file_sha256(target)
        if want != got:
            raise PublishError("拷贝后字节不一致：%s" % rel)
        if dst.exists() and (dst / rel).is_file() and file_sha256(dst / rel) == want:
            report["unchanged"].append(rel)
        else:
            report["copied"].append(rel)
    dst.mkdir(parents=True, exist_ok=True)
    for rel in stale:
        try:
            (dst / rel).unlink()
        except FileNotFoundError:
            pass
    for rel in plan:
        target = dst / rel
        if target.exists() and file_sha256(target) == file_sha256(src / rel):
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        os_replace(staged / rel, target)
    # 收尾：删掉空目录与临时目录
    for p in sorted(staged.rglob("*"), reverse=True):
        if p.is_dir():
            try:
                p.rmdir()
            except OSError:
                pass
    try:
        staged.rmdir()
    except OSError:
        pass
    # 最终核对：目标 = 源
    diff = [rel for rel in plan if file_sha256(dst / rel) != file_sha256(src / rel)]
    if diff:
        raise PublishError("发布后核对失败：%r" % diff[:5])
    report["verified"] = True
    return report


def os_replace(a: Path, b: Path) -> None:
    """同盘原子替换（Windows 上 os.replace 即 MoveFileEx）。"""
    os.replace(str(a), str(b))


def publish(datamine: Path, ref: str, *, deploy_to: Path, out: Path = ROOT / "build" / "site-app",
            source_url: str | None = None, force: bool = False, skip_refresh: bool = False,
            no_maneuver: bool = False, dry_run: bool = False, quiet: bool = False,
            versions_index: Path | str | dict | None = None) -> dict:
    """算 -> 建 -> 发布。任何一步失败都抛错（不发布）。

    P2（2026-12-16）：`versions_index` 给前端数据版本下拉用的索引（一般指向已发布站点的
    `versions/index.json`，如 `deploy_to/versions/index.json`）。不给时 build_static_app 会看
    `root/versions/index.json`（仓库里没有就内嵌一份空索引，页面照常工作、无历史版本可选）。
    """
    out = Path(out)
    result = {"out": str(out), "deploy_to": str(deploy_to), "dry_run": dry_run}
    if not skip_refresh:
        result["refresh"] = rfu.refresh(datamine, ref, force=force,
                                        do_maneuver=not no_maneuver, quiet=quiet)
    # 版本索引（P2）：没显式给时，优先用发布目标已有的 versions/index.json（刚归档/已上线的版本清单）；
    # 目标还没有归档就交给 build_static_app 的默认（root/versions/index.json，或空索引）。
    idx = versions_index
    if idx is None:
        cand = Path(deploy_to) / "versions" / "index.json"
        if cand.is_file():
            idx = cand
    build = sitebuild.build_static_app(out, source_url=source_url, versions_index=idx)
    result["build"] = {"profile": build.get("profile"), "files": len(build.get("written") or [])}
    if not quiet:
        print("  站点：%s（%s 档，%d 个文件）"
              % (out, build.get("profile"), result["build"]["files"]))
    if dry_run:
        result["deploy"] = sync_tree(out, Path(deploy_to), dry_run=True)
        return result
    result["deploy"] = sync_tree(out, Path(deploy_to))
    manifest = {"generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "files": {p.relative_to(out).as_posix(): file_sha256(p) for p in _files(out)}}
    (ROOT / "build" / "deployed.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="自托管静态站：算 -> 建 -> 发布")
    ap.add_argument("--datamine", default=str(rfu.DEFAULT_DATAMINE))
    ap.add_argument("--ref", default="master")
    ap.add_argument("--deploy-to", default=None, help="发布目标目录（自托管 web 根；不给就只算+建）")
    ap.add_argument("--out", default=str(ROOT / "build" / "site-app"))
    ap.add_argument("--source-url", default=None, help="公开源码仓库地址（给了才在页脚出链接）")
    ap.add_argument("--force", action="store_true", help="忽略状态文件强制重算")
    ap.add_argument("--skip-refresh", action="store_true", help="跳过重算，只重建+发布")
    ap.add_argument("--no-maneuver", action="store_true", help="跳动机动性能（省 380 s）")
    ap.add_argument("--dry-run", action="store_true", help="只算+建，不写目标目录")
    ap.add_argument("--versions-index", default=None,
                    help="版本索引 JSON 路径（默认看 <root>/versions/index.json；一般指向 --deploy-to/versions/index.json）")
    ap.add_argument("--check", action="store_true", help="只核对产物与快照一致")
    args = ap.parse_args(argv)

    if args.check:
        return rfu.check(Path(args.datamine), args.ref)
    if not args.deploy_to and not args.dry_run:
        raise SystemExit("要么给 --deploy-to，要么加 --dry-run（只算+建）")
    report = publish(Path(args.datamine), args.ref,
                     deploy_to=Path(args.deploy_to or (ROOT / "build" / "site-app")),
                     out=Path(args.out), source_url=args.source_url, force=args.force,
                     skip_refresh=args.skip_refresh, no_maneuver=args.no_maneuver,
                     dry_run=args.dry_run or not args.deploy_to,
                     versions_index=args.versions_index)
    d = report.get("deploy") or {}
    print("发布：%d 个文件（拷贝 %d、未变 %d、删除 %d）%s"
          % (d.get("files", 0), len(d.get("copied") or []), len(d.get("unchanged") or []),
             len(d.get("removed") or []), "（dry-run）" if d.get("dry_run") else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
