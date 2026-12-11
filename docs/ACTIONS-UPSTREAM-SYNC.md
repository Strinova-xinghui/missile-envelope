# 上游更新后自动用求解器重算（GitHub Actions）—— 可行性评估（2026-12-05）

> 用户问题：另一种数据同步方式 —— **action 在上游仓库更新后自动用求解器解算机动包线、新的三要素等**，是否可行？
> 结论：**可行**，而且这个仓库的结构正好适合（求解器在仓、数据在外部、产物只含派生数值）。
> 关键约束只有三条：**别把游戏数据提交进仓、跑得完（6 h 上限）、失败要响**。

## 1. 要自动重算什么（现状与成本）

| 产物 | 入口 | 本机实测 | 依赖 |
| --- | --- | --- | --- |
| 三要素目录（ΔV/β/γ/ginv，`results/missile_catalog.json`） | `python -m missile_sim --catalog --version <tag>` | 2~8 s（168 枚） | 每枚 blkx（注册后内存里） |
| 型号显示名（`configs/weapon_display_names.json`） | `scripts/build_display_names.py` | 秒级 | 上游 `lang/units_weaponry.csv` |
| 机动性能（`results/maneuver_envelope.json`，109 型 × 3 块图） | `maneuver.write_json()` | **380 s**（fast 档、8 核；109 型 × 45 个采样点 + 1100 条轨迹） | 目录 + 每枚 blkx |
| 图1/图2 制品 | `scripts/refresh_products.py` | ≈45 s（24 + 20） | 目录 + 内核 |
| 静态站 | `scripts/build_static_site.py --app --out build/site-app` | 秒级（拷图 + 生成 JSON） | 上面全部 |
| 自检 | `python tests/run_tests.py` | ≈400 s（839 项） | 全部 |

⇒ 一次完整刷新在**本机 8 核**约 **14 分钟**；GitHub 免费 runner 是 **2 核 / 7 GB**，
按最坏 3 倍估 **≈ 25~40 分钟**，离 6 h 上限很远。

**快速档在 Linux 上可用**：内核 `wt_missile.py:2172` 的 `_cf_build_command()` 在非 Windows 上
只用 `CC` 或 `cc`（ubuntu-latest 自带 gcc），编译产物缓存在
`~/.cache/wt-missile/compiled-fast/<hash>.so`（可用 `WT_MISSILE_FAST_CACHE` 改路径）——
Actions 里把 `~/.cache/wt-missile` 加进 `actions/cache` 就能免掉每次重编译。

## 2. 数据从哪来（不提交游戏数据）

三条路，推荐第 3 条：

| 方案 | 代价 | 问题 |
| --- | --- | --- |
| `git clone` Datamine（全历史） | 仓很大（GB 级） | Actions 上拉几分钟；且没必要 |
| `git clone --filter=blob:none --sparse` + 取 `rocketguns/` | 中 | 需要 git 对象协商；本机实测 partial clone 取 blob 很慢/易超时 |
| **按候选清单直接 `raw.githubusercontent.com` 拉 blkx**（推荐） | **173 个文件 × ~29 KB ≈ 5 MB** | 只读、只需 names；与站上现拉同一口径（⚠ 2026-12-06 站点现拉已退役，见 `STATIC-LAYER-REALTIME.md` §7.9；这条只剩 Actions 自己用） |

清单本身已经是"默认放行 AAM + 黑名单"的产物（`configs/aam_candidates.json`），
所以 workflow 只需要：读清单 → 按 `raw_base + dir + native + .blkx` 下到
`$RUNNER_TEMP/gamedata/weapons/rocketguns/` → `upstream.register_datamine_dir(..., aam_only=True)`。
**全程不 `git add` 任何 blkx**；产物只有派生数值（与本仓红线一致）。

## 3. 触发方式

| 方式 | 可行性 |
| --- | --- |
| 上游 push 事件（`repository_dispatch`） | ❌ 上游仓库不是我们的，不能装 webhook |
| `schedule`（cron）+ 版本探针 | ✅ **推荐**：每天/每 6 h 跑一次，先 `GET /master/version`（10 B、0.36 s，实测），与仓里记录的版本相同就早退 |
| 手动 `workflow_dispatch` | ✅ 必须有（调试与"立刻刷新"） |

⚠ cron 只跑**默认分支**上的 workflow；仓库当前默认分支是 `main`（gh-pages 只是发布分支），
所以 workflow 文件要落在默认分支上才会被调度。

## 4. 草稿 workflow（复制到 `.github/workflows/refresh.yml` 即生效）

