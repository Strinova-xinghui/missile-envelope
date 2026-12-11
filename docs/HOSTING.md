# 公网托管：差距、架构取舍与 AGPL 下的合作结构

> 起点：用户 2026-10-04 的目标是"像 StatShark 一样放到网站上让别人用，但不想别人拿了后端闭源卖同款"，
> 因此许可定为 **AGPL-3.0-only**（见 `docs/OSS-LICENSE.md`），并考虑与 `sensorwhale.com` 合作托管。
> 本文把"上公网"拆成可执行阶段，并写清**合作时 AGPL 会怎么约束对方**。
> 事实来源：`docs/REFERENCE-NEOTHUNDERISM.md`（对拍对象，2026-10-02）与
> `docs/REFERENCE-SENSORWHALE.md`（候选托管方，2026-10-04 本轮新增）。决策记录见 `NOTES.md`。

## 0. 一句话

**算法、三张图、前端、许可都已就绪**（这是最难的一半）；缺的是整层"**公网多租户服务**"。
建议顺序：**先做零算力的"静态只读站" + 两条合规前置**，再按阶段开放交互。

## 1. 现状差距（已核实，按优先级）

| # | 领域 | 缺什么 | 现状（证据） | 优先级 |
| --- | --- | --- | --- | --- |
| 1 | 合规 | 公开源码仓库需要**干净历史**（游戏数据曾被 git 跟踪） | `docs/OPENSOURCE-READINESS.md` §4 已给路线（推荐新建仓库单次初始提交），**未执行**；本仓是三 worktree 共享，**不要原地重写历史** | P0 前置 |
| 2 | 合规 | AGPL 第 13 条的**站内落地**：源码入口 + 许可 + 版本标识 | 许可已定稿（`f47f5d4`，`LICENSE` 34,546 B / `app/LICENSE` 随包）；**站内没有源码入口** | P0 前置 |
| 3 | 合规 | Gaijin 数据的**服务化口径**（对外提供结果 ≠ 分发文件） | 现行口径：数据不自带、公开集不含 `inputs/`；服务化未拍板。参考站的做法见 §2 | P0 决策 |
| 4 | 部署 | 反向代理 + HTTPS + WSGI/ASGI + 进程守护 | 仓库**零部署件**（无 Dockerfile / compose / systemd / nginx） | P1 |
| 5 | 架构 | 多用户化：鉴权 / 限流 / 配额 / 共享缓存 / 任务持久化 | `webui.py` = 手写 `ThreadingHTTPServer`，`DEFAULT_HOST=127.0.0.1`；任务 = 同机线程 + `Semaphore(max_concurrent)`（**内存态，重启即丢**）；缓存 = `results/cache/*.json` 本地文件 | P1 · 最重 |
| 6 | 算力 | 排队与配额（防单人打满 CPU） | 实测：图3 立方体 539 工况 ≈ 22 s（fast/8 并发）、图1 全扫 1632 工况 ≈ 21.7 s；**无任何配额** | P1 |
| 7 | 跨平台 | Linux 上的 `compiled-c` 与缓存持久化 | **已可行**：非 Windows 走 `cc -O3 -shared -lm`（`wt_missile.py:2105-2113`），缓存可由 `WT_MISSILE_FAST_CACHE` 指定；键含 `platform.system()+machine()` ⇒ 容器里要预编译一次或挂持久卷 | P2 · 已可行 |
| 8 | 产品 | 固定/分享链接（工况编码进 URL） | 表单态只存 `localStorage`；无分享链接、无历史 | P1 |
| 9 | 产品 | 方法学页（口径 / 公式 / 假设 / 与 StatShark 的差异） | 口径散在 `docs/`（SOLVER-API、BETA-GAMMA、FIG3），**无对外页** | P1 |
| 10 | 产品 | 只读结果页 / 画廊 | 只有本地表单页 + 静态产物 | P2 |
| 11 | 产品 | 窄屏 / 无 WebGL 降级 | `/fig3` 是宽屏 WebGL2 页；窄屏需退回静态图 | P2 |
| 12 | 精度 | 绝对阻力水平的**标定与对拍证据** | 仓库自述 "absolute drag level is still uncalibrated"；已有 gold `t_hit` 与可字节复现的产物作底座；对拍对象与四件对齐事项见 `REFERENCE-NEOTHUNDERISM.md` §2 | P1（对外称精度前必须） |
| 13 | 运维 | 日志 / 指标 / 告警 / 备份 / 成本上限 / 滥用防护 | 无 | P2 |

