# 全弹池 + 客户端实时出图（静态层自渲染）—— 计划与静态可行性判定

> 用户口径（2026-10-04）：**默认 11 弹之外，让用户像 StatShark 那样自己组对比弹池，三张图的轴与点
> 同步自适应，并且是实时的**；为此**发布时就把全弹坐标打包好**（而不是让页面回服务器跑脚本出图），
> 让"WebUI 壳下的静态层自己出图"；**原有的图脚本只负责叠加等时线/面**，这样改注释、换版本数值
> 都不必再动脚本 + 重验。**先静态版（阶段 A 已落地），再实时显示（阶段 B），最后在发布版基础上重构动态（阶段 C）。**

## 0. 依据事实（2026-10-04 实测，计划建在这些数上）

| 事实 | 值 / 出处 |
| --- | --- |
| 弹的**全集** | `vendor/wt-missile/inputs/resources/2.59.0.28/presets.json` 的 `presets` 子键 = **168 条**（`solver.preset_names()`） |
| 全是**对空弹** | seeker 分类 **IR 119 / ARH 49** —— 表里没有非对空武器 |
| 不可算的条目 | **0 条**（168/168 全可算）。⚠ 2026-12-04 之前是「9 条 = 5 个型号」（PL-15 与 AIM-54A/B/C/C+），原因是 `propulsion*` 多脉冲族不在权威公式覆盖内；`mapping.stages_of()` 补上那一族之后全部可算（见 `docs/PLAN-B-ARCHITECTURE.md` §16） |
| 全表可算性 / 成本 | **168/168 可算**，全表 **2.0~4.1 s**（≈24 ms/个） |
| 全表量程 | ΔV **399.7~1432.5**、BC **708.6~3683.9**（11 弹池只有 820.5~1099.5 / 2567.0~3683.9）⇒ 轴自适应是硬需求 |
| 轴口径的现成实现 | `figures.adaptive_axis()`（图1）、`figures.bg_axis()`（图2）、`figures.fig3_axes()`（图3，前端**已经**在消费它的域） |
| 客户端渲染先例 | `webui_static/fig3.js`：手写 WebGL、零第三方、轴域/标签/光晕全从响应来 |

⚠ **更正一条口述**：那 9 个**不是 KH-31 系列** —— `KH-31` 在预设表里**一条都没有**（0 命中）。

## 1. 静态可行性判定（用户直接问的两件事）

| 能力 | 纯静态站（无后端） | 依据 / 前提 |
| --- | --- | --- |
| **弹池选择 + 三图轴/点自适应** | ✅ **可行** | 纯几何（选中集合 min/max + 现有 pad/round 口径），零网络往返。前提 = 弹的坐标在客户端 ⇒ 随站发布**派生目录**（§2）。判据钉 JS 与 `figures.adaptive_axis`/`bg_axis`/`fig3_axes` **逐值一致** |
| 图2 的等 `n*` 线随轴重画 | ✅ 可行 | 解析式（`bg.nstar_curve` / `bg.nstar_slope` 口径），不依赖求解器 |
| **现场拉 Datamine 算** | ❌ **不可行**（两条独立阻塞） | ① **浏览器读不到本地 Datamine 目录**：纯静态站没有后端代劳；把数据放进站点 = 分发 Gaijin 的 blk；从第三方站拉 = 运行时依赖 + CORS + 对方挂掉就废，且违背"不依赖别人的 CDN"纪律。② **权利口径**：本项目明确**不分发游戏数据**（`vendor/README.md`、`docs/OPENSOURCE-READINESS.md` §0） |
| ↳ 替代（= 用户提的第一条路线） | ✅ **就是这个** | 构建期算好**派生数值**（ΔV/BC/γ/ginv，**不含 blk**）随站发布。⚠ 与今天图上已公开的 11 弹数值同类，但规模 11 → 168 ⇒ **"只发派生数值、不发 blk"是发布口径** |
| ↳ **本地免安装包**里现场算 | ✅ 可行 | 包内有 vendor blk + Python ⇒ 缺目录时可现场重算（2~4 s，`--catalog`）。**静态站与本地包答案不同**，别混 |
| 等时线/等时面**按需叠加** | ⚠️ 静态站只能"预计算后随站发" | 组合是 弹×工况，静态站无法穷举；按需算 ⇒ **必须有后端**（阶段 C，即 `docs/HOSTING.md` 的架构 B/C） |

一句话：**"按弹池自适应缩放"纯静态完全可行；"现场拉 Datamine 算"不行**（技术 + 权利两条）；
静态站的正解是**构建期算好、随站发布派生目录**；**等时线/面**要按需叠加就绕不开后端。

## 2. 数据契约：`results/missile_catalog.json`（`schema=1`）

```
{ schema, generated_utc, solver:{solver,model,version,sha256,archive_sha256,n_profiles},
  archive_sha256,
  reference:{alt_m,speed_ms,mach,q_pa,f_mach,cap_f},          # 图2 的 n* / R 需要
  count:168, computable:168,
  unsupported:[{native,key,label,full_name,seeker,resource,resource_sha256,
                in_pool11,duplicate_of,default_hidden,
                reason,kernel_reason}],   # 当前为空集；机制仍在（reason = 「需要动态解算」，kernel_reason = 内核原话）
  missiles:[{native,key,label,full_name,seeker,resource,resource_sha256,
             in_pool11,duplicate_of,default_hidden, dv,bc,gamma,ginv}] }
```

* **生成**：`python -m missile_sim --catalog`（也可由 `scripts/refresh_products.py` 的 `catalog` 步一起刷）。
* **命名/折叠规则**（写死，避免 UI 抖动）：11 弹沿用 `pool.POOL` 短名/全名；其余 `key = native`；
  `*_default` 是孪生 ⇒ 标 `duplicate_of` + `default_hidden`（**保留在表里**，删了总数就对不上内核表）；
  β ≡ BC（同一公式 `m_dry/(SD·CxK)`）⇒ **只存 `bc`，不另存 `beta` 列**（用户/数据源 2026-10-04 裁决：
  两条浮点路径实测逐型 |Δ| ≤ 1e-12、相对 ≤ 3e-16，而 `bg_axis()` 的边界按 6 位小数落定 ⇒ 逐值相同；
  补一列要 `SCHEMA 1→2` + 重出目录 + 同源判据，收益只是少一次解释 ⇒ **不补**）。
