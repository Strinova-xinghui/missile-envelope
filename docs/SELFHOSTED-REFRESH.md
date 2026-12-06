# 自托管刷新：上游一更新，本机重算并发布（2026-12-05 用户口径）

> 用户原话：「同意，线上静态站自托管，分发的内核版现场本地拉」。
> 本文落地的是**前半句**（线上站由本机自托管刷新）；后半句（分发包现场从本地 Datamine 拉数据）
> 的现状与缺口在 §7，那里有一个必须先解决的内核 import 约束。

## 0. 一句话

**算在本机（有 Datamine 检出），发布到本机/自建机的 web 根；线上只拿到派生数值。**
两条命令，一条算、一条算+建+发：

    python scripts/refresh_from_upstream.py             # 只算：候选清单 + 三要素 + 机动性能
    python scripts/refresh_site.py --deploy-to <web根>  # 算 + 建 lite 站 + 镜像发布（逐字节核对）

## 0.5 两种运行位置：本机自托管 / 云端 Actions（2026-12-05）

| | 本机自托管 | **GitHub Actions（托管 runner）** |
| --- | --- | --- |
| 谁算 | 有 Datamine 检出的那台机器 | ubuntu-latest（2 核，公开仓免费） |
| 数据 | 本机 checkout，零拷贝 | runner 临时目录里浅克隆 + sparse；**不进仓库、不进产物** |
| 前置 | 无（现成可用） | ① 源码要有干净快照分支；② 内核要能"数据缺席 import"（本轮已改） |
| 触发 | Windows 计划任务 / self-hosted runner | `schedule` + `workflow_dispatch`（10 B 版本探针，没变就早退） |
| 需要这台机器在线 | 是 | **否** |

云端那条的 workflow 已经写好：`.github/workflows/refresh-upstream.yml`。它做的事与 §1 完全一样
（同一批脚本），只是"数据从哪来"换成 runner 内的浅克隆：

    git clone --depth 1 --filter=blob:none --sparse --branch <version> <datamine>
    git sparse-checkout set aces.vromfs.bin_u/gamedata/weapons/rocketguns lang.vromfs.bin_u/lang
    python scripts/refresh_from_upstream.py --datamine "$RUNNER_TEMP/dm" --ref <version> --force
    python tests/run_tests.py -k aam -k kernel_data        # 硬门禁：失败就不发布
    python scripts/refresh_site.py --skip-refresh --deploy-to "$GITHUB_WORKSPACE/gh"
    cd gh && git add -A && git commit && git push origin gh-pages

### 0.5.1 为了能在云端跑，本轮改了什么

| 改动 | 原因 |
| --- | --- |
| **内核数据缺席可 import** | 以前 import 期就 `read_bytes()` `inputs/.../presets.json` ⇒ 云端连 `import wt_missile` 都过不去。现在读不到就 `PRESETS={}`、`INPUTS_ABSENT=True`，未登记版本报 `Unsupported missile …`（明确），登记过的上游版本照常算。判据 `tests/test_kernel_data_absent.py`（3 项，子进程 + 无 `inputs/` 的临时目录） |
| 内核 SHA 同步 | 按 `vendor/wt-missile/VENDOR.md` 协议更新 `SOLVER_SHA256` 与 VENDOR 表；快档 C 内核源码没动，编译缓存不失效 |
| `refresh_site.sync_tree` 保留 `.github/` | workflow 与站点同住 gh-pages，发布时把它删掉 = 把自动刷新自己关掉 |
| workflow 本身 | `.github/workflows/refresh-upstream.yml` |

### 0.5.2 还剩两个前提（都不是代码问题）

1. **源码要有干净快照分支。** 本仓已有 `lastest`（orphan 提交、树里没有 `vendor/wt-missile/inputs`），
   更新它用 `scripts/publish_github.ps1`（Route A，含出站闸门）。workflow 里 `SOURCE_REF: lastest` 就是取它。
