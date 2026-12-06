# -*- coding: utf-8 -*-
"""薄壳 CLI：调用 `missile_sim.sitebuild` 生成纯静态图册（路径 A）。

逻辑放在 `src/missile_sim/sitebuild.py` 里，因为 `scripts/` **不随分发包**，
而那条判据（`tests/test_static_site.py`）必须在**包内自检**里也能跑。

    python scripts\\build_static_site.py
    python scripts\\build_static_site.py --out D:\\site --source-url https://github.com/<owner>/missile-sim
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from missile_sim import sitebuild  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="把成品图打成静态站：默认出**纯静态站**（零后端），--with-backend 才接线")
    ap.add_argument("--out", default=str(ROOT / "build" / "site"), help="输出目录（默认 build/site）")
    ap.add_argument("--app", action="store_true",
                    help="组装**静态托管版**（左栏只留弹池的页面 + catalog.json/notes.json，"
                         "可直接丢 GitHub Pages / Cloudflare）；默认只出图册")
    ap.add_argument("--source-url", default=None,
                    help="公开源码仓库地址；给了才会在页脚出现链接（不给就不写占位 URL）")
    # ---- 发布档位（2026-11-26 用户口径：纯静态站与完整站**长期并存**）
    ap.add_argument("--profile", choices=sorted(sitebuild.PROFILES),
                    default=sitebuild.DEFAULT_PROFILE,
                    help="发布档位：lite = 纯静态站（默认，零后端、无动态文案）；"
                         "full = 完整站（可带后端）。两版长期并存，不是过渡状态")
    ap.add_argument("--with-backend", action="store_true",
                    help="**显式**给完整站接后端（默认 0 后端）。必须同时给 --api-base；"
                         "等价于 --profile full --api-base <url>。服务器修好后用它")
    ap.add_argument("--api-base", default=None,
                    help="完整站的后端地址（http/https）；只有 --with-backend 或"
                         " --profile full 时才有意义")
    args = ap.parse_args(argv)
    # 档位归一：`--with-backend` 是最顺手的那条路，它直接决定档位，不许出现
    # 「要求了后端却还在 lite 档」这种自相矛盾的组合。
    profile = args.profile
    if args.with_backend:
        profile = "full"
        if not args.api_base:
            print("[拒绝出站] --with-backend 必须同时给 --api-base <http(s)://…>")
            return 2
    if args.api_base and profile != "full":
        print(f"[拒绝出站] profile={profile} 是纯静态站，不接受 --api-base；"
              "要带后端请加 --with-backend（或 --profile full）")
        return 2
    out = Path(args.out) if not args.app else Path(args.out)
    try:
        res = (sitebuild.build_static_app(out, source_url=args.source_url, root=ROOT,
                                          profile=profile, api_base=args.api_base)
               if args.app else sitebuild.build(out, source_url=args.source_url, root=ROOT))
    except sitebuild.GateError as exc:
        print(f"[拒绝出站] {exc}")
        return 2
    total = sum(p.stat().st_size for p in res["written"])
    kind = "静态托管版" if args.app else "静态图册"
    print(f"{kind}：{out.resolve()}")
    for p in res["written"]:
        print(f"  {p.stat().st_size:>9,} B  {p.name}")
    print(f"共 {len(res['written'])} 个文件 · {total / 1024:.0f} KB")
    if args.app:
        # 档位与后端状态**必须打出来**：这是"这一版能不能带后端"的唯一证据。
        be = res.get("backend") or {}
        print(f"  档位：{res.get('profile')}"
              + ("（纯静态站：零后端，"
                 "等时线/等时面/任意工况轨迹给降级提示）" if res.get("profile") == "lite"
                 else "（完整站）" + (f"，后端 {be.get('api_base')}" if be.get("api_base")
                                      else "，未接后端")))
        pay = res["payload"]
        print(f"  目录：{pay['computable']}/{pay['count']} 可算、不可算 {len(pay['unsupported'])} 条"
              f"；图注 fig1 {len(res['notes']['fig1'])} 条 / fig2 {len(res['notes']['fig2'])} 条")
        if res.get("profile") == "lite":
            print("  发布：整个目录丢 GitHub Pages 或 Cloudflare Pages 即可（页面零 /api、零后端）")
        else:
            print("  发布：完整站 —— 只有本机 / 内网起服务时 backend.js 才有用；"
                  "裸丢静态托管会让页面反复重试后回落静态图")
    if not args.source_url:
        print("（未给 --source-url，页面里没有源码链接）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