* **轴口径 oracle**（`python -m missile_sim --axes "<keys>" [--figure bg]`）：数值**直接取**
  `figures.adaptive_axis()` / `bg_axis()`；`--axes` 只认 `plane`/`bg`，配 `both|four|traj|fig3` **报错退出码 2**
  （不静默挑一张）；`keys=None` = 11 弹池，**显式空串/空列表报错**（空集合静默成空轴 = 页面上出现空图）。
  将来要图3 的三维轴，加 `kind="fig3"`（走 `figures.fig3_axes()`）即可。
* **自校验**：`catalog.verify(rec, full=…)` 逐值重算（改任何一个坐标值都会炸）——判据与反证在 `tests/test_catalog.py`。

## 3. 阶段划分与勾选

### 阶段 0：收尾在途（✅ 2026-10-04）
首页图注接回 + 「只出图不扫描却写已跑仿真层」缺陷修复（定因在前端 `showResult()` 里 `applyResultNotes()`
跑在 `showFigures()` 前，文本写进了即将隐藏的那条 `ul`；改成按**这一跑的 `with_iso`** 决定显示哪一份）。

### 阶段 A：全弹池目录（✅ 2026-10-04）
- [x] `src/missile_sim/catalog.py`（**不写物理公式**：复用 `mapping.blk_metrics` / `bg.point_of` / `bg.reference`）
- [x] `solver.preset_names()` / `solver.preset_info()`（唯一 vendor 接触面上的两个薄入口）
- [x] `results/missile_catalog.json`（**168/168**；`unsupported` 为空集，置灰机制留活体反证）
- [x] `python -m missile_sim --catalog`、`scripts/refresh_products.py` 的 `catalog` 步（`--check` 连 `-k catalog` 一起跑）
- [x] `tests/test_catalog.py`（6 项：覆盖全表 / 逐值一致 / **置灰机制合成反证** / `_default` 折叠 / **四条反证** / JSON 往返）
- [x] 随包：`make_dist.py` 的 `RESULTS_KEEP` + `REQUIRED_IN_BUNDLE` 各加一条

### 阶段 B：实时静态层（进行中 —— 用户 2026-10-04 口径：**拆三块并行**）

| 块 | 负责人 | 写范围 | 交付 |
| --- | --- | --- | --- |
| **数据源** | `figures-fig3` | `catalog.py`、`solver.py`、`cli.py`、`scripts/refresh_products.py`、`tests/test_catalog.py` | **轴口径 oracle**：`python -m missile_sim --axes "<keys>" [--figure bg]` → 一行 JSON `{kind,keys,n,xlim,ylim}`，数值**直接取** `figures.adaptive_axis()` / `bg_axis()`（**不许另写一套轴算法**）+ `catalog.axis_for()` |
| **静态层** | `webui-author` | `webui_static/figs2d.js`、`figs2d.css`、`tests/test_figs2d.py` | SVG 渲染器 + **node 探针**（JS 轴域 ↔ oracle **逐值一致**，含跨界子集；标签避让；等 `n*` 斜率一致；源码**零 `fetch`**） |
| **前端壳** | `webui-fig3` | `webui.py`、`webui_static/index.html`、`app.css`、`app.js`、`tests/test_webui*.py` | `GET /api/catalog`（或 `__TOKEN__` 内嵌）+ 弹池选择 UI（初始 11 弹 / 清空 / 全选 / 仅 11 弹 / `localStorage`）+ 挂载渲染器 + **保留** `_static` 回落与三个下载链接 |

**冻结接口**（三块之间只认这两个；要改先报 Lead）：

```js
window.FIGS2D.mount(host, { kind, catalog, notes }) -> { setSelection(keys), redraw() }
```

* `host` = 壳给的空 `<div>`；`kind` = `"plane"` / `"bg"`；`notes` = 图注文本（**壳给**，静态层只摆位置、不写文案）；
  静态层**不发网络请求、不碰 `localStorage`**（选择由壳管）——这就是"切弹池零往返"的机器证据。

```text
python -m missile_sim --axes "<短名或 native，逗号分隔>" [--figure bg]
  ⇒ 一行 JSON：{"kind","keys","n","xlim":[x0,x1],"ylim":[y0,y1]}
```

⚠ **图3 的点集来源改为目录（要动 `fig3.py`）留到下一轮**；本阶段图3 不动。

- [ ] `webui_static/figs2d.js` + `figs2d.css`（**SVG**、零第三方）：图1/图2 渲染器（轴自适应、点、**标签算法避让**、图2 等 `n*` 线、注释区块）
- [ ] 选择 UI：初始勾选 **11 弹** + 「清空/全选/仅 11 弹」；`localStorage` 记选择
- [ ] 图册 `sitebuild.py` 接同一层（图册升级为"零第三方 + 自渲染"），无 JS 回落 `_static` PNG
- [ ] 图3：点集来源从 `fig3_default.json` 的 11 点改为**目录 + 选中集合**（轴域照 `figures.fig3_axes` 口径客户端重算）
- [ ] 判据：`-k figs2d`（node 探针，JS 轴域与 Python **逐值一致**、标签两两不重叠、等 `n*` 斜率一致）；"切换子集不产生任何 `/api/*` 出图请求"

### 阶段 C：在发布版基础上重构动态（未做，**需要后端**）
- [ ] `workflow.overlay_plane/overlay_bg`：只产出**等时线折线 + 轴域 + 口径文本 + 身份戳**的 JSON（交互路径不再走 matplotlib）
- [ ] `GET /api/catalog`、`POST /api/overlay`（走现有后台任务 + `/progress`）
- [ ] matplotlib 路径与 12 件成品**保留**（发布/下载/投稿），只把**交互视图**切到客户端渲染

## 4. 边界与默认取值