## 2. 两个参考站给出的架构样本

| | **neothunderism.pages.dev** | **sensorwhale.com** |
| --- | --- | --- |
| 定位 | 战雷导弹弹道计算器（站点自带"参考"性质） | 战雷数据工作台（玩家战绩 + FM + 导弹 + 雷达 + 沙盒 + 知识库） |
| 前端 | Cloudflare Pages（只发界面） | 腾讯云 + Caddy + DNSPod（Preact SPA） |
| **算核在哪** | **服务端 Python**（Oracle VM，`scripts/missile_model/`） | **浏览器加密 WASM**（"OFFLINE · 本地计算"） |
| 数据来源 | 随它后端（自 `aces.exe`/blkx 提取的 profile JSON） | **运行时从公开 datamine 镜像拉**（jsDelivr + `gszabi99/War-Thunder-Datamine@<commit>`） |
| **后端形态** | 标准库 `http.server` + `ThreadingHTTPServer` + `ThreadPoolExecutor`（EM 侧 1 worker、队列上限 2；导弹侧 8 / 1–4），`POST /api/jobs` → **202 + job id**，前端轮询；结果**只在内存**、无请求级超时 | Caddy + 极简 JSON API（`/api/health`、`/api/stats`、`/api/me`；**不算物理**），算力全在浏览器 |
| 许可 | GitHub `Leo-TY-H/wt-em-calc` **无 LICENSE ⇒ 保留全部权利**；只能引用事实/数值 | 未公开源码；站点政策页抓不到（SPA 假 200）；备案主体为**个人（李海锐）** |
| 规模 | 未查（本轮未做） | 717 注册用户 / 3,454 次计算 / 当前在线 1 |
| 对我们的价值 | **对拍的第二来源**（方法论同源：原生 6DOF float32 复原） | **合作/托管候选** + 三条可搬实践（见 §3） |

## 2.1 候选托管方的两条硬约束（2026-10-04 独立复核新增）

1. **架构级不匹配**：它的算力在**浏览器**（加密 WASM），我们是**服务端 Python 重 CPU 任务**
   （fast 档 1824 点 ≈ 0.27 min）。共用它那台**腾讯云上海单机**（无 CDN、无 `Cache-Control`）= 我们的请求与它 717 个用户抢同一台机器。
2. **没有合规兜底**：个人备案 + 站内**无条款/隐私政策** + 用户在站内留下 Gaijin 凭据（bundle 内有
   `testGaijinLogin(email,password)` 与"绝不上传"的矛盾措辞）⇒ 与之联署会把我们的声誉一起绑上去。
3. 附带一条**反面教材**：它的"加密内核"（`SWEN` 容器 + 混淆入口）配上**无鉴权明文的 `/api/engine-key`**，
   等于把引擎送人 —— **加密不等于保护**。我们的杠杆是 AGPL + 校准/数据/体验，不是把引擎藏起来。
4. 站内**没有托管第三方工具的机制**（无插件体系、无 API key、无开放文档）⇒ "合作托管"没有现成接口，
   实质是"两个同赛道作者合并"，一切要从零约定。

## 3. 我们上公网的三种架构

