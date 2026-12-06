# -*- coding: utf-8 -*-
"""把云端刷新接通：检查前置 -> 把 workflow 放到 gh-pages -> 手动跑一次。

为什么单独一条命令：放 .github/workflows/* 需要 token 有 **workflow** scope（否则推被拒、
Git Data API 的 POST /git/trees 会回 404）。而 gh auth refresh -s workflow 是浏览器动作，只能人来做。
所以这里把"人做完之后要跑的东西"合成一条：

    python scripts/enable_cloud_refresh.py --check     # 只检查，告诉你还差什么
    python scripts/enable_cloud_refresh.py             # 放 workflow + 触发一次 run
    python scripts/enable_cloud_refresh.py --no-dispatch

⚠ 只改 gh-pages 的 .github/workflows/refresh-upstream.yml，不动站点文件（发布时该目录也会被保留）。
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import publish_via_api as pub  # noqa: E402

REPO = pub.REPO
WORKFLOW_REL = ".github/workflows/refresh-upstream.yml"
LOCAL_WORKFLOW = ROOT / WORKFLOW_REL
SOURCE_BRANCH = "lastest"
SITE_BRANCH = "gh-pages"


def gh(*args: str) -> str:
    proc = subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8")
    if proc.returncode != 0:
        raise SystemExit("gh %s 失败：%s" % (" ".join(args), proc.stderr[-500:]))
    return proc.stdout


def scopes() -> set:
    out = gh("auth", "status")
    for line in out.splitlines():
        if "Token scopes" in line:
            raw = line.split(":", 1)[1]
            return {s.strip().strip("'") for s in raw.split(",") if s.strip()}
    return set()


def branch_head(branch: str) -> str:
    return gh("api", "repos/%s/git/ref/heads/%s" % (REPO, branch), "-q", ".object.sha").strip()


def lastest_has_source() -> bool:
    """快照分支里有没有本轮的刷新脚本（没有就说明源码快照还没更新）。"""
    try:
        out = gh("api", "repos/%s/contents/scripts/refresh_from_upstream.py?ref=%s"
                 % (REPO, SOURCE_BRANCH), "-q", ".sha")
        return bool(out.strip())
    except SystemExit:
        return False


def site_has_workflow() -> bool:
    try:
        gh("api", "repos/%s/contents/%s?ref=%s" % (REPO, WORKFLOW_REL, SITE_BRANCH), "-q", ".sha")
        return True
    except SystemExit:
        return False


def check() -> int:
    have = scopes()
    ok = True
    rows = [
        ("token 有 workflow scope（放 .github/workflows 的前提）", "workflow" in have,
         "gh auth refresh -s workflow"),
        ("lastest 上有 refresh_from_upstream.py（源码快照已更新）", lastest_has_source(),
         "python scripts/publish_via_api.py --dir build/snapshot2 --branch lastest --message ... --reset"),
        ("gh-pages 上已有 workflow 文件", site_has_workflow(), "跑本脚本（不带 --check）"),
    ]
    for name, good, todo in rows:
        print(("  OK  " if good else "  x   ") + name + ("" if good else "  -> " + todo))
        ok = ok and good
    print()
    print("gh-pages head: %s" % branch_head(SITE_BRANCH)[:10])
    print("lastest head: %s" % branch_head(SOURCE_BRANCH)[:10])
    if ok:
        print("都齐了：可以 gh workflow run refresh-upstream.yml --ref gh-pages（或跑本脚本触发）。")
    else:
        print("还差上面打 x 的项 —— 先做掉再跑本脚本。")
    return 0 if ok else 2


def enable(*, dispatch: bool = True) -> int:
    have = scopes()
    if "workflow" not in have:
        raise SystemExit("token 还缺 workflow scope：先跑 gh auth refresh -s workflow（浏览器一步）\n  当前 scopes: %r" % sorted(have))
    if not LOCAL_WORKFLOW.is_file():
        raise SystemExit("本地没有 %s" % LOCAL_WORKFLOW)
    out = pub.publish({WORKFLOW_REL: LOCAL_WORKFLOW}, SITE_BRANCH,
                      "启用云端刷新：Actions workflow（数据缺席可 import + 上游快照在 runner 内）")
    print("已放上 gh-pages：parent %s -> %s" % (out["parent"][:10], out["commit"][:10]))
    if not dispatch:
        print("（--no-dispatch：没有触发 run）")
        return 0
    gh("workflow", "run", "refresh-upstream.yml", "--ref", SITE_BRANCH)
    print("已触发 refresh-upstream（workflow_dispatch）")
    runs = json.loads(gh("run", "list", "--workflow", "refresh-upstream.yml",
                         "--limit", "1", "--json", "databaseId,url,status,conclusion"))
    if runs:
        r = runs[0]
        print("最近的 run：%s（%s）" % (r.get("url"), r.get("status")))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="接通云端刷新（workflow 上 gh-pages + 触发一次）")
    ap.add_argument("--check", action="store_true", help="只检查前置")
    ap.add_argument("--no-dispatch", action="store_true", help="放上 workflow 但不触发 run")
    args = ap.parse_args(argv)
    return check() if args.check else enable(dispatch=not args.no_dispatch)


if __name__ == "__main__":
    raise SystemExit(main())