| 项 | 取值 |
| --- | --- |
| 不可算的条目 | 当前**空集**；机制保留（列出但置灰、悬停给真实原因），由 `test_catalog` 的合成故障反证钉住，不靠真实数据凑 |
| 子集只选 1 枚 / 全选 168 枚 | 沿用 Python 侧现成的最小跨度与 pad/round 口径（同一批判据）；全选时的拥挤由 SVG 内缩放/平移解决，**不做对数轴**（会改口径） |
| 目录缺件 | 页面回落静态 PNG + 一行提示；**本地包**可现场重算，静态站只能重新发布 |
| JS 里出现第二份物理公式 | 判据封（源码扫描 + 载荷身份戳） |
| 第三方库 | **一个都不引**（Chart.js/Plotly/D3/ECharts 全封） |

## 5. 相关文件

`src/missile_sim/catalog.py`、`solver.py`（预设名单入口）、`cli.py`（`--catalog`）、
`scripts/refresh_products.py`、`tests/test_catalog.py`、`make_dist.py`（随包清单）、
`webui_static/fig3.js`（客户端渲染先例）、`docs/WEBUI.md` §12（首页图注与真浏览器验收步骤）。

### 阶段 B 收口（2026-10-05，三块并行交付）

- [x] **数据源**（`figures-fig3`）：`catalog.axis_for()` + `python -m missile_sim --axes "<keys>" [--figure bg]`
  ⇒ 一行 JSON `{kind,keys,n,xlim,ylim}`（数值直接取 `figures.adaptive_axis`/`bg_axis`，**零轴算法**）；
  `keys=None` = 11 弹池、**显式空串/空列表报错**；`--axes` 配 `both|four|traj|fig3` **退出码 2**（不静默挑一张）；
  将来要图3 的三维轴加 `kind="fig3"` 即可（走 `figures.fig3_axes()`）。判据 `-k axes_oracle`。
- [x] **静态层**（`webui-author`）：`webui_static/figs2d.js|css` + `tests/test_figs2d.py`；
  轴域与 Python **最大差 0**（4 子集 × 两图，含跨界 ΔV 820→~400）、等 `n*` 斜率**逐位相同**、
  标签算法避让（11/13/1 全标；全选时按目录当前条目数取样本，重叠 0、出轴 0）、源码**零 `fetch`/`localStorage`**。
- [x] **前端壳**（`webui-fig3`）：`GET /api/catalog` + `catalog_payload()`（字段 `ok/style/missiles/unsupported/`
  `reference/count/computable/standard`；`style` 含四个轴名 `xlabel/ylabel/xlabel_bg/ylabel_bg` 与 `nstar_levels`）
  + 弹池 UI（初始 11 弹 / 清空 / 全选 / 仅 11 弹 / 搜索折叠 `-`与`_`；`localStorage` 键 **`missile-sim:pool`**）
  + 挂载 `window.FIGS2D` + 形态切换；**图注标题由壳给**（`POOL_NOTES_TITLE`，与卡片 `<summary>` 逐字一致，
  实时形态下隐藏 `<details>` 免得同一段文字出现两遍）——静态层只画 `<ul>`。
- 真浏览器验收（双方独立做过）：默认 11 弹 + 基准弹涂绿 → 全选（当时 104 枚，现 168 枚）轴**当场自适应**；
  **切池期间 Network 请求 = 0 条**；图2 实时形态带 `n*=14..20`；控制台 0 错。
- ⚠ 两条既有判据按新结构放宽（先报后改，记在此）：`test_webui_page_uses_external_assets_and_keeps_boot_data_inline`
  的"`<script>` 计数 == 2" 改成**外链清单式**（恰好 `/static/app.js` + `/static/figs2d.js`）；页面体积上限
  **24 000 → 27 000**（两张卡片多了 host/形态条/三个下载链接；结构性判据仍是主）。
- ⚠ 报备一处**与本轮无关的脆弱判据**：`test_fig3_web::test_webui_fig3_layers_route_scans_on_demand_then_serves`
  在"立方体缓存已热"时偶发红（响应 `cube_cache_hit: True` ⇒ 该 202 回了 200），顺序敏感，待单独修。

### 下一步（用户 2026-10-05 新指令）

- **不再重出免安装包**：目标是 **GitHub Pages / Cloudflare** 这类纯静态托管。
- **另起全新分支 `Static`** 做静态托管版：**左栏只保留弹池**（交互参考 StatShark），其余字段/按钮/后台任务全去掉，
  **UI 观感不变**；页面**零 `/api`、零后端**（目录走相对路径的静态 JSON）；三张图的点/轴由客户端自渲染。

### Static 分支：续接点（2026-10-05 01:00，Lead 交接 · 换会话从这里接）

- 分支 `Static`（从 `886eccf` 起；`hosting-research` 停在 `886eccf`）。**全部改动未提交**。
- **已完成**：数据源（`catalog.axis_for("fig3")` + `python -m missile_sim --axes "<keys>" --figure fig3`）；
  静态层（`webui_static/figs2d.js|css` + `tests/test_figs2d.py`）；图3 静态化（`fig3.js` 的
  `window.FIG3STATIC.mount(host,{catalog,style}) -> {setSelection,redraw}`；`fig3.css` 的整页规则收窄到 `body.fig3page`）；
  壳剥离（左栏只留弹池：`index.html` 96 行全相对、`app.js` 1068→395 行、`tests/test_static_pool_page.py` 13 条）；
  我的组装段（`sitebuild.build_static_app()` + `check_app_asset()` 闸门 + `scripts\build_static_site.py --app`）。
- **判据现状（停手时）**：`-k static_pool_page` 13/0、`-k fig3_static` 5/0、`-k axes_oracle` 8/0、
  `-k static_site` 19/0（其中 2 条会自报"Static 静态化未全部落地"而跳过）、`-k four_blocks` 11/2/0；
  全量 **581 通过 / 25 跳过 / 4 失败 / 610**：4 = 文档计数块（Lead `--sync-docs`）+ `test_fig3_web` 3 条（已派壳对账）。