| | **A 客户端算核（WASM）** | **B 服务端 Python（现状直接上云）** | **C 混合** |
| --- | --- | --- | --- |
| 服务器成本 | ≈ 0（只发静态资源） | 高（每次请求 539~1632 个工况） | 低（重活仍可下沉） |
| AGPL 触发面 | 只有**分发**（发布源码即可，§4/§5） | **§13 网络交互**：对外提供服务者必须向使用者提供对应源码 | 同 A |
| 数据合规 | 必须把（部分）参数下发到客户端，或改用**公开镜像运行时拉取** | 数据留在服务器（现行最干净） | 中 |
| 工作量 | **大**：C 内核 → WASM（emscripten/WASI）+ 壳/网格/出图逻辑移植 + 数据管线 | **小**：反代 + 队列 + 配额 + 容器化（内核已支持 Linux） | 中 |
| 适合何时 | 长期目标（用户量上来之后） | **阶段 1 的现实选择** | 阶段 2/3 演进 |

> 注：C 内核是 C11、无第三方依赖，编到 WASM 是**可验证的 spike**（先证明"能编过 + 数值一致"再谈产品化）；
> 但 §5 的 Python 侧（`bg`/`pool`/`grid`/`figures`）要移植，这才是大头。

## 4. AGPL 下的合作结构（关键，谈之前先定）

1. **对方原样托管我们的公开版本**（独立子域/独立应用，不改代码）⇒ 对方的义务只有"向上站用户提供源码"，
   由一个指向公开仓的链接即满足 ⇒ **最省事、最干净的合法合作**。
2. **对方要把我们的引擎集成进他们自己的（闭源/加密）产品** ⇒ 那是"修改版 + 通过网络提供"，
   第三方**必须公开其对应源码**；**除非**我们以版权人身份**另行给出一份书面例外/商业授权**
   （必须写清：范围、是否排他、可否撤销、能否二次分发、期限）。
3. **一旦接受外部贡献**（含对方的代码提交），要保持"可双许可"的自由就必须走 **CLA**
   （或至少 DCO + 明确的授权条款）——目前仓库还没收任何外部贡献，这个自由还在我们手上。
4. **数据风险归属要写进协议**：谁在用 Gaijin 数据、谁承担后果。参考站"运行时从公开镜像拉取"的做法
   比"把数据打进包"干净得多，建议合作时也走这条。
5. 记住 AGPL 的**边界**：它只保证"别人不能闭源卖"，**不阻止**合规竞争者（公开源码后自建）。
   真正的护城河是：数据 + 校准 + 体验 + 算力预算 + 品牌，以及**最新校准留在我方服务端**
   （版权人对自己的实例可以私有改进；一旦收了无 CLA 的外部贡献，这条自由就受损）。

## 5. 与 `sensorwhale.com` 合作的尽调清单（谈之前逐条问）

> **完整 31 条（A–I 组，每条带"为什么重要/答错会怎样"）见 `docs/REFERENCE-SENSORWHALE.md` §7；
> 下面只是提要。C 组（AGPL 与授权）是硬前提：任一条不接受，其余都不必谈。**

**成本与权责**

* 域名 / 证书 / 服务器 / 带宽谁出？成本上限多少？超限如何降级（限流？只读模式？）——*答不清就会变成"我出算力、他收流量"。*
* 算力按谁的额度走？被刷爆（恶意刷 539 工况）谁背锅、谁停服？

**AGPL 与代码**

* 他们是否接受"若托管我方**修改版**，必须向上站用户提供他们的对应源码"？
  若不接受 ⇒ 唯一合法路径是我方给一份**书面例外授权**，此时要定：排他/非排他、可否撤销、范围（仅托管？可否二次分发？）、期限。
* 他们现有引擎是**加密 WASM**（见 `REFERENCE-SENSORWHALE.md` §2）——这与 AGPL 的"源码可得"存在**结构性张力**，
  必须先说清是"两个独立应用并存"还是"引擎级集成"。

**品牌与数据**

* 站点署名 / 谁的商标 / 谁的域名？能否打"官方"字样？
* 用户数据与计算结果（图、CSV、JSON）**权利归谁**？能否带走？
* 数据来源用哪条链（他们现有的公开镜像？我方自备？），风险谁承担？

**排他与退出**

* 是否要求独家？我方能否同时自建站点？
* 停止合作后：产物、域名、用户、日志谁能带走？我方站点能否独立跑起来（可迁移性）？

**交付与边界**