2. **cron 只跑默认分支上的 workflow。** 本仓默认分支是 `gh-pages`（发布分支），所以这份 workflow
   要放在 **gh-pages 的 `.github/workflows/`** 下（发布时会保留），源码靠 `checkout ref: lastest` 取。
   * 若不想这么做，就把默认分支改成 `lastest`（Settings → Branches），workflow 放源码分支即可。
   * 只想手动跑：不需要 cron，`workflow_dispatch` 就够了 —— 但前提 1 仍然要满足。

⚠ 首次启用建议先 `workflow_dispatch` 手动跑一次，看三个数对不对（`三要素：N 型 / 机动：M 型 + K 轨迹`），
再开 cron。失败时 job 是红的、站点保持上一版（发布是最后一步）。


### 0.5.3 启用时撞到的两个**操作**坑（2026-12-05 实测）

| 坑 | 现象 | 处理 |
| --- | --- | --- |
| **token 没有 `workflow` scope** | 推 `.github/workflows/*` 被拒；走 Git Data API 时 `POST /git/trees` 含该路径直接回 **404 Not Found**（不是 403 —— 很容易误判成"仓库/父提交不存在"） | `gh auth refresh -s workflow`（浏览器一步）后重推；或在 GitHub 网页里上传该文件。判据：`gh auth status` 的 scopes 里要有 `workflow` |
| **本机 git 通道时通时断** | `git push` 反复 `Failed to connect github.com:443`，但 `api.github.com` / `codeload` 一直 200 | 发布脚本自带重试；另备 `scripts/publish_via_api.py`（Git Data API：blob -> tree -> commit -> 移 ref，不依赖 git push，效果等价于非强推） |

⚠ 这两条只影响"把 workflow 文件放上 GitHub"这一步；**站点发布**（gh-pages）不受 `workflow` scope 限制，
本轮已把 2.62 的产物推上去并逐字节核对通过。


### 0.5.4 首次云端真跑挖出的三个"数据版本"缺陷（已修）

第一次 `workflow_dispatch --force` 在"算"这步报 `Unsupported missile us_aim_120a in 2.59.0.28`，
顺着挖出三个本机看不出来的同族缺陷（详见 `NOTES.md` §61）：进程池子任务没带数据版本、
scene 的 `version` 写成内核自报版本（**机动产物其实一直用 2.59 的 blk 在算**）、类也没按数据版本造。
修完后机动产物按 2.62 重算并重发布；判据 `test_track_workers_carry_the_data_version` /
`test_track_pool_registers_the_version_in_each_worker` / `test_scenes_carry_the_data_version`。
教训：**凡是"默认版本"能悄悄兜底的地方，都要配一条"数据缺席"的判据**。