- **剩余步骤（按序）**：
  1. 壳对账 `tests/test_fig3_web.py` 3 条：`contract_names`（钉老 chrome 的 `layerbadge`）与 `chrome_hugs`（钉老 `#side/#legend`）
     归入 A 组 skip（理由 + 替代写成注释）；`drag_sign` 改成**整文件计数不变量**（`AZ_PER_PX` 只一处、`applyDrag(` 至少调用一次）。
  2. `python make_dist.py --sync-docs` → `python tests\run_tests.py` 全绿。
  3. `python scripts\build_static_site.py --app --out build\site-app`（闸门不过即**一个字节都不写**）。
  4. 真浏览器验收：`python -m http.server` 起在**上层目录**（GitHub Pages 项目页形态）与 `file://` 两种形态，看默认 11 弹、
     切池**零 `/api`**、`_static` 回落与三个下载链接仍在、图3 三维起来、`#railtoggle` 折叠仍生效。
  5. 在 `Static` 上提交（建议两次：① 三块静态化 ② 组装 + 文档）。
- **回灌主线**：`catalog.py` / `cli.py` / `tests/test_axes_oracle.py` 里图3 oracle 那部分增量（cherry-pick 这三个文件的本轮改动）。
- **已知遗留（未修）**：① 图3 首屏顶部两条遗留斜线（疑似刻度线段端点算错；点/轴/标签不受影响）；
  ② `test_fig3_drag_sign_has_exactly_one_site` 的脆切片读法（已交壳换成整文件不变量）；
  ③ `window.FIG3STATIC.mount` 未收到 `setSelection` 时按**池内 11 弹**画（Lead 已认可）。
- **纪律（本轮真踩过）**：共享工作树**禁** `git clean` / 按 `git status` 扫荡删除 / `checkout --`；
  新文件**尽早 `git add`**；临时脚本只写 `%TEMP%`；**同一个文件不要同时派给两个人** —— 本轮
  `tests/test_fig3_web.py` 与 `tests/test_four_blocks.py` 因授权重叠被覆盖过 A 组 skip，由 Lead 对账恢复。

### Static 分支：第三轮（2026-10-05）—— `file://` 双击 + StatShark 式弹池

- **`file://` 双击报"目录没读到"的根因**：**浏览器禁止 `file://` 下 `fetch()` 读本地文件**（按跨源拦掉），
  不是文件缺失。修法：组装**同时**写 `catalog.json`/`notes.json`（托管用）与 `catalog.js`/`notes.js`
  （`window.__CATALOG__` / `window.__NOTES__`；`<script src>` 在 `file://` 下是允许的），
  页面 `app.js::poolLoadData()` **先全局、缺哪一半才为那一半发一次 fetch**。
  ⚠ **静态站验收必须两种形态都测**：`file://`（双击）与「上层目录起 `http.server`、页面在子路径」
  （GitHub Pages 项目页形态）——只测一种都会漏。
- **弹池 UI 改 StatShark 式**（用户口径 + 三张参考截图）：搜索框**键入即筛** → 点候选高亮成当前选中
  （＋ 未选中时 disabled）→ **右侧 ＋** 加入 `#poolpicked`「已选导弹」→ 每条**左对齐 + 右侧红色 ✕** 删除；
  加入后清空选中（一次一条）。候选**左对齐**、名字取 `full_name`（与 `native` 相同则 `native`）、尾部换行
  （原来是右对齐、名字被裁成 `atam_m…`）。保留「仅 11 弹 / 全选可算 / 清空」、计数、`unsupported` 置灰 + `reason` 悬停。
- 判据：`tests/test_static_pool_page.py` **20 条**（四件事各一段 + 左对齐/`full_name`/CSS 断言 + **变异反证**：
  搜索・＋・候选行・✕ 任一绑定拔掉都必须被抓到）；`file://` 侧两条 **node 桩 DOM 行为探针**
  （全局在 ⇒ **零 fetch**；拿掉脚本且无全局 ⇒ 恰好两次 fetch + 提示 + **静态图仍在、不白屏**）。
- 提交：`b9216e3`（静态托管版首版）+ `c5d5438`（`file://` 修复 + StatShark 弹池）；`-k static_pool_page` 20/0、
  `-k static_site` 19/0、全量 **590 通过 / 27 跳过 / 0 失败 / 617**；产物 `build/site-app/` = **19 文件 / 1126 KB**。
- ⚠ `FORBIDDEN_IN_APP` 那张"服务端占位符"清单**不要再把新全局名（`__CATALOG__`/`__NOTES__`）列进去**
  —— 本轮 Lead 自己踩过，闸门当场拦下（它是对的）。

### Static 分支：第四轮（2026-10-05）—— 图3 角部红绿光晕回补

- 用户口径：**"图3 加上原有的红绿标出好区、坏区，这肯定是能静态的"** —— 对：光晕是**纯几何 + 常量**
  （好角 = 三轴 `max` 的角、坏角 = 三轴 `min` 的角；我们三根轴都是"越大越好"），**不依赖求解器**。
- 实现：从 `git show 886eccf:src/missile_sim/webui_static/fig3.js` **逐字抽出** `FS_HALO` 几何段、`haloWeight`
  （`1 - d/radius` 的幂律）、`haloColorAt`、`mixRGB`；角判定按轴口径写死（每角 3 块面 = 6 块）；
  颜色/参数改从 `fig3.css` 的 `--fig3-halo-*` 变量取（`fig3.js` 零颜色字面量），绘制顺序 = 盒子 → 光晕
  （`depthMask(false)` 夹住）→ 点/标签。
- **`FIG3_HALO_ALPHA` 0.32 → 0.60**（`figures` 与 `fig3.css` 同步，判据是"两边逐值一致" + **可辨区间 0.45~0.80**）：
  0.32 时角色叠色 ≈ `(229,220,218)` vs 白底 `(247,248,249)` ⇒ 肉眼不可辨；0.60 才看得出"好区/坏区"。
- ⚠ **本轮真正的坑（务必记住）**：静态化收尾时跑过一次**"清掉含『光晕』字样的死注释"**，把顶点着色器里
  那一行 **`v_world = a_pos;`（代码行，行尾注释里正好有"光晕"二字）连行删了** ⇒ 片元着色器读到未定义值(=0)
  ⇒ `alpha ≈ 0.0035`，光晕几乎全透明（只剩盒子顶边上方一条淡黄残值），而**所有数值判据都照过**。
  ⇒ **纪律**：清理只许删**纯注释行**（整行以 `//`/`/*` 起头），**禁止按注释里的词删代码行**；
  任何清理后必须跑一遍**真浏览器成像验收**（数值判据抓不到"声明了 varying 却忘了赋值"这类错）。
