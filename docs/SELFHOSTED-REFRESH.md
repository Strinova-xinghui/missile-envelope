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

## 8. 定时触发可靠性：配置没写错，是 GitHub `schedule` 抽稀；提高 cron 密度（2026-12-10）

**现象**（用户）：上游拆包发版后，站点「几乎没有在一小时内更新」，常常拖到快一天。

**配置核查（结论：没有低级错误）**：

| 检查项 | 结果 |
| --- | --- |
| YAML 解析 | `on: {schedule: [{cron: "17 * * * *"}], workflow_dispatch: …}`，合法 |
| workflow 状态 | `active`，`.github/workflows/refresh-upstream.yml` 在**默认分支** `gh-pages` 上 |
| 定时跑是否被取消 | 没有取消记录（不是 `concurrency` 抢锁） |
| 仓库 | 公开、非 fork、未归档，Actions 未禁用 |
| 时区 | cron 一律 UTC，`:17` 就是每小时第 17 分（不是本地时间） |

**实测运行历史**：2026-12-06 07:19 UTC 起 `17 * * * *`，到 12-09 06:44 UTC（71 小时）
只跑了 **6 次**，间隔 6.2 / 9.0 / 14.5 / 9.3 / 13.2 小时。对上游发版：

| 上游 tag | 上游发版 | 我们更新 | 延迟 |
| --- | --- | --- | --- |
| 2.62.0.25 | 12-07 15:52 UTC | 12-07 22:59 UTC | **7.1 h** |
| 2.62.0.27 | 12-08 09:59 UTC | 12-08 21:27 UTC | **11.5 h** |

期间 GitHub 状态页只有一次 Actions/Pages 事故（12-07 19:29–20:09 UTC，critical），
只覆盖了 14.5 小时那段空档的一小部分，解释不了其余 6~13 小时的缺口。
⇒ **GitHub 的 `schedule` 对个人公开仓是 best-effort**：按小时排的事件会被延迟或跳过，
官方只承诺"可能延迟"，没有 SLA。

**在 GitHub 内部能做的简单补救（已做）**：同一小时内排 **6 个槽**——

```yaml
- cron: "7,17,27,37,47,57 * * * *"
```

* 版本没变时每次只是早退（约 20~60 s），公开仓 Actions 分钟**不计费**；
* 多了 6 倍命中机会；不保证整点，但把"至少每小时试一次"的概率拉高；
* 不做任何外部基础设施（用户 2026-12-10 口径：外部调度方案算了）——VM/Cloudflare 探针都已撤销。

如果之后仍然长期 6 小时以上才更新，那就只剩**GitHub 之外**的调度器（自建或免费 cron），
按用户口径不再考虑。

## 9. 版本档案：把计算结果按版本存成 git 历史（2026-12-11）

用户口径（2026-12-10）：「把缓存转正作为版本历史，所有计算结果都能按版本保留；
版本号非最新时标签加版本号；解除同名弹限制以便跨版本对比」。

**存储**（P2.1，2026-12-17 起按用户口径「没变化的版本也没必要存档」）：`gh-pages/versions/<tag>/` 只为**内容真的变过**的版本建目录；内容相同的后续上游 tag 不建目录，只在 `versions/index.json` 的 `aliases` 里记成 canonical tag 的别名（canonical = 该内容最早出现的那个 tag）。下面表格描述的是每个 canonical 目录里的三个文件：

| 文件 | 内容 | 体积（实测） |
| --- | --- | --- |
| `catalog.json` | 三要素目录 compact | ~70 KB |
| `maneuver.json` | 机动包线 + 沙盒轨迹 compact | 3.4~3.9 MB |
| `meta.json` | tag/日期/计数/两个文件的 sha256 | ~0.4 KB |
| `versions/index.json` | 全部版本一行摘要（前端下拉用） | 每版 ~120 B |