```yaml
name: refresh-derived
on:
  schedule: [{cron: "17 3 * * *"}]      # 每天 03:17 UTC（本机 +8）
  workflow_dispatch:
permissions:
  contents: write                        # 推 gh-pages
concurrency: {group: refresh, cancel-in-progress: true}

jobs:
  refresh:
    runs-on: ubuntu-latest
    timeout-minutes: 120
    env:
      PYTHONUTF8: "1"
      WT_MISSILE_FAST_CACHE: ${{ github.workspace }}/.cache/wt-missile
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: {python-version: "3.14"}
      - uses: actions/cache@v4
        with:
          path: |
            .cache/wt-missile
            results/cache
          key: kernel-${{ hashFiles('vendor/wt-missile/wt_missile.py') }}

      - name: 上游版本探针（10 B）
        id: probe
        run: |
          v=$(curl -fsS --max-time 30 https://raw.githubusercontent.com/gszabi99/War-Thunder-Datamine/master/version)
          echo "version=$v" >> "$GITHUB_OUTPUT"
          test -n "$v"

      - name: 取候选清单里的 blkx（≈5 MB，不提交）
        run: |
          python - <<'PY'
          import json, os, urllib.request
          from pathlib import Path
          rec = json.load(open("configs/aam_candidates.json", encoding="utf-8"))
          root = Path(os.environ["RUNNER_TEMP"]) / "dm" / rec["source"]["dir"]
          root.mkdir(parents=True, exist_ok=True)
          for row in rec["candidates"]:
              url = rec["source"]["raw_base"] + rec["source"]["dir"] + "/" + row["native"] + ".blkx"
              urllib.request.urlretrieve(url, root / (row["native"] + ".blkx"))
          print("fetched", len(rec["candidates"]))
          PY

      - name: 注册 + 三要素目录 + 机动性能
        run: |
          python -c "import sys; sys.path.insert(0,'src'); from missile_sim import upstream, catalog, maneuver; from pathlib import Path; import os; v='${{ steps.probe.outputs.version }}'; upstream.register_datamine_dir(Path(os.environ['RUNNER_TEMP'])/'dm', v, aam_only=True); catalog.write_json(version=v); maneuver.write_json(version=v, tier='fast')"

      - name: 自检（可选，但失败必须让 job 红）
        run: python tests/run_tests.py

      - name: 重出站点并推 gh-pages
        run: |
          python scripts/build_static_site.py --app --out build/site-app
          git config user.name  "github-actions[bot]"
          git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
          cd build/site-app
          git init -q && git checkout -q -b gh-pages
          git add -A && git commit -q -m "auto: 上游 ${{ steps.probe.outputs.version }} 重算"
          git push -f "https://x-access-token:${{ secrets.GITHUB_TOKEN }}@github.com/${{ github.repository }}.git" gh-pages
```

⚠ 上面最后一步是**草稿**：正式落地时应当
(1) 复用现有的 `E:\导弹包线图-ghpages` 那套"发布字节 = 构建字节"的核对；
(2) 推之前先跑 `build_aam_candidates.py --check`，清单过期就先重生成（否则新弹永远不进清单）；
(3) 把 `generated_utc` / 上游 version / 内核 sha 写进产物（现在已经有 `generated_from` 与 `solver` 块）。

## 5. 成本与风险

| 项 | 结论 |
| --- | --- |
| 费用 | 公开仓 **0 元**（标准 runner 对公开仓免费，额度不封顶） |
| 时长 | 25~40 min/次（2 核估），远低于 6 h 上限 |
| 数据合规 | blkx 只下到 `$RUNNER_TEMP`，**不进 git、不进 artifact**；产物只含派生数值 |
| 上游 schema 漂移 | **最大风险**。本轮已经撞过一次（2.62 把 `radarSeeker.active` 换成 `semiActive`）=>
  判据要能红（不要在"算出来全 0 枚 ARH"的时候还发布）。建议把 `-k aam -k derive` 设成**硬门禁** |
| 上游挂掉 / 限流 | 下载失败 ⇒ job 红，不发布；重试 3 次即可。不要静默用旧清单 |
| 动力学版本 | 内核在仓里（pin 住），数据用版本标签；产物里记 `data_version` + `timing_basis` |
| 数值确定性 | 同一内核 + 同一数据 ⇒ 数值逐位可复现；只有 `generated_utc` 会变（已有先例） |
| 机动包线 380 s 的来源 | 109 型 × 45 个采样 + 1100 条轨迹；若机动包线改成**准稳态理论**（见 `MANEUVER-THEORY-VS-MEASURED.md`），这一项会从 380 s 降到**秒级**，Actions 方案立刻变轻 |

## 6. 建议的落地顺序

1. **先做"数据层"**：workflow 只跑 `catalog + maneuver + 自检`，产物落到 `data-upstream` 分支
   （不碰 gh-pages），先跑一周看稳定性；
2. **再挂发布**：`data-upstream` 校验通过后再更新 `gh-pages`（两段式，发布失败不会污染线上）；
3. **可选加速**：机动包线换准稳态理论后，这项从 380 s 变秒级，workflow 主要成本只剩自检。