- 判据（`tests/test_fig3_static.py` **10 条**）：几何 6 块面贴两角、衰减单调、绘制顺序早于点、
  色源与 `figures.FIG3_HALO_*` 逐值一致、**`v_world` 必须被赋世界坐标且 FS 必须真的用它**、
  **alpha 落在可辨区间**、交换 good/bad 的**反证**必红。
  ⚠ 别再加"光晕 AABB ⊆ 盒子 AABB"这类判据 —— 光晕顶点本就构造在 ±0.5（与盒子同一空间），**会空过**。
- 验收（Lead 亲看原 PNG，不看缩略图）：`file://` 双击形态与上层目录 http 形态，**左上角绿、右下角红**、
  色块在盒子剪影之内、点/标签不被压；切跨界 3 枚弹光晕跟着盒子重算；`/api` 请求 0、控制台 0 错。
- 已知遗留：盒子**顶边上方**仍有一条**淡黄细条**（红绿同一处各取到小权重混成黄，疑似远端角面片近乎侧视时的插值残差），待另案。

### Static 分支：第五轮（2026-10-05）—— 刻度引擎 + 等 n* 线 5~50 G + 弹池提示一次性 + 图3 刻度数字

- **统一刻度引擎**（用户：「两张图的坐标轴分辨率自适应行为存在差异」）：一套规格 `axis_ticks()`（Python，权威）
  与 `F.ticks()`（JS）管六个轴；改前 12 组主刻度格数 2~38（差 19 倍）⇒ 改后 **6~9（差 1.5 倍）**；
  `xlim/ylim` 一个字未动（仍与 `--axes` oracle 逐值相等）。判据：跨度阶梯 1e-4…1e4 + **两图一致性** + 图3 三轴同实现 + 反证。
- **等 n* 线 14~20（7 条）⇒ 5~50 G（10 条）**（用户：「加别的导弹后等 n 线不够用了，从 5G 到 50G 吧」）：
  `figures.BG_NSTAR_LEVELS=(5,10,…,50)`、`BG_NSTAR_LABEL_STEP=10.0`（只给 10 的整数倍打标签）；
  `payload.style.nstar_label_step` 同源下发 ⇒ **页面与制品同一套标签规则**（此前页面 10 个标注 / 制品 4 个 ✗）。
  ⚠ **5G/10G 在默认 11 弹池下整条落在轴框下方**（默认 ginv 窗 0.010066~0.019594，n*=10 只有 0.004257~0.006387）
  —— 这是「轴随弹池自适应」的几何必然，不是漏画（判据已钉住该行为，免得以后被当 bug 修）。制品：图2 四件换字节。
- **弹池记忆提示改「只在打开时一次性」**（用户：「实时加弹『已恢复你上次的弹池』仍会显示，并非仅开启时显示；旁边的回到 11 弹也去掉」）：
  `poolRestoredOnce()` 只在 boot 算一次；任何改变选择的用户动作经 `poolSet(..., user=true)` ⇒ `poolHideRestored()` 立即收掉且本次会话不再回来；
  **删掉** `poolResetTo11()` / `poolClearStore()` / 页面上的「回到 11 弹」（否定判据防回归）。
- **图3 刻度数字回归**（用户：「图3 的坐标轴空有刻度没有数值」）：静态化删「响应驱动路径」时把 `placeTicks()` 整块删了
  ⇒ `buildBox` 仍有 `ticks[]`，所以刻度线在、数字没生成。已补回，文本一律取自 `FIGS2D.ticks()` 的 `label`（fig3.js 零第二份格式化）；
  两形态各 21 个刻度数字节点、逐字相同。
- ⚠ **本窗口的一次行尾事故（务必记住）**：`src/missile_sim/bg.py` 被**整文件改成 CRLF**（`git diff --stat` 437/433 而 `-w` 只有 6/2），
  疑因「用 Windows 文本模式写源文件」（`Path.write_text()` 不带 `newline=""`）。已只做 CRLF→LF 修回（内容零改动）。
  纪律：**改任何源文件后用 `git diff --stat` 对比 `-w --stat`**；临时改写除 sha256 外**必须再断言 `CRLF==0`**（或直接与 `git show HEAD:` 比对字节）。
- 判据合计：`-k figs2d` 13/13、`-k fig3_static` 13/13、`-k grid_axis` 21/21、`-k figures_bg` 21/21、`-k bg` 133/0/2、
  `-k static_pool_page` 26/26、`-k static_site` 19/19、`-k webui` 62/0/21；全量 **611 通过 / 27 跳过 / 0 失败 / 638**。


### Static 分支：第五轮补（2026-10-05）—— 等 n* 层再改为 12~20 逐 1G（共 17 条）

- 用户口径：12G 到 20G 更密、按原来 1G 的密度，其余过渡由我方定。
- 定稿层集合（figures.BG_NSTAR_LEVELS，共 **17 条**）：**12~20 逐 1G**（9 条，关心弹最集中的带）；
  <12 只留 5 与 10（弱弹区，gamma 正比于 n*^2 使低端线本来就稀）；>20 每 5G（25,30,35,40,45,50，越往上越散、疏而不糊）。
- 图例仍现算，得「等 n* 线（5~50 G，共 17 条）」；BG_NSTAR_LABEL_STEP = None（每根可见线都打标签：
  用户实测「除了 20G 都看不到对应的 G 值」⇒ 放开全打），摆位走 figures._place_nstar_labels() 的像素级贪心避让
  （先量真实 bbox、最受约束的线先放、沿各自直线错位、两两留 3 px、绝不丢标签）。
- 默认 11 弹池下实际可见 8 条（13~20）、标签 8 个：n*=5/10/12 整条在轴框下方；n*=25~50 整条在框上方
  （它们 β 约 946~1841 处就穿出上边框，而弹池 β 下界 2500）。三窗可见集：默认 8 / 全目录 15 / 单弹 2，
  由 test_visibility_is_a_real_segment_rectangle_intersection 钉住。
  ⚠ 更正：本节初稿曾写「可见 14 条、标签 4 个 / 步长保持 10.0」—— 那是把框上方的 25~50 误当可见后的口误（2026-10-05 当晚更正）。