**容量**：GitHub 仓库建议 <1 GB、强烈建议 <5 GB；Pages 站点 1 GB。按 ~4 MB/版本（明文）、
git 压缩后 ~1 MB/版本：Pages 1 GB ≈ **250 个版本**（上游约 2 版/周 ⇒ 约 2 年），
仓库 5 GB 上限远未触及。

**发布路径**（`refresh-upstream.yml`）：

1. 算完 + 硬门禁通过后，先 `scripts/archive_version.py --tag <ver> --out gh/versions/<ver>`
   （幂等：sha 相同写 `kept`；tag 与产物 `data_version` 不一致直接拒绝）；
2. 再 `refresh_site.py --deploy-to gh` 建站镜像——`KEEP_TOP` 已含 `versions`，
   同步不会删历史版本；
3. 一次 commit 同时带站点与版本目录。

**回填**：`backfill-versions.yml`（workflow_dispatch，输入逗号分隔的 tags）——
逐 tag：sparse 取上游快照 → `refresh_from_upstream --ref <tag> --force` → 归档；
**只提交 `versions/`**，不碰站点页面。已回填 2.62.0.33 / 2.62.0.25 / 2.61.0.65，
其后回填 2.58.0.35 / 2.56.0.46 / 2.55.1.121。

**前端（P2，已完成 2026-12-16）**：实现落在 `versionstore.js`（加载器 + 按实例配色）与 `app.js`（弹窗/实例化）。
- 构建期内嵌**版本索引**：`build_static_app()` 生成 `versions.js`（`window.__VERSIONS__ = …`）与 `versions.json`，
  内容只有 `versions/index.json` 的摘要（约 120 B/版；发布当时线上 10 版约 1.8 KB，是前端下拉与「最新 = 第一条」的唯一来源）；版本数据本身
  （`catalog.json` / `maneuver.json`）**不内嵌**。主工作流用
  `refresh_site.py --skip-refresh --deploy-to gh --versions-index gh/versions/index.json` 把刚归档的索引烙进页面；
  没有归档目录的本地构建/测试内嵌一份空索引（页面照常、无历史版本可选）。
- **入口**：左栏「已选导弹」每张卡片右侧的 ⓘ 变成按钮 → 「导弹信息」模态（标题、弹名、「数据版本」区块 + 说明、
  下拉、当前版本提示、底部「取消」「保存」）。下拉 = 「本地数据（当前站内版本）」+ 归档 tags（倒序）；
  最新 tag 注明「最新，站内当前」；某个已加载的 tag 里没有这枚弹的选项**置灰并注明（该版本没有这枚弹）**，
  保存时按钮禁用并拒绝（改选别的版本才可保存）。
- **命名**：本地数据与最新 tag（= `versions/index.json` 第一条，当前 2.63.0.5）显示原名；只有**非最新**归档版本
  追加 ` (tag)`，如 `PL-12 (2.58.0.35)`；同一 key 的本地实例与最新实例可同时存在、都显示原名，靠颜色与悬停
  title（「归档版本 tag」）区分。
- **实例化**：`POOL.sel` 从 key 字符串数组改为 `{key, tag}` 对象数组（`tag=null` = 本地数据）。
  `localStorage["missile-sim:pool"]` **仍写字符串数组**：本地实例 = 裸 key，历史实例 = `key@:tag`（tag 以数字开头）
  或 `key@tag`；旧存档（裸 key 数组）读入自动变成本地实例。
  基准弹 `localStorage["missile-sim:standard"]` 存**实例 id**（本地 = 裸 key；历史 = `key@tag`）；旧值裸 key
  仍解析到本地实例。基准下拉列出已选实例，机动三图的绿标与远射两图都按实例判定。同名不同 tag 是不同实例
  （跨版本对比）；同 key 同 tag 不重复（弹窗保存到已存在的目标版本时原位合并）。
