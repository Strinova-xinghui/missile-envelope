# -*- coding: utf-8 -*-
"""把一棵目录树发布到 GitHub 分支 —— 走 **Git Data API**（不依赖 git push）。

为什么需要这个：本机到 github.com:443 的 git 通道时通时断（Recrawl/连接被重置），
但 api.github.com 与 gh CLI 一直可用。发布是"读本地文件 -> 建 blob/tree/commit -> 移动 ref"，
完全可以用 API 完成，效果与 push 等价（父提交 + 非强推）。

用法：
    python scripts/publish_via_api.py --dir build/site-app --branch gh-pages \
        --message "..." [--extra <本地路径>:<仓库内路径> ...] [--dry-run]
    python scripts/publish_via_api.py --dir build/source-snapshot --branch lastest \
        --message "source snapshot" [--root-reset]
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import subprocess
import sys
from pathlib import Path

REPO = "Strinova-xinghui/missile-envelope"


def gh(path: str, *, method: str = "GET", payload=None) -> dict:
    cmd = ["gh", "api", "-X", method, path]
    if payload is not None:
        cmd += ["--input", "-"]
        proc = subprocess.run(cmd, input=json.dumps(payload, ensure_ascii=False),
                              capture_output=True, text=True, encoding="utf-8")
    else:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    if proc.returncode != 0:
        raise SystemExit("gh api %s %s 失败：%s" % (method, path, proc.stderr[-600:]))
    return json.loads(proc.stdout or "{}")


def blob_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\x00" % len(data) + data).hexdigest()


def put_blob(data: bytes) -> str:
    got = gh("repos/%s/git/blobs" % REPO, method="POST", payload={
        "content": base64.b64encode(data).decode("ascii"), "encoding": "base64"})
    return got["sha"]


def publish(files: dict, branch: str, message: str, *, dry_run: bool = False,
            root_reset: bool = False) -> dict:
    """files: {仓库内相对路径: 本地 Path}。返回台账。"""
    ref = gh("repos/%s/git/ref/heads/%s" % (REPO, branch))
    parent = ref["object"]["sha"]
    base = gh("repos/%s/git/commits/%s" % (REPO, parent))
    entries, uploaded, reused = [], 0, 0
    for rel, path in sorted(files.items()):
        data = Path(path).read_bytes()
        sha = blob_sha(data)
        existing = {e["sha"] for e in gh("repos/%s/git/trees/%s?recursive=1"
                                         % (REPO, base["tree"]["sha"])).get("tree", [])
                    if e.get("type") == "blob"}
        # 一次取整棵树，逐文件比对 blob sha：没变的不重传
        existed = sha in existing
        if not existed:
            if dry_run:
                uploaded += 1
                sha = "DRY" + sha[:8]
            else:
                sha = put_blob(data)
                uploaded += 1
        else:
            reused += 1
        entries.append({"path": rel, "mode": "100644", "type": "blob", "sha": sha})
    if dry_run:
        return {"branch": branch, "parent": parent, "files": len(entries),
                "would_upload": uploaded, "reused": reused, "dry_run": True}
    tree = gh("repos/%s/git/trees" % REPO, method="POST", payload={
        "tree": entries, "base_tree": None if root_reset else base["tree"]["sha"]})
    commit = gh("repos/%s/git/commits" % REPO, method="POST", payload={
        "message": message, "tree": tree["sha"], "parents": [parent]})
    gh("repos/%s/git/refs/heads/%s" % (REPO, branch), method="PATCH",
       payload={"sha": commit["sha"], "force": False})
    return {"branch": branch, "parent": parent, "commit": commit["sha"],
            "files": len(entries), "uploaded": uploaded, "reused": reused}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="用 Git Data API 发布目录树到分支")
    ap.add_argument("--dir", required=True)
    ap.add_argument("--branch", required=True)
    ap.add_argument("--message", required=True)
    ap.add_argument("--extra", action="append", default=[],
                    help="本地文件:仓库内路径（可多次）")
    ap.add_argument("--reset", action="store_true", help="不带 base_tree（整树替换）")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    root = Path(args.dir)
    if not root.is_dir():
        raise SystemExit("目录不存在：%s" % root)
    files = {p.relative_to(root).as_posix(): p for p in root.rglob("*") if p.is_file()}
    for spec in args.extra:
        local, _, rel = spec.partition(":")
        if not rel:
            raise SystemExit("--extra 要写成 本地文件:仓库内路径")
        files[rel] = Path(local)
    out = publish(files, args.branch, args.message, dry_run=args.dry_run, root_reset=args.reset)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