- 历史：参考图 7 条（14~20）→ 每 5G 共 10 条（5~50）→ 本 17 条。制品：图2 四件再次换字节（refresh_products.py，figures_repro 7/7）。


### Static 分支：第六轮（2026-10-05）—— 网页文案第一轮 + 预设数据驱动 + 已选列表全展开

- 用户口径（附截图）：主标题「导弹包线图 —— 对比弹池」⇒「导弹远射性能量化对比」；删标题下整行副标题与左栏两行说明；
  「已选导弹（三张图就画这些）」⇒「已选导弹」；「仅 11 弹」⇒「仅主动弹」（**用户拍板：点下去仍是原来那 11 枚**，
  不是「所有 ARH 可算弹」）；「已选导弹」列表**去掉自身滚动条**（删 max-height/overflow，自然高度全展开，滚交给左栏）。
- **预设按钮改数据驱动**：`catalog_payload()` 出 `presets`（`{label, keys | 过滤条件, hint}`；数组=key 清单、对象=过滤条件），
  壳只遍历渲染 ⇒ 用户下次加「仅红外弹」= 加一条数据 + 一条判据，结构不动。
- ⚠ **一条「判据抓不到、浏览器抓到」的 bug（教训）**：真 DOM 的 `children` 是 HTMLCollection（**没有 `forEach`**），
  而 node 桩把 `children` 做成了数组 ⇒ 桩里绿、浏览器里 `poolPresetChips(...).forEach is not a function`。
  修法两件一起：代码改 `Array.prototype.slice.call(box.children)`；**桩加固**成「无 forEach 的类数组」且 `textContent` 置空会清空子节点。
  纪律：**桩要模仿真 DOM 的不友好之处**（缺 forEach、textContent 清子节点），否则桩绿浏览器红。
- 判据：`-k static_pool_page` 31/31（含被删文案的否定判据 + `presets` 结构判据 + 无独立滚动条及两条反证）；全量 621/28 跳过/0 失败/649。
- 线上复验（GitHub Pages）：新主标题在、旧标题/副标题/「三张图就画这些」/旧按钮 `pool11` 全无、`presets` = 仅主动弹(11 枚)、
  `#poolpicked` 不再有自身规则。⚠ 我验的一次「左栏说明还在」是**误报** —— 命中的是图3 那段另一句话（`左边选中哪几枚`），不是被删的那条。


- **补（2026-10-05 晚）**：标签页 `<title>` ⇒ 只写「导弹远射性能量化对比」（不带 `（ΔV–β / β–ginv / ΔV–β–ginv）`）。
  以及**存到空池视同没存**：`app.js` 的首帧条件加 `saved.length > 0` ⇒ 点过「清空」再刷新，首帧不再写「已恢复你上次的弹池 0 枚」。
  判据加「`<title>` 只许新名、且与 `<h1>` 一致」与「四态（含存过=空 ⇒ 不亮）」；空池那条配了**真代码变异反证**（把 `saved.length > 0` 改成 `true` 后必须红）。


## 7. 能否「实时对齐上游仓库最新数据」—— 2026-12-04 实测结论

> 用户问：静态站能不能不等重新构建，就跟着 War-Thunder-Datamine 的最新提交走？

**结论：能，但要分层看 —— 哪几样能实时跟、哪几样永远跟不了，边界很硬。**

### 7.1 现在这条链路已经在（但被 `lite` 关掉了）

仓库里**早就有**一套「浏览器现拉 Datamine → 本地解析 → 当场算 ΔV/BC/γ/ginv」的实现：
`webui_static/derive.js` + `app.js` 的同意门（`deBoot` / `deAskConsent` / `deRun`）+
`configs/aam_candidates.json`（候选清单，只有弹名与路径，**不含任何参数**）。

它今天是**关着**的，两道闸：

| 闸 | 位置 | 效果 |
| --- | --- | --- |
| `sitebuild.PROFILES["lite"].region_strip` 的 `net` | `derive.js` 的 `#region-net` 整段被剥 | `fetchOne`/`loadPool` 变成「本档位不联网」的桩 |
| `app.js` 的 `deBoot()` | `if (LITEMODE.lite) { ... return; }` | 连许可弹窗都不弹 |

两道一起，才保住「纯静态站零第三方请求」这条硬要求（判据 `-B back end_injection` 里 `fetch( == 0`）。

> ⚠ **2026-12-04 起这条口径已改**：`lite` 也保留现拉实现，但**必须用户点过同意**才发请求。
> 上面两闸里「`derive.js` 的 `#region-net` 被剥」这一条已撤（只剥 `app.js` 那处 fetch 兜底），
> 「`deBoot` 遇 lite 早退」也已删。详见 §7.7 与 `NOTES.md` §56.2。

### 7.2 实测的三件事（都在这台机器上跑过）

**① 数据源可拉、可解析、可算。** `raw.githubusercontent.com` 回 `Access-Control-Allow-Origin: *`
（能跨源读，不需要代理），单份 blkx 约 25 KB，`Cache-Control: max-age=300`。
用 master 的 19 枚候选实跑 `DERIVE.metrics()`：**18 枚逐位等于站上现有数值**，1 枚不同（见 ②）。

**② PL-15 会变，而且是唯一会变的那一枚。** `master` 现在是 **2.61.0.64**，站上是 **2.59.0.28** 的口径：

| 弹 | 站上（2.59.0.28） | 上游 master | 差 |
| --- | --- | --- | --- |
| **PL-15** | ΔV 889.66 / BC 2664.9 | **ΔV 1306.36 / BC 3064.0** | **+416.70** |
| 其余 18 枚候选 | — | — | 逐位相同（差 < 0.005） |

（我还比过全表 168 个预设：**156 个完全一致，12 个变了** —— PL-15 族 2 条 + R-60 族 6 条 + R-73 族 4 条。）
所以「实时对齐」主要的价值就是**跟住那 12 条**，不是跟住全部。