* 他们能提供什么（托管 / 推广 / 数据 / 运维 / 备案主体）？我方要给什么（代码 / 授权 / 品牌）？
* 他们的**备案主体是个人（李海锐）**（`REFERENCE-SENSORWHALE.md` §1）——大陆个人备案一般不得用于**经营性活动**；
  若要商业化托管/收费，这条必须先弄清（本条是合规提示，不是法律意见）。

## 6. 下一步（建议顺序）

> ### 6.0 阶段 0 的静态图册**已落地**（2026-10-04）
>
> * 生成器：`scripts/build_static_site.py`（薄壳）→ `src/missile_sim/sitebuild.py`（**逻辑放 `src/`**，
>   这样判据在**包内自检**里也能跑）；判据：`tests/test_static_site.py`。
> * 产物：`build/site/` = `index.html`（图册）+ `method.html`（**γ 口径页**）+ `LICENSE`（AGPL 正文）+
>   两个 `_static` 变体的三格式（图1 `fig_isotime_plane_static.*`、图2 `fig_bg_plane_static.*`）。
> * **构建期闸门**：每张卡片都从 `results/*_static.json` 现读 `with_iso` / `with_scan`，
>   为真或 `iso_levels` 非空 ⇒ **拒绝出站**；口径页**任何 `{{占位符}}` 残留**也拒绝出站
>   （两条反证各有对应判据）。口径页里的数字**全部现读产物注入**，不手抄。
> * **口径页只讲 γ**（用户口径：「实际需要讲清楚的只有 γ」）：定义式、**单位过载**的来历、
>   两个面积的出处、为什么它是弹的固有量、为什么图上取倒数、由它派生的 `Q / n* / R / β_eff`、适用边界；
>   并有**反向判据**：页里不得出现实现级内容（导引律 / 控制环 / 高抛 / 惯量 / 大气密度 / 推进时序 / 终止事件…）。
> * **图内文字外移**（用户 2026-10-04 22:32，同一轮）：两图**坐标轴下方的批注不再画进图里**，改由页面承载；
>   图2 副标题只留参考工况、且大气参数**只给马赫数**，图例去掉「弹池 N 型」，并去掉无效的「机动惩罚比 R 取 n=…G」
>   （临界 G 由图上的等 `n*` 线读）；**静态形态（用户刚打开、未输入）无基准弹、11 枚全红；给定计算后才绿标基准弹**
>   —— 用**显示开关**（`--no-baseline`）实现，**不进引擎缓存键**，这样网页"只出图不扫描"那条路仍保留绿标。
> * 页面：零第三方资源（无 CDN / 无 web font / 无 JS）、亮色主题；页头内核版本与工况**现读产物**；
>   未给 `--source-url` 时**不写任何外链**（AGPL §13 的源码入口留作参数，不写占位 URL）。
> * 发布：把 `build/site` 整个目录丢给任意静态 host 即可 —— Cloudflare Pages 拖拽、
>   `wrangler pages deploy build/site`、或大陆云上 `Caddy file_server`；配 `--source-url <公开仓库>`
>   重新生成一次即可带源码链接。
> * **C（上云）的现成线索（本轮未做）**：求解器方的两个大交付物里带作者自己的 `Dockerfile` /
>   `compose.yaml` / `docs/BACKEND.md` / `docs/CROSS-VALIDATION.md`（清单见
>   `vendor/wt-missile/VENDOR.md` 的「交付物清单与讲解留档」）—— 上云适配先在 WSL 里审这两套，别从零写。
> * **阶段 A 已落地（2026-10-04）**：**全弹池目录** `results/missile_catalog.json`
>   （内核 168 预设 → ΔV/β/γ/ginv，**168/168 全可算**；`propulsion*` 多脉冲族自 2026-12-04 起也在覆盖内）随包/随站发布 ⇒ 三张图"按用户自选弹池
>   实时自适应轴"有了数据底座。**静态可行性判定**（自适应轴 ✅ 纯静态可行 / 现场拉 Datamine ❌ /
>   等时线面按需叠加需后端）与阶段 B/C 方案见 [`STATIC-LAYER-REALTIME.md`](STATIC-LAYER-REALTIME.md)。