## 1. 分工与边界

    E:\WT\War-Thunder-Datamine（git 检出，partial clone）
        │  git show <ref>:...（只读；不复制任何 blk 进仓库）
        ▼
    refresh_from_upstream.py   登记（内存）→ 候选清单 / 三要素目录 / 机动性能
        │  只写 results/*.json 与 configs/aam_candidates.json
        ▼
    refresh_site.py            sitebuild.build_static_app → build/site-app → sync_tree
        │  出站闸门：见到 .blk/.blkx/.vromfs/inputs/ 直接失败
        ▼
    <deploy-to>/（Caddy / nginx 的 web 根，或 rsync 到自建机）

三条纪律：

| 纪律 | 怎么保证 |
| --- | --- |
| 不联网（本机算） | 只读 git 对象；partial clone 缺 blob 时会让 git 自己去取（失败就红） |
| 不发布游戏数据 | `refresh_site.check_no_game_data()`：发布前逐文件扫后缀与路径，命中即 `PublishError` |
| 失败不发布 | 算失败 / 建失败 / 拷后核对不一致 ⇒ 非零退出，目标目录不动（`sync_tree` 先落 `.staging` 再换位） |

## 2. `refresh_from_upstream.py`：算

| 步骤 | 说明 |
| --- | --- |
| 快照解析 | `--ref master` 走 **tag → origin/分支 → 本地分支**（本地 checkout 常年停在旧版本，顺序反了会静默用旧快照） |
| 状态门控 | `build/refresh-state.json` 记 `commit + version + 算过哪几步`；**快照相同且要求的每一步都算过**才早退 |
| 1) 候选清单 | AAM 判据默认放行 + `configs/aam_blacklist.json`；有算不出来的**拒写**并打印可粘贴的黑名单条目 |
| 1.5) 显示名 | 从快照的 `lang.vromfs.bin_u/lang/units_weaponry.csv` 重生成；取不到就**告警跳过**（页面回落 `native`） |
| 2) 登记 | `upstream.register_git_ref(..., aam_only=True)`，**只在内存**；不落任何 blk 字节 |
| 3) 三要素 | `catalog.write_json(version=...)` + `catalog.verify()`；按**这一版登记过的名字**枚举 |
| 4) 机动性能 | `maneuver.write_json(version=..., tier="fast")`（本机 8 核约 6~10 min，173 型 × 45 采样 + 1100 轨迹） |

用法：

    python scripts/refresh_from_upstream.py                    # 默认 master，算全部
    python scripts/refresh_from_upstream.py --no-maneuver      # 只算三要素（秒级）
    python scripts/refresh_from_upstream.py --ref 2.62.0.21    # 钉 tag（可复现）
    python scripts/refresh_from_upstream.py --force            # 忽略状态文件
    python scripts/refresh_from_upstream.py --check            # 只核对：状态/候选/目录 data_version 是否与快照一致
    python scripts/refresh_from_upstream.py --dry-run          # 只打印 ref/commit/version

## 3. `refresh_site.py`：算 + 建 + 发

    python scripts/refresh_site.py --deploy-to D:/www/missile-envelope
    python scripts/refresh_site.py --skip-refresh --deploy-to ...   # 只重建+发布
    python scripts/refresh_site.py --dry-run                        # 只算+建，不写目标目录
    python scripts/refresh_site.py --source-url https://github.com/<org>/<repo>  # 页脚源码入口（AGPL §13）

* 目标目录是**镜像**：构建里没有的文件会被删（不会残留上一版遗留页）；
* 拷贝后逐文件 sha256 核对，最后再全量核一遍；核对不过就红，线上是上一次的完整版本；
* `build/deployed.json` 记下每次发布每个文件的 sha256（审计用，不进站点）。

## 4. 定时（自托管机器上）

Windows 计划任务（每天 03:30，失败留日志）：

    schtasks /Create /TN "missile-envelope refresh" /SC DAILY /ST 03:30 ^
      /TR "cmd /c cd /d E:\导弹包线图 && set PYTHONUTF8=1&& set PYTHONPATH=src&& python scripts\refresh_site.py --deploy-to D:\www\missile-envelope >> logs\refresh.log 2>&1"

或者用 GitHub **self-hosted runner**（同一条命令放进 `.github/workflows/refresh.yml`，
`runs-on: [self-hosted, windows]`）：好处是失败能在 GitHub 上看到；注意 **cron 只跑默认分支上的
workflow**，而本仓默认分支现在是 `gh-pages`（发布分支）—— 要上 cron 得先把默认分支改成源码分支。

## 5. 上游 schema 漂移：2.62 的两次改名（本轮已折算）

| 2.59~2.61 | 2.62.0.21 | 处理 |
| --- | --- | --- |
| `guidance.guidanceAutopilot` | `guidance.selfHomingAutopilot` | `upstream._normalize()` 折回旧名（内核只认旧名，否则 `KeyError`） |
| `radarSeeker.active` | `radarSeeker.semiActive`（语义相反） | 折出 `active`（`semiActive=False ⇒ active=True`） |

**只改名字、不改数值**；旧数据一个字节都不动（幂等）。实测：2.62 的 PL-12 与 2.59 的轨迹**逐位相同**
（`t_end = 45.186109`、`v_impact = 615.456755`）；把折算出来的旧键删掉再跑 ⇒
`KeyError: 'guidanceAutopilot'`（反证：别名真的必需）。

判据：`tests/test_refresh_pipeline.py`（9 项）—— 状态门控、镜像发布、游戏数据闸门、两套改名折算、
机动产物如实写 `data_version`/`timing_basis`。

## 5.1 第一次真跑撞到的两个坑（都已修 + 有判据）

| 坑 | 现象 | 修法 |
| --- | --- | --- |
| **状态门控只比 commit** | 先 `--no-maneuver`（只记了 candidates/catalog），下一次完整跑被**跳过** ⇒ 机动性能永远停在旧版，日志还说"已是最新" | `covers_steps()`：门控带上"这次要求了哪几步"，且保存时**合并**旧步骤 |
| **一枚怪弹拖垮整份产物** | 2.62 的 AAM 集里有 X-4（没有 `guidanceAutopilot.reqAccelMax`）⇒ `maneuver.build()` 整份失败 | 单枚失败记进 `unmeasurable_missiles`（带内核原话），其余照常出曲线 |

## 6. 已知限制

* **显示名**：需要上游 `lang/units_weaponry.csv`。partial clone 缺这个 blob 且网络不可用时
  只能跳过（新弹在页面上显示 `cn_pl10` 这类 native 名）；`--no-names` 可显式跳过。
* **机动性能 380 s+**：173 型 × 45 采样 + 1100 条轨迹；想快就 `--no-maneuver`，
  或等"机动包线理论化"（见 `docs/MANEUVER-THEORY-VS-MEASURED.md`，理论化后这一项降到秒级）。
* **状态文件在 `build/`**（不进 git）：换机器/清目录会重算一次，代价就是一次重算。

## 7. 「分发的内核版现场本地拉」：现状与缺口（**待做**）

目标：免安装包**不带** $RUNNER 的游戏数据，运行时从**用户本机**的 Datamine 检出取数据并注册。

现状（三步里第 1 步就卡住）：

1. **内核 import 期就要数据**：`wt_missile.py:479-481` 读 `inputs/resources/2.59.0.28/presets.json`，
   并用 `manifest.json` 校验它的 sha；包内不带数据 ⇒ `import` 直接 `FileNotFoundError`。
2. `upstream.register_datamine_dir(dir, version, aam_only=True)` 已经能把本地检出**注册进内存**（现成）；
3. 目录/机动两条链路都支持 `version=` 透传（现成）。

要落地需要（按依赖顺序）：

| 步骤 | 改动 | 验收 |
| --- | --- | --- |
| a | ✅ **已完成（2026-12-05）** 内核 import 容错：读不到 `presets.json` 时 `PRESETS={}` / `PROFILES=()` / `INPUTS_ABSENT=True`，其余等 `register_version` | 本机（数据在位）行为**逐位不变**；无数据时 `import` 成功、未登记版本报 `Unsupported missile …`；判据 `tests/test_kernel_data_absent.py`（3 项） |
| b | 分发包组装开关：`make_dist.py --without-inputs` | 包内 `vendor/wt-missile/inputs` 为 0 字节；启动时提示"请指向本地 Datamine" |
| c | 运行时取数：`run_ui.py` / CLI 读 `WT_DATAMINE` 或询问路径 → `register_datamine_dir` → 用最新版本算 | 给一个真实路径就能出三要素 + 机动；不给则退回内置 2.59 数据（若带了）并明确提示 |

⚠ 步骤 a 改的是**内核**：按 `vendor/wt-missile/VENDOR.md` 必须同步 `SOLVER_SHA256` + 重建 fast 缓存，
并加一条"数据缺席也能跑"的判据。本轮**没做**，因为用户已把"机动包线理论化"排在后面，而 a/b/c 会同时改内核与分发包；
顺序建议：**先让自托管刷新稳定跑一周**，再做 a→b→c。