**③ 但 `derive.js` 现在**算不了** PL-15 —— 它明确拒绝 `propulsion*` 多脉冲族。
`mapping.py` 在 2026-12-04 已经支持两族写法（`_stages_from_propulsion`），JS 侧**还没跟上**。
这是**唯一的代码缺口**，不是架构问题：我按同一套逻辑写了个 40 行原型，PL-15 给出
`dv=1306.36 bc=3064.0 γ=92.88 dry=119.0`，与 Python 侧**逐位一致**。

### 7.3 分三档说清楚（能 / 不能 / 有条件）

| 项 | 能否实时对齐上游 | 依据 |
| --- | --- | --- |
| **ΔV / BC / γ / ginv**（三张平面图的坐标） | ✅ **能**（需先补 JS 的两族写法） | 纯算子，输入只有 blkx；实测 19/19 可算、18/19 逐位吻合 |
| **弹名（Python 4 而不是 `il_pyton_4`）** | ✅ **能** | 同一批 GET 多拿一份 `lang/units_weaponry.csv` 即可（已验 101/109 可见条目有名字） |
| **目录条目增删**（上游新增/删除型号） | ⚠️ **半实时** | 目录是构建期冻结的 168 条；上游新增的型号**不会自动出现**。严格做法：另拉一份 `presets.json`/目录树对齐 —— 但那需要 GitHub API，**匿名 60 次/小时**，实测已被限流（`X-RateLimit-Remaining: 0`）。可行替代：`raw` 单文件探测 + 人工/定时同步候选清单 |
| **等时线 / 等时面 / 任意工况轨迹** | ❌ **不能** | 要跑 6DOF 内核（Python + 168 份 blk + 数值积分），浏览器里没有内核；把内核搬进浏览器 = wasm 移植整个求解器 + 仍要下发 168 份 blk（违反「不分发游戏数据」） |
| **机动性能三块图** | ❌ **不能** | 同上，且它还要跑 `maneuver.build()`（本机实测 **380 s**）|

一句话：**「图上的坐标」能实时跟；「跑出来的轨迹」永远跟不了。**

### 7.4 最小可信方案（✅ 2026-12-04 已实施，见 §7.7）

1. **补 JS 的两族写法**：把 `mapping._stages_from_propulsion` 搬到 `derive.js`（原型已验证逐位一致），
   `DERIVE_VERSION` 2 → 3，判据加「PL-15 在 JS 侧也可算且等于 Python」+ 一条反证；
2. **开关留在控制**：`lite` 默认仍零请求；用户**显式同意**后才拉（现在的同意门已经写好了）；
3. **说得清**：页面显示「本页坐标 = 随页发布的 2.59.0.28 构建值」/「= 刚才从 datamine 现拉的 master 值」，
   并**逐枚标出哪些弹是现拉的**（`deApply()` 已经在打 `derived: true`）；
4. **拉不到就如实回落**：`deRun()` 的分支已经齐了（`offline` / `failed` / `ok`），页面不会白屏也不会假装。

### 7.5 代价与风险（决定要不要开之前要认账的）

| 项 | 数量级 |
| --- | --- |
| 首屏额外请求 | 候选 19 枚 × 25 KB ≈ **0.5 MB**（实测 5 份合计 2313 ms，受本机链路影响） |
| 扩到 168 枚 | ≈ **4.3 MB** —— 不建议默认拉全表，只拉候选清单 |
| 上游挂掉 / 被墙 | 坐标回落为构建值 + 一行提示（已有分支）；**不能**保证用户看到最新 |
| 版本漂移 | 上游 master 每天都在动（今天 2.61.0.64）；页面与站上构建值会**长期不一致**，必须逐枚标注来源 |
| 权利 | 仍然**只拉不存、只算不发**，本仓库依旧不分发任何 blk 字节 |

### 7.6 与「静态站复现性」的冲突（这条要提前说）

站上数值目前是**可复现的**（同一份 `results/missile_catalog.json`，判据 `-k catalog` 逐值重算）。
一旦开了现拉，同一天两个人打开同一个 URL 可能看到不同的数 —— 这与「图是快照、可复现」是矛盾的。
折中方案（推荐）：**默认关、用户显式开**，并且开了以后页面上永久显示「已按 datamine 现拉值重算 N 枚」，
没开就显示构建版本号。两种状态都**看得见**，不静默。


### 7.7 已实施：从「默认不拉」改成「同意后现拉」（2026-12-04）

用户口径：「立刻启用链接、只跟坐标即可、忽略版本门禁」。两侧落地，**互不依赖**：

**静态站侧**（`lite` 产物 = `build/site-app` = gh-pages）

| 改动 | 位置 | 判据 |
| --- | --- | --- |
| 去掉 `LITEMODE.lite` 早退：lite 也启动现拉，但**必须先过同意门** | `app.js::deBoot()` | `test_datamine_pull_is_behind_the_consent_gate`（+ 反证） |
| `region_strip` 的 `net` 只剥 `app.js` 的 fetch 兜底，不再剥 `derive.js` | `sitebuild.PROFILES["lite"]` | `test_lite_release_issues_zero_network_requests`（网络面收敛成一处） |
| 真 `loadPool` 返回 `net: true`；壳按 `res.net === false` 严格判定 | `derive.js` / `app.js` | `test_datamine_pull_distinguishes_offline_from_failure`（+ 反证） |
| `stagesOf()` 吃 2.6x 的 `propulsion*` 多脉冲族；干重取末段 `m_end` | `derive.js` | `-k derive` + `test_datamine_consent_probe` 的跨语言对拍 |
| `DERIVE_VERSION` 2 → 3；并发上限 6；结果按清单顺序压实 | `derive.js` | `test_datamine_consent_probe` |

⚠ **2026-12-04 抓到并修掉的静默缺陷**：真实现的 `loadPool` 原来**不带 `net` 字段**，而壳判的是
`if (!res.net)` ⇒ `undefined` 为真 ⇒ **连拉成功也被当成「本页为纯静态版：不联网」**：坐标不更新、页面不报错、
也不白屏。桩返回 `net:false`，所以"不联网"那一档看起来完全正常，把整条现拉链路盖了很久。
现在真实现 `net: true`、壳判 `res.net === false`，并配了反证。