1. **阶段 0（1–2 天，风险最低）**：静态只读站 —— 把已生成的 11 弹默认图与立方体 JSON 当纯静态内容托管，
   任何人可看，**零算力风险**；同时做掉 §1 的 #1（干净历史新仓）与 #2（§13 源码入口）。
   验收口径：站上任意图都能点开源码入口；仓库历史里搜不到 `inputs/`。
2. **并行**：把 §5 的清单发给对方，约一次 30 分钟通话收答案（尤其 AGPL 与个人备案两条）。
3. **阶段 1（受限交互）**：反向代理 + HTTPS + 每 IP 配额 + 队列 + 共享缓存 + 容器化
   （Linux `compiled-c` 预编译 + `WT_MISSILE_FAST_CACHE` 挂卷）；只开放秒级交互（图3 标称点、图2 不扫描），
   重计算（等时面 / 全扫）默认关闭或排队。
4. **阶段 2/3**：客户端 WASM 可行性 spike（C 内核 → WASM，先验"编得过 + 数值一致"）+ 方法学页 + 分享链接 + 画廊。

### 6.0.1 GitHub Pages 打通（2026-10-05）

**结论：只把"构建好的站点"推到一个孤儿 `gh-pages` 分支 —— 不要推源码仓。**

为什么不能推源码仓：`vendor/wt-missile/inputs/**`（War Thunder 的 168 份 blk，权利归 Gaijin）虽然被
`.gitignore` 挡住，但**历史里仍有它的对象**（`git log --all -- vendor/wt-missile/inputs/*` 有命中）⇒
推上去等于公开分发游戏数据。源码仓要公开，必须先走"干净历史"那条路线（`docs/OPENSOURCE-READINESS.md` §4.3）。

做法（已在本机备好，`git push` 一步即可上线）：

#### 6.0.0 **两个发布物长期并存**（用户 2026-11-26 拍板，不是过渡状态）

> 用户原话一：「静态版本去掉冗余的动态内容，此后路线改为**同时维护纯静态站和完整站两个版本**。」
> 用户原话二：「默认 0 后端，给 `--with-backend` 显式开关才带（服务器修好后要用）。」

| 档位 | 是什么 | 后端 | 页面上承诺什么 | 构建命令 |
| --- | --- | --- | --- | --- |
| `lite`（**默认**） | 纯静态站，丢 GitHub Pages / Cloudflare | **零**（不生成 `backend.js`） | 只有三张平面图 + 机动性能页；等时线/等时面/任意工况轨迹**只给降级提示** | `python scripts\build_static_site.py --app` |
| `full` | 完整站（本地版那条线） | 默认**也**零后端；显式给 `--api-base` 才接线 | 全部 | `python scripts\build_static_site.py --app --with-backend --api-base <url>` |

**差异只写在一处**：`src/missile_sim/sitebuild.py` 的 `PROFILES` 表。表里三样东西：

* `mode` —— 写进 `index.html` 的 `<html data-mode="lite|full">`；前端据此**静态地**选文案
  （运行期不探测：探测"后端在不在"必然发一次请求，而静态站要求零请求）。
* `backend_allowed` —— 允许生成 `backend.js` 的**唯一**开关。`lite` 下就算给了 `api_base` 也是
  `GateError`（不是"忽略参数"那么软）。
* `page_extra` / `page_drop` —— 该档位专属的页面文案补丁与控件摘除，**全等替换**；
  锚点对不上立刻 `GateError`（源页面文案一改就红，不会静默留一句过时承诺）。

`lite` 的降级层在前端是 `app.js` 的 `LITEMODE` 段：顶栏写「纯本地渲染 · 零后端」、沙盒卡整块摘掉、
展示区标题下插一条说明条。**原文**（就是用户在纯静态站上看到的字）：

```
本页是只读版本，不含求解器：三张平面图与「机动性能」页的数值都在浏览器本地算，完整可用；
等时线、等时面与任意工况轨迹都需要本地版（完整版）现算。
```