- **取数**：`versionstore.js` 是全站唯一允许出现 `fetch(` 的文件（且只有一处）：只请求同源的相对路径
  `./versions/<tag>/catalog.json` 与 `./versions/<tag>/maneuver.json`，tag 先过白名单正则与索引校验；
  每个版本的内存缓存共享一个 Promise（并发/重复选同一版本只发一轮）。只有用户真的保存了某个归档版本才加载它；
  首屏与纯本地选择零请求（行为判据见 `tests/test_version_select.py` 的 node 探针）。
- **渲染**：远射两图（`figs2d.js`）与机动包线（`maneuver2d.js`）、机动沙盒（`maneuver3d.js`）收实例数组，
  按实例取各自版本的数据；图3（WebGL 三维）只画内嵌当前目录，收「本地/最新」实例的裸 key。配色改由
  `VERSIONSTORE.palette()` 按实例用黄金角旋转色相（基准实例用 base_color）；同 key 两个版本不再撞色。
- **加载中/失败**：左栏卡片下一行小字显示「数据版本 tag：加载中… / 已加载 / 加载失败，已回退本地数据（原因）」；
  机动页顶部 `#manver` 显示加载中/失败行；加载失败的实例**回退到本地数据**并在图上标注「（本地回退）」、
  tooltip 写明 HTTP 原因，顶部 `#msg` 给一行可读错误；再次打开弹窗保存同一版本 = 重试（清掉失败缓存重新加载）。