**这台机器起不了浏览器**（Edge `--headless=new` 崩在 mojo 命名管道 `拒绝访问 (0x5)`；
`bsk` 守护进程同样拒绝访问），所以行为判据改成 **node `vm` + 桩 DOM 跑构建产物**
（`tests/_datamine_probe.js` / `tests/test_datamine_consent_probe.py`，4 项）。实测：

| 状态 | 实测 |
| --- | --- |
| 首访（没同意） | 弹窗在、fetch **0 次**、坐标全是构建值 |
| 点「允许并继续」 | fetch **19 次**（= 候选数）、并发峰值 **6**、顺序 = 清单顺序、状态行「已按现拉值重算 19 枚」、PL-15 坐标换成现拉值 |
| 已同意过 | 不弹窗、直接拉 |
| 拉不到 | 「现拉失败：…（三张图仍显示构建期数值）」+ `derive-ver-bad`，坐标退回构建值、不崩 |

⚠ 这是**替代**证据，不是真浏览器：真机渲染、CORS 实际行为、缓存语义仍未在本机验过（待有浏览器时补一次）。

**内核侧**：见 `docs/SOLVER-API.md` §0.2（门禁 → 登记制、`data_version`、`timing_basis`）。
### 7.8 名单从「白名单」改成「AAM 默认放行 + 黑名单」（2026-12-05 用户口径）

用户原话：「测试服更新到新的大版本了，引入了许多新导弹，我想加入黑名单机制即 AAM 默认放行直接计算」。

以前 `configs/aam_candidates.json` 是**手写 19 枚白名单**：测试服一更新大版本，新导弹永远进不来，
而「不在名单里」与「这枚不存在」在页面上长得一模一样。

现在：

| 环节 | 规则 |
| --- | --- |
| 判据 | AAM = 火箭块 `bulletType=aam`，或 `iconType` 含 `air_to_air`（游戏自己的分类字段） |
| 默认 | 判据命中就进候选 —— **不靠人记名单** |
| 例外 | 只写在 `configs/aam_blacklist.json`（每条必须写 reason；支持 `su_r_60*` 这种族匹配） |
| 去重 | `*_default` 孪生只留主名；只有孪生没主名时孪生当代表 |
| 生成 | `python scripts/build_aam_candidates.py --ref <tag>`（`--check` 只核对是否过期，`--summary` 只看统计） |
| 放行 = 算得出来 | 写盘前逐枚 `mapping.blk_metrics()` 验算；有算不出来的就**不写**，把能直接粘进黑名单的条目打出来 |

⚠ **两条口径要分开**（以前混在一起）：

* **算坐标**（远射性能表）：只要火箭块在就能算 ΔV/BC/γ/ginv —— **与制导方式无关**，
  所以半主动雷达弹（AIM-7、R-27R、Super 530D）也算得动；
* **打弹道**（内核仿真）：只认主动雷达（`radarSeeker.active`）与红外（`opticalSeeker`），
  半主动没有照射模型 —— 那是内核 `unsupported()` 自己的事，不用黑名单管。

判据 `tests/test_aam.py`（10 项）钉住：判据与内核 `presets.json` 的 168 条**恰好相等**（同源）、
SARH 只进坐标不进仿真、新弹默认放行、孪生折叠、黑名单必须写 reason、清单可由 `generated_from.ref` 离线复现。

**实测（2.61.0.64 快照）**：扫 714 个 blkx → AAM 161 → 去黑名单 1 条（`uk_fireflash`：推进段用
`impulse.massEnd` 编码，内核 `Engine` 明确不认这组字段）→ **160 枚候选**
（IR 83 / SARH 44 / ARH 28 / 未识别 6），逐枚算得出来。首屏代价约 `160 × 29 KB ≈ 4.6 MB`
（页面同意弹窗按实际枚数报数）。

Python 侧同一条判据：`upstream.register_git_ref(..., aam_only=True)` 只登记 AAM 并减黑名单，
登记的 `seeker`/`resource` 挂在 `solver.PRESET_INFO_EXTRA` 上，`catalog.build(version)`
按**那一版登记过什么**枚举（不再写死内核那 168 条）。

### 7.9 2026-12-06：**现拉退役**（与云端 action 冲突，用户口径）

用户原话：「现拉与自动化 action 冲突了，退役」。

冲突在哪：Actions 现在**每小时探一次上游、变了就重算并发布**（见 `docs/SELFHOSTED-REFRESH.md` §0.5），
所以随页发布的目录/机动数据**本身就是最新上游**。再保留"浏览器现拉"，就变成：

* **两个数据来源**：同一份页面，构建期数据（发布时的上游版本）与现拉数据（用户打开时的上游版本）可能不同；
* **版本漂移**：现拉会让同一个 URL 在不同时间给出不同的数，破坏"图是快照、可复现"（§7.6 说的正是这个）；
* **零请求不再绝对**：首访要过同意门、点同意后 19~173 次请求，与"数据由云端统一发布"重复。

**删除的东西**（都已入库）：

| 文件 | 内容 |
| --- | --- |
| `webui_static/derive.js` | 浏览器端拉取 + 解析 + 推导（整个文件删除） |
| `webui_static/app.js` | `deCandidates/deAskConsent/deApply/deRun/deBoot` 与同意弹窗（约 177 行） |
| `webui_static/index.html` | `<script src="./aam_candidates.js">`、`<script src="./derive.js">` |
| `webui_static/app.css` | `.de-*`（弹窗）与 `.derive-ver*`（版本行） |
| `sitebuild.py` | `derive.js` 进白名单、候选清单生成的两份站点资产 |
| `webui.py` | `CANDIDATES_ASSET` / `candidates_payload_bytes()` / `GET /static/aam_candidates.js` |
| `scripts/verify_derive_reference.py` | 浏览器推导的 Python 对拍参考（随 derive.js 一起退役） |
| `tests/test_derive.py`、`tests/test_datamine_consent_probe.py`、`tests/_datamine_probe.js` | 对应的判据（16 + 4 项） |

**保留**：`configs/aam_candidates.json` 仍是 **Python 侧**登记/构建的输入（见 §7.8），只是不再当站点资产发出去。

**现状**：lite 产物里**一个 `fetch(` 都没有**（数据全部构建期注入），判据
`test_lite_release_issues_zero_network_requests` 现在同时钉"零请求"与"两个资产都不存在"。