图3 卡片里那一条（挨着三维图，最容易被读到）：

```
图3 是可交互的三维视图：左键旋转、滚轮缩放、右键平移，与图1、图2 共用左栏的导弹选择。
本页为只读版本，轨迹计算需要本地版（完整版）。当前浏览器无法显示三维内容时，图1、图2 不受影响。
```

**发布闸门**（`sitebuild.check_release_lite`，落盘之后扫**整个目录**）：`lite` 产物里不许有
`backend.js` 文件，也不许在任何 `.html/.js/.css/.json` 里出现 `backend.js` / `__BACKEND__` / `strinova`。
**`app.js` 不再享受豁免**：早先想放过它（它是配置读取端），但那样产物 grep 永远不是 0。
改成**构建期整段剥除** —— 源码里用 `// #region-backend-begin` … `// #region-backend-end` 圈出后端接线，
`lite` 组装时把这段连同哨兵一起删掉，只在原位留一行说明。剥完 `app.js` 也进扫描，**0 就是 0**。
（`app.css` 的后端条样式用同一套哨兵。）

反证在 `tests/test_backend_injection.py`：手滑丢一个 `backend.js` 进去必须红。

**`lite` 相对 `full` 到底少了什么**（task-7 落地清单，逐项都有判据）：

| 项 | 怎么做的 | 判据 |
| --- | --- | --- |
| `backend.js` | 不生成（`backend_allowed: False`，给 `api_base` 直接 `GateError`） | 产物 grep 0；丢一个进去 → 红 |
| `app.js` 的后端接线 | 哨兵区间**整段剥除** | 剥完 grep `__BACKEND__` 为 0 |
| `app.css` 的后端条样式 | 同一哨兵机制 | 同上 |
| 飞行轨迹沙盒卡 | `page_drop` 摘掉整块 `<section id="sandbox">` | 产物 grep `id="sandbox"` 为 0 |
| 等时面时间滑块 | `page_drop` 摘掉 | 产物 grep `等时面时间` 为 0 |
| 「开始计算 / 扫描 / 未连接 / 未计算」 | 文案补丁 + 控件摘除 | 产物 grep 各为 0 |
| 降级提示 | 前端 `LITEMODE` 段（`data-mode="lite"` 时生效） | `app.js` 原文 + node 桩实跑 |

⚠ `等时线` / `等时面` **允许出现，但每次出现必须挨着「本地版 / 完整版」** —— 用户要求把它们
**并列**写进"缺什么"那句话。判据 `test_lite_page_has_no_dynamic_promise_copy` 就是这么钉的：
一旦有人把它们写成"可以叠加"的承诺就红。

```powershell
python scripts\build_static_site.py --app --out build\site-app     # 1) 组装（含 .nojekyll）
cd E:\导弹包线图-ghpages                                            # 2) 发布 worktree（孤儿分支 gh-pages）
Remove-Item * -Recurse -Force -Exclude .git,.gitattributes; Copy-Item E:\导弹包线图-release\build\site-app\* . -Recurse -Force
git add -A; git commit -m "重出站点"; Pop-Location
git remote add origin https://github.com/<账号>/<仓库>.git            # 3) 一次
git push -u origin gh-pages                                         # 4) 推送（认证由你完成）
```

然后在 GitHub：**Settings → Pages → Source = Deploy from a branch → `gh-pages` / `(root)`**。
站点地址 = `https://<账号>.github.io/<仓库>/`（**项目页子路径** —— 我们全部用相对路径，已在子目录形态实测）。

* 该分支**零历史**：不含源码、不含游戏数据、不含仓库其余 800 MB ⇒ 可以安全公开。
* `.nojekyll` 关掉 Jekyll；`.gitattributes` 钉 `* -text`，保证发布字节 = 构建字节。
* 重新发布就是上面 1→4（改了站点内容后，记得先在源码侧提交，再重出站点）。
* ⚠ **AGPL §13 待办**：源码仓公开后，用 `--source-url https://github.com/<账号>/<仓库>` 重新组装一次，
  让页面带上源码入口（现在未给该参数 ⇒ 页面里没有源码链接，符合"不写占位 URL"的纪律，但 §13 要求最终要有）。