- **判据**：`sitebuild.network_problems()/check_release_network()` 取代「产物零 fetch(」：只有 `versionstore.js` 能
  fetch 且必须逐字同源前缀 `./versions/`；外链/协议相对 URL/第二个 fetch/XHR/去掉 tag 校验都必须红
  （`test_backend_injection.py` 与 `test_version_select.py` 各有反证）。渲染器仍零网络、零颜色字面量（原判据保留）。
  新增资产已登记：`sitebuild.APP_ASSETS` 与 `webui.WEB_STATIC_ASSETS` 均含 `versionstore.js`。
  P2 上线时（2026-12-16 17:38 那次 force 重算）线上归档已到 **10 版**：新算的 2.63.0.9 排第一（最新 = 它，显示原名），
  其后 2.63.0.5 / 2.62.0.35 / 2.62.0.34 / 2.62.0.33 / 2.62.0.25 / 2.61.0.65 / 2.58.0.35 / 2.56.0.46 / 2.55.1.121；
  页面内嵌的 `versions.js` 就是该次发布时 `gh/versions/index.json` 的摘要（10 行），且 `versions.js` / `versions.json` 已随 gh-pages 上线。


**P2.1（2026-12-17，用户反馈）：「只展示实际有变化的版本；没变化的版本也没必要存档」**
- 用户原话（截图里 `il_python_4` 的下拉列了全部 12 个 tag）：「以 python4 为例，这个文件根本没有这么频繁变化，应当只展示实际有变化的版本。同理没变化的版本也没必要存档」。
- **归档去重**（`scripts/archive_version.py`）：对每份产物算**内容指纹 sha256**（忽略每次重算都变的 `generated_utc`、`solver.data_version`，以及行内来源路径 `resource` 的 `upstream/<tag>/` 段；missiles / tracks 按 key 排序后比较，纯顺序变化不算）。
  - 指纹与已有版本相同 ⇒ **不建目录**，只在 `versions/index.json` 的 `aliases` 里记 `新 tag → canonical tag`（canonical = 该内容最早出现的 tag）。`latest_tag` 单独记最新见过的上游 tag。
  - 指纹不同 ⇒ 才写 `versions/<tag>/{catalog,maneuver,meta}.json`（同 tag 幂等：内容/元数据字节相同写 kept；`generated_utc` 沿用旧值，force 重算不产生无意义的字节变化）。
  - 旧管线已经存下的重复目录在下次归档时被识别成别名并用 `shutil.rmtree` 清掉（`meta.pruned`）；回填/强制重算走同一入口，顺序乱也不影响 canonical 选取（按版本号从旧到新）。
- **索引 schema 2**（`versions/index.json`，仍随页面 `versions.js`/`versions.json` 内嵌、不含版本数据本体）：
  - `latest_tag` = 最新见过的上游 tag（可能是某个 canonical 的别名）；`versions` = **只有内容真的变过的** canonical 版本行（倒序）；
  - `aliases` = `{上游 tag: canonical tag}`；`changes` = `{弹 key: [它实际有变化的 canonical tag…]}`（每次归档从全部 canonical 归档重算，包括首次出现的基线版本；**删除**不算可选的版本、不列；没变过的版本绝不出现）。
  - `sitebuild._versions_payload()` 校验并透传这三个字段（坏 tag / 非法结构在构建期 GateError）；`changes` 引用的 tag 必须落在 canonical `versions` 里。旧 schema 1 索引（只有 versions）仍然可读：前端退回「不限（列出全部 canonical）」。
- **前端**（`versionstore.js` / `app.js`）：
  - `V.canonTags()/aliases()/canonOf(tag)/changesOf(key)/latestUpstreamTag()`；`latestTag()` = 最新 TAG 对应的 canonical（显示名比较用它）。`displayName(base, tag)`：最新上游 tag、最新 canonical、它们的别名都显示原名，其它非最新 canonical 加 ` (tag)`。
  - 别名 tag 只能当「版本 id」看，不能加载：`load(别名)` 经 `canonOf` 落到 canonical 目录（例：旧存档的 `2.63.0.18` → 请求 `./versions/2.63.0.5/…`，缓存也共享）。`poolNorm` / `poolUnpack` 把旧 localStorage 里的别名规范到 canonical（旧存档不必清）；`status/desc/hasMissile/retry` 同样经 `canonKey`。
  - 弹窗下拉：`verOpen` 用 `V.changesOf(it.key)` = **只有这枚弹实际有变化的 canonical 版本**（按版本倒序），加「本地数据（当前站内版本）」；当前已选的 tag 即使在筛选之外也保留。说明行会写「共 N 个实际有变化的历史版本」。
  - 实例：`il_python_4` 只剩「本地数据」+「数据版本 2.62.0.33」；PL-12 → 2.58.0.35 / 2.56.0.46 / 2.55.1.121；MICA → 2.61.0.65 / 2.58.0.35 / 2.56.0.46 / 2.55.1.121；从基线到最新都没变的弹（只在最早 canonical 里出现）不再列任何「历史版本」。
- **判据**（`tests/test_version_select.py` 新增 5 项，node 真模块 + Python 归档实跑）：archive 去重只存变过的版本（B 同内容只成别名、C 只改 foo 就只记 foo、D 同 C 又成别名、幂等字节相同）；旧重复目录被清掉；loader schema 2 的 canonical/alias/changes 与旧 schema 1 回退；sitebuild 透传 schema 2 字段并拒绝坏 tag；`verOpen` 只用 `changesOf` 的过滤源码契约。
- **线上重放**（2026-12-18 复核，19 个线上 tag）：`2.55.1.121 / 2.56.0.46 / 2.58.0.35 / 2.61.0.65 / 2.62.0.25 / 2.62.0.33 / 2.62.0.34 / 2.63.0.5` 8 个 canonical（共 29.3 MB）；11 个别名（2.62.0.35→2.62.0.34；2.63.0.9/.12/.13/.14/.15/.17/.18/.20/.24/.26→2.63.0.5）；`il_python_4` changes=['2.62.0.33']，`PL-12`=3 个、`MICA`=4 个。P2.1 上线后这些重复目录将从 gh-pages 的树里删掉（git 历史仍留旧 commit）。
> ⚠ 当前主工作流的 gh-pages checkout 仍是整树 clone；版本目录长大到 ~200 MB 后要改成
> `filter: blob:none` + sparse（排除 `versions/`），已用本地仓库验证：稀疏 checkout 下
> `git add -A` 提交不会删除目录外的 `versions/`（提交树保留）。