#### 已上线（2026-10-05 实况，替换上面的占位符）

| 项 | 值 |
| --- | --- |
| 账号 / 仓库 | `Strinova-xinghui` / **`missile-envelope`**（public） |
| 线上地址 | **<https://strinova-xinghui.github.io/missile-envelope/>** |
| Pages 来源 | 分支 `gh-pages` / `(root)`（推上去时 GitHub **自动启用**，状态 built） |
| 发布分支 | 孤儿 `gh-pages`（零历史，**28 文件**：站点 + `README.md` 落地页 + `.nojekyll` + `.gitattributes`） |
| 发布 worktree | `E:\导弹包线图-ghpages`（重发布时覆盖它再 push） |
| 验收 | HTTP 全 200（`/`、`catalog.js`、`notes.json`、`app.js`、`figs2d.js`、`fig3.js`、成品图、`method.html`、`LICENSE`、`.nojekyll`）；`index.html`/`app.js`/`app.css`/`figs2d.js`/`fig3.js`/`fig3.css`/`method.html`/`LICENSE`/成品图 **与本地构建逐字节一致**；`catalog.js`/`notes.js`/`notes.json` 修掉"Windows 上 `write_text` 写 CRLF"后也逐字节一致 |
| 工具 | `gh` 2.102.0（`winget install GitHub.cli`）；设备码登录；`gh repo create` + `gh api .../pages` |

⚠ 仍待办：**AGPL §13 的源码入口**（源码仓尚未公开 ⇒ 页面暂无源码链接）；源码仓公开要先走"干净历史"路线。
⚠ 工具教训：`& gh auth login --web` 在**后台非交互**进程里**不会**自己开浏览器（只打印 URL+码）⇒
要么手工开 `https://github.com/login/device`，要么 `Start-Process` 打开；另外**用 PowerShell 给 Python 源码打补丁时**
别在注释里写 `\n`/`\r`（会变成真换行把代码劈开 —— 本轮就这么把 `sitebuild.py` 弄坏过一次，已 amend 修好）。

#### 2026-12-04 复发布（168/168 + 机动性能页 + 图面导出）

本次推送 `gh-pages` 两条：`5a64c03`（内容更新）与 `10ad64e`（样式修复）。

| 项 | 值 |
| --- | --- |
| 发布分支文件数 | **25**（比 21 多的 4 个 = maneuver.json/js、maneuver2d.js、maneuver3d.js；⚠ 2026-12-06 现拉退役后 `aam_candidates.*` / `derive.js` 不再发布，见 `STATIC-LAYER-REALTIME.md` §7.9） |
| 目录 | **168 个预设 / 168 全可算**（不可算 0 条；旧的 159/9 口径作废） |
| 新增页面能力 | **机动性能**页三块图（过载包线 / 动压↔速度高度 / 最大过载转弯轨迹） |
| 新增交互 | 每张**对比图**右上角两个半透明小按钮：**复制 PNG 到剪贴板** / **导出 PNG**（图1、图2、图3、机动 01/02/03；**飞行轨迹沙盒不挂** —— 它不是已画好的对比图） |
| backend.js | 已从发布目录**删除**（旧 full 产物残留；lite 口径零后端，`check_release_lite` 现在返回空清单） |
| README 落地页 | 由 159/9 改写成 168/168，并补上机动性能三块图的轴表 |

⚠ **本轮踩的坑（值得记住）**：`.figtools` 的样式第一版写在了 `#region-backend-begin/end` **之间** ——
`lite` 构建会把那一段整块剥掉，于是线上 CSS 里一条都没有。页面照常 200、按钮照常在 DOM 里，
只是**没有定位也没有透明度**（看起来像排版坏了），而「文件在不在 / 字节一不一致」的验收**全都通过**。
判据 `test_figtools::test_export_styles_are_not_in_the_backend_region` 现在钉住这条。
