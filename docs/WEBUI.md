# WebUI（本地网页外壳）

面向**改 WebUI 的人**：路由表、静态资源布局、渲染管线、后台任务与轮询、怎么加一个字段/资源/路由、
以及"哪些判据必须跟着改"。业务逻辑一律不在这里 —— 它在 `workflow.py` / `targets.py` / `engine.py`。

启动（只听本机）：

```powershell
python -m missile_sim.webui                     # http://127.0.0.1:8765/
python -m missile_sim.webui --port 0            # 端口交给系统分配（测试就这么干）
python -m missile_sim.webui --tier standard --jobs 4 --quiet --no-browser
```

`--host` **默认 `127.0.0.1`**，是"本机表单"不是服务器：没有鉴权、没有 HTTPS、没有并发保护，
**不要**绑到 `0.0.0.0` 或放到公网。免安装分发包里由 `run_ui.py` 起它（见 `docs/DISTRIBUTION.md`）。

## 1. 静态资源布局（2026-10-01 拆分）

首页原来是 `webui.py` 里一个 440 行的 `PAGE` raw string。现在拆成：

| 文件 | 角色 | 由谁渲染 |
| --- | --- | --- |
| `src/missile_sim/webui_static/index.html` | 页面骨架 + **服务端占位符**（`__SOLVER__` / `__FIELDROWS__` / `__TRAJROWS__` …）+ **内联 boot 数据**（`var DEFAULTS = …`） | `render_page()` 每次请求替换占位符 |
| `src/missile_sim/webui_static/app.css` | 全部样式 | **不渲染**，`GET /static/app.css` 直发字节 |
| `src/missile_sim/webui_static/app.js` | 全部前端逻辑（表单收集 / 轮询 / 结果渲染） | **不渲染**，`GET /static/app.js` 直发字节 |
| `src/missile_sim/webui_static/viewer3d.html` | 图4 的 3D 轨迹查看器**整页**（无占位符） | `GET /viewer3d` 直发字节（**不**进静态白名单，见 §8） |
| `src/missile_sim/webui_static/viewer3d.css` / `viewer3d.js` | 3D 查看器的样式与逻辑（手写 WebGL2） | **不渲染**，`GET /static/viewer3d.*` 直发字节 |
| `src/missile_sim/webui_static/fig3.html` | **图3** 的交互式三维散点**整页**（无占位符） | `GET /fig3` 直发字节（**不**进静态白名单，见 §8） |
| `src/missile_sim/webui_static/fig3.css` / `fig3.js` | **图3** 的样式与逻辑（手写 WebGL2：点云 / 单层等时面 / 色标） | **不渲染**，`GET /static/fig3.*` 直发字节 |
| `src/missile_sim/webui_static/sandbox.html` | 空战沙盒（**图4** 回放页）**整页**（无占位符） | `GET /fig4` 直发字节（**不**进静态白名单，见 §8）；旧 `GET /sandbox` 是 302 别名（随下个破坏性版本删） |
| `src/missile_sim/webui_static/sandbox.css` / `sandbox.js` | 沙盒的样式与逻辑（回放条 / 事件标点 / 悬停框，复用查看器的相机与投影） | **不渲染**，`GET /static/sandbox.*` 直发字节 |
| `src/missile_sim/webui_static/versionstore.js` | **数据版本加载器**（P2，2026-12-16）：全站唯一允许 `fetch(` 的文件，只同源按需取 `./versions/<tag>/{catalog,maneuver}.json`，内存缓存、失败回退本地、按实例配色 | **不渲染**，`GET /static/versionstore.js`；已登记进 `WEB_STATIC_ASSETS` 与 `sitebuild.APP_ASSETS` |
| `versions.js` / `versions.json`（构建期**生成**） | 只内嵌版本索引（`window.__VERSIONS__`，schema 2）：`latest_tag` / canonical `versions` / `aliases` / `changes`（每枚弹实际有变化的版本）；版本下拉按 `changes` 过滤，最新名次按 `latest_tag` 的 canonical 判定 | `build_static_app()` 生成；不在白名单（不是源码资产） |

设计口径：

* **boot 数据留在 HTML 里、内联**（`var DEFAULTS = …, PRESETS = …, META = …;`）：前端不用多打一次
  请求，且首屏就是完整的；`app.js` 因此**一个服务端占位符都没有**，可以放心加缓存头。
* **"读得到"与"发得出去"分开**：`read_page_file()` 只负责按名字读（basename 化挡穿越 + 只认
  `.html/.css/.js`），能不能对外发由 `WEB_STATIC_ASSETS` 白名单在**路由那一层**判。
  `index.html` **故意不在白名单里** —— 它带着没渲染的占位符，原样发出去会把 `__DEFAULTS__` 露给浏览器。
  `viewer3d.html`（图4 的 3D 轨迹查看器整页）也不在白名单里，但理由不同：它是**没有占位符的整页**，
  走自己的 `GET /viewer3d`；白名单只放 CSS/JS 这类纯资源，页面数量变了也不用重新解释边界（§8）。
* `render_page()` 末尾用 `TOKEN_RE`（`__[A-Z][A-Z_]*__`）兜底：渲染完还剩占位符就**当场 500**，
  不允许页面静默残缺（这类失败以前只会表现为"某个下拉空的"）。

实测（2026-10-01，本机）：首页响应体 **36350 → 15507 字节**；`webui.py` **2203 → 1780 行**；
`app.css` 2626 B / `app.js` 15678 B（**拆分当时**的字节数；§5/§6 之后又长了，最新看
`git log -1 --stat`）。拆分**逐字节等价**：把拆前的 `render_page()` 产物、按两处替换
（`<style>…</style>` → `<link>`、`<script>` 主体 → boot 行 + `<script src>`)重建成"期望页面"，
与拆后的产物**完全相同**（唯一故意的内容改动是修掉页面里手写的 markdown 星号，见 §4）。

> **图3**（β–ginv–ΔV 交互式三维散点）走的是与查看器**同一套形态**：整页 `fig3.html`（**不**进
> `WEB_STATIC_ASSETS`，由 `GET /fig3` 直发字节）+ 白名单里的 `fig3.css` / `fig3.js` +
> 只读产物的数据层 `fig3.py`（`GET /api/fig3/<id>`；**老 `/api/fig4/<id>` 原样兼容**，
> 由 `-k fig4` 的一条判据钉住）。口径、契约与判据见 `docs/FIG3.md`，本文只登记它的路由与静态资源。

> **图4 空战沙盒**（独立成回放页）同样：整页 `sandbox.html`（**不**进白名单，由 `GET /fig4` 直发字节）
> （旧 `GET /sandbox` 302 → `/fig4`）+ 白名单里的 `sandbox.css` / `sandbox.js` + 数据层 `traj3d.build_replay()`
> （`GET /api/sandbox/<key>`）。口径、事件表、悬停字段与"没有值"的三种渲染见 `docs/SANDBOX.md`。

## 2. 路由表

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/` `/index.html` | 首页（`render_page()`） |
| GET | `/healthz` | 存活探针 + `targets` 是否可用 |
| GET | `/progress/<id>` | 任务快照（前端轮询它；`poll_ms` 来自配置，默认 500） |
| GET | `/static/<name>` | 各页自己的 CSS/JS，**白名单** `app.css` / `app.js` / `viewer3d.css` / `viewer3d.js` / `sandbox.css` / `sandbox.js` / `fig3.css` / `fig3.js`（页面走各自路由，见 §1） |
| GET | `/viewer3d` | **图4** 的 3D 轨迹查看器整页（`viewer3d.html`；数据由下一条接口喂，见 §8） |
| GET | `/api/viewer3d/<job_id>` | 已跑完的**图4**任务 → 查看器 JSON（默认 800 点、`?points=` 可覆盖；**不解算**） |
| GET | `/sandbox` | **302 → `/fig4`**（别名，随下个破坏性版本删） |
| GET | `/api/sandbox/<key>` | 沙盒数据 JSON（图4 回放）：时间轴 / 事件表 / 双方逐点读数 / 轴刻度 / 悬停字段契约（`key=default` 或 `?tag=` 取仓库产物，否则当任务 id） |
| GET | `/fig4` | **图4 空战沙盒**整页（`sandbox.html`；`?tag=` / `?job=` / `?bg=transparent`） |
| GET | `/api/fig3/<tag_or_job_id>` | **图3** 的立方体 + 逐列拟合 + 判别量 → 前端 JSON（`<id>` 既认任务 id 也认产物 tag；**只读产物、不解算**）；老 `/api/fig4/<id>` 原样兼容 |
| GET | `/api/fig3/<tag_or_job_id>/layers?missile=<key>` | 单枚弹的**全部 13 层**等时面（扁平顶点/索引，一次给全 ⇒ 滑块拖动**零请求**）；**缓存没命中就起后台任务**，先回 202 `scanning: true` + `retry`（见 §9） |
| GET | `/figures/<name>` `/results/<name>` | 产物图片 / CSV / JSON，只在 `static_roots()`（`figures/`、`results/` + 配置里的目录）里按 **basename** 找 |
| POST | `/api/single` | 单工况同步求解（表单 → `Scene` → `solver.run`），返回 JSON |
| POST | `/api/submit` | 提交后台任务：`kind=scan`（扫描）/ `kind=plot`（只出图），`figure=plane/bg/traj/fig3/both/**all**/four`（**`all` 是 `four` 的别名**，入口照收，见 §9） |

静态路由一律"文件名 basename 化 + 必须落在允许目录内"（`_is_inside`），所以 `/figures/../../x`
在路由层就 404，不会走到文件系统。

## 3. 后台任务与轮询

`JobStore`（`jobs.submit(kind, work)`）在后台线程里跑 `workflow.run_*`，`Job.snapshot()` 给出
`state` / `percent` / `done` / `total` / `result` / `error`；前端 `startPoll(id, title)` 按 `META.poll_ms`
轮询 `/progress/<id>`，进度条与"第几个工况"都来自这里。任务失败时 `error` 会**回显到页面上**，不是静默。

⚠ 测试里 `cache: false` 是刻意的：缓存命中会让 `Engine.many` 一次进度回调都不发，进度永远停在 `0/0`，
看起来像"扫描坏了"（见 `tests/test_webui.py` 顶部注释与 `NOTES.md`）。

## 4. 改 WebUI 时的判据（别只改页面）

* **加/改一个表单字段**：改 `webui.py` 里的 `Field` 列表（`PRIMARY_FIELDS` / `ADV_FIELDS` /
  `BG_FIELDS` / `TRAJ_FIELDS`）就会被 `_field_html()` 渲染成一行，**不用动 HTML**。
  同时要过的判据：`-k printed_text`（`hint`/`label` 里不许有 markdown 星号）、
  `tests/test_webui_traj.py::test_page_exposes_the_trajectory_fields`（`data-field` 与标签真的在页面上）、
  `tests/test_form_dirty.py::test_dirty_covers_every_field_of_every_preset`（手改字段要能上报）。
* **加一个静态资源**：写进 `webui_static/`，把名字加进 `WEB_STATIC_ASSETS`（含 content-type）——
  不加就 404（fail-closed）。
* **文案不许带 markdown 星号**：`figures._plain()` 只兜"出图"那条路径。页面侧现在有
  `tests/test_webui.py::test_webui_page_shows_no_markdown_stars`：**渲染出来的 HTML 里 `**` 计数必须为 0**；
  `app.js` 里允许 `**` 存在于 `//` 注释中（不渲染给用户），其他位置一律判失败。
  这条判据是 2026-10-01 拆资源时补的 —— 当时在 `index.html` 里抓到一处手写的 `**不解算**`，
  浏览器上原样显示星号，而 `-k printed_text` 只看 Python 那侧的字符串，看不到页面里手写的提示。
* **改 JS 的位置要跟着改测试**：前端源码从 `webui.py` 搬到 `app.js` 后，
  `test_form_dirty.py::test_front_end_reports_dirty_fields` 与
  `test_webui_index_200` 里"前端轮询 `/progress/`"的断言改成扫**浏览器真正收到的那份 JS**（比扫源码更强）。

覆盖这一层的测试：`-k webui`（**83 项**，真起服务 + `http.client`，含图2/图3/图4 端到端、静态资源白名单、
3D 查看器的页面/接口/静态资源）、`-k four`（**15 项**，一次提交出四块：逐块台账 / 沙盒先落地 / `all`≡`four`）、`-k sandbox`（29 项，沙盒数据层 + 路由 +
白名单）、`-k viewer3d`（12 项，上一条里那 12 项，另有跟手数值自检）、
`-k form_dirty`（12 项）、`-k printed_text`（1 项）。

## 5. 输入体验（2026-10-01）：错误按字段归位 + 记住上次输入

### 5.1 `field_errors`：把"给人看的话"折成"给框用的键"

失败响应原本只有 `{"ok": false, "errors": ["…"]}` —— 纯字符串，前端只知道"有个错"，
不知道该给哪个框标红。现在**新增**一个键（`errors` 原样保留，向后兼容）：

```json
{"ok": false,
 "errors": ["想定解析失败：range_m 需要数字，收到 'abc'"],
 "field_errors": {"range_m": ["想定解析失败：range_m 需要数字，收到 'abc'"]}}
```

归位规则在 `webui.field_errors()`：**先认 label**（长 label 优先），认不出**再认字段名**且必须
**词边界**匹配。放在服务端而不是前端 —— 规则只该写一份，而且 Python 侧能测。

⚠ **两个坑（都踩过）**：

* **字段名可能在句子中间**：真消息是 `想定解析失败：range_m 需要数字，收到 'abc'`，而第一版规则
  只认"名字在开头"，于是"消息条有字、红框没有"。**别拿自己编的样例消息写规则** ——
  手编样例让 Python 测试全绿，真浏览器一跑就露馅（见 `NOTES.md` §25）。
* **字段名互为子串**：`alt_m` 是 `target_alt_m` 的后缀，直接 `name in text` 会把敌机高度的错算到
  载机高度头上 —— 归错比不归更糟（会让人去改一个没问题的框）。用
  `(?<![0-9A-Za-z_])name(?![0-9A-Za-z_])` 卡词边界。

前端只做三件事（`app.js`）：`showFailure()` 把 `errors` 打到消息条、把 `field_errors` 交给
`markFieldErrors()` 上色（红框 + 框下红字），并把**第一个**出错的框滚到眼前、`focus()` 进去；
用户一改动那个框就清掉它自己的红框与提示（别的框留到下次提交，免得别的错突然消失）。

### 5.2 记住上次手改的输入

`localStorage` 键 **`missile-sim:form`**，存 `collect()` 的整份表单（含 `_dirty` = 手改字段清单）。
加载时 `restoreLocal()` **只回填手改过的字段**，并照存下来的 `_dirty` 重新标成 dirty
（程序性赋值不算手改，所以必须补标）；全是默认值就**不打扰**，不弹"已恢复"。
按钮**「忘记上次输入」**（`#forget`）清掉这份记忆。语义与后端一致：手改 = 覆盖预置。

### 5.3 判据

* 归位规则：`test_webui_field_errors_only_claims_what_it_can_name`（含真消息 + 词边界）、
  `test_webui_400_maps_errors_to_the_field`（**非数字**与**越界**两条路的文案不一样，都要过）。
* 前端钩子：`test_webui_page_exposes_input_experience_hooks`（函数名 / 类名 / `localStorage` 键名）。
* ⚠ JS 行为在这套测试里**跑不起来**（无浏览器、无 node）：钩子只能钉住契约名，
  **真实行为必须靠浏览器实测**（做法与实测结论见 `NOTES.md` §25）。

## 6. 亮色主题（2026-10-01）

用户定：**背景改亮色**（参考白底工程工具风，如 `jari-aerospace.top`）。实现就是 `app.css` 顶部那组变量：

```css
--bg:#f5f6f8  --card:#ffffff  --field:#ffffff  --line:#d8dce1  --fg:#1f2933  --dim:#5b6672
--accent:#1f6feb  --warn:#9a6700  --err:#c9252d  --ok:#1a7f37    /* + color-scheme:light */
```

* ⚠ **`color-scheme:light` 不能漏**：它决定**表单控件与滚动条**的配色。只把背景刷白而漏掉它，
  `<select>` 下拉与滚动条还是深色（既难看又难查）。判据 `test_webui_theme_is_light` 钉着它。
* 想回深色就改这几个变量（旧值：`--bg:#0f1419` / `--card:#171d26` / `--line:#2a3441` /
  `--fg:#e6edf3` / `--accent:#3fb950`；输入框与 `pre` 另有几个硬编码的深色值，见那次提交的 diff）。
  但那条判据**明确写着"深色底不该还在"** —— 主题是产品决定，改它时要连判据一起改，不能被悄悄改回去。
* 出图产物本身是**白底**的，亮色页面与它们更合（深色页面上贴一张白底 PNG 很扎眼）。
* 3D 视图（图4 预览 / 将来的可交互 3D）**跟随亮色**：背景浅色或透明，轨迹沿用现有配色 ——
  这条已作为硬需求通知 3D 线（见 `docs/RESTART-PLAN.md` §13.3 与 `NOTES.md` §25）。

## 7. 参考站实测：StatShark（2026-10-01，用户推荐）

用户给的第二个参考站是 <https://statshark.net/>（做 War Thunder 数据统计的网站），
理由是"前端优良示范"。**它不是印象派参考，实测过**：抓了它的样式表与两个页面（证据见 §7.4）。
它的 **导弹计算器** 页和我们是**同一个领域**（左边填发射参数、右边出弹道曲线），
所以它的信息组织方式可以直接照抄。

### 7.1 它是什么做的（技术指纹）

| 维度 | 实测 | 对我们的意义 |
| --- | --- | --- |
| 框架 | **Angular Material**（CSS 里 `--mat-*` 变量 **2769** 条，Zen 于一个 `:root`） | 它是**重框架 + 重设计系统**路线；我们**不能**跟 |
| 样式体积 | 单个 `styles-2SGSLABJ.css` **213 KB** | 我们的 `app.css` 是 **~3 KB** —— 这是"免安装、离线、单文件"的优势，别丢 |
| 字体 | `Roboto` / `Material Icons` / `Font Awesome` / 自定义字体 | 要联网或带字体文件；我们用系统字体 + 少量内联 SVG |
| 图表 | **Plotly**（DOM 里有 `plotly-logomark` 链接） | 已被 3D 线否决（内联 JS 4.8 MB）；我们自己画 SVG/canvas |
| 主色 | `#3f51b5`（Material indigo）+ `#ff4081`（pink A200）= **Angular Material 默认主题**，没另起配色 | 参考站自己也**没有**做花哨配色：**克制**才是那个"优良示范" |
| 深/浅色 | `#fafafa`（亮面）与 `#303030`（暗面）两套 + 顶栏 `dark_mode` 切换 | 我们的亮色定案与它同类（浅灰底 + 白卡片），说明方向没错 |
| 圆角/阴影 | 圆角主要 **4~5 px**（不是大圆角）、阴影走 Material elevation | 我们现在的 6~8 px 圆角略"软"，要更像工程工具可收到 4~5 px |
| 其他 | Cloudflare（`cdn-cgi`）、Vite 风格 `chunk-*.js` 分包、自建 API（`/api/missiles/versions`） | 它也把数据层 API 化了 —— 和我们 `docs/SOLVER-API.md` 的思路一致 |

### 7.2 它的信息组织（这才是要抄的部分）

1. **两栏：左窄参数栏（可折叠，`chevron_left` 收起）+ 右宽图表**，图表占满剩余空间；
   我们目前是**单列**，图被压在小卡片里 —— 这是第 3 阶段第 1 个要改的。
2. **表单：label 在上、值大一号、浅填充 + 底边线**（不是四周描边的盒子）；
   一节一个小标题（`发射参数` / `图表设置`），一组一个"配置"。
3. **预置工况是按钮网格**（`短程（红外）` / `远程（主动雷达制导）` / `机动性` / `自定义预设`），
   点一下**直接改表单值**（实测：点"短程（红外）"把 `发射高度` 从 3000 改成 200）。
   我们是 `<select>` 下拉 —— 按钮网格更快、更能一眼看全。
4. **图表设置面板把"画什么"交给用户**：`过滤 Y 轴元素`（多选）、`动画速度`（1 倍）、
   `显示飞行标签`（勾选）、`标签元素`。我们目前是固定输出。
5. **回放动画**：它有"动画速度"，配合"显示飞行标签"就是在图上放弹道动画 —— 对**图4（空战沙盒）**
   特别合适，而我们的 `PathSchedule.samples()` 已经能给出逐点数据。
6. **整站 i18n**（右上角语言选择器，实测整页中文）。
7. **页脚 IA 完整**：`服务条款` / `隐私声明` / `常见问题` / `更新日志` / `法律声明` / Discord ——
   开源发布前正好需要这几样（我们只有 README）。
8. **404 也做成卡片**（大号蓝字 + 说明 + pill 按钮），不是一行裸文本。

### 7.3 抄 / 不抄（结论）

**照抄（低成本高收益，进第三阶段待办）**

1. 两栏布局 + 参数栏可折叠（左窄右宽，图占满）；
2. 预置工况改成按钮网格（替掉 `<select>`）；
3. 图表设置：Y 轴量过滤（我们 `ALL_FIELDS` 41 个字段里的轨迹量）+ 显示标签开关；
4. 图4 回放动画（播放/暂停 + 速度档）；
5. 页脚 IA（许可 / 隐私 / 更新日志 / 问题反馈）；
6. 错误页（404/500）做成卡片，带"回到首页"。

**要想清楚再做**

7. i18n：开源后是刚需，但手写全站的文案会成倍增长。**先做"文案集中"的准备动作**
   （把散在 `webui.py` / `app.js` 里的中文字符串收成一张表），不立刻上双语。
8. 大表格密度（它的"全服载具数据"是典型密集表格）—— 我们的 `report.py` 对比表可以借，
   但先量最宽一行的实际像素宽，别让横向滚动条成为默认体验。

**坚决不抄**

9. **任何前端框架**（Angular/Vue/React + 组件库）：它的 CSS 213 KB / 2769 个变量就是代价。
   我们是"纯标准库 + 离线免安装"，引框架等于把这个优势送掉（3D 线已实测手写 WebGL 只要 28 KB）。
10. **Plotly**：内联 JS 4.8 MB（`docs/FIG3D-FEASIBILITY.md` 里有否决依据）。
11. **Roboto / Material Icons / Font Awesome**：要联网或带字体文件；我们可用系统字体 + 内联 SVG 图标。

> 一句话：**抄它的"信息组织与交互"，不抄它的"技术栈与体积"。**
> 它的配色克制（默认 Material indigo，没有花哨渐变）恰好印证了我们亮色主题定案的风格取向。

### 7.4 证据与复现

| 证据 | 怎么复现 |
| --- | --- |
| 样式表（213 174 B，2769 个变量） | `.tmp_test/statshark.css`（已 gitignore）；`Invoke-WebRequest https://statshark.net/styles-2SGSLABJ.css`（**`web_fetch` 工具会拒绝该域名** —— 它被判成非公网 IP，用本机 pwsh 直连可拿到） |
| 首页/登录页、导弹计算器页、404 页 | 浏览器打开 <https://statshark.net/>，点左上 `☰` → `导弹计算器`；未登录也能用（它自己在登录页写明"查看玩家数据无需登录"） |
| token 统计（颜色/圆角/字体频次） | 对下载的 CSS 做正则分组统计，见 `NOTES.md` §26 |
| ⚠ 版权 | 只是**阅读参考**，页面上没有抄任何代码/文案/色值资产；**不要把它的截图提交进仓库**（讨论用截图只留在本机） |

## 8. 图4 的 3D 轨迹查看器（2026-10-01）

把 `3d-viz` 分支上那份**手写 WebGL2** 的尖刀稿（`spikes/fig3d/fig3d_viewer.html` @ `d05ad72`）
产品化：首页结果面板里内嵌一个可拖拽的 3D 轨迹 + 一个「在新标签页打开」。

### 8.1 三个文件 + 两条路由

| 文件 | 角色 | 由谁渲染 |
| --- | --- | --- |
| `src/missile_sim/webui_static/viewer3d.html` | 查看器**整页**（没有服务端占位符：job/点数/底透明度都从 `location.search` 读） | `GET /viewer3d` 直发字节 —— **故意不进** `WEB_STATIC_ASSETS` |
| `src/missile_sim/webui_static/viewer3d.css` | 亮色 chrome（`#f7f8f9` 底 / `#1f2933` 字 / `1px #d8dce1` 线） | `GET /static/viewer3d.css` |
| `src/missile_sim/webui_static/viewer3d.js` | 全部前端逻辑（数学 / 着色器 / 相机 / 交互 / 装配） | `GET /static/viewer3d.js` |
| `src/missile_sim/traj3d.py` | **数据层**：只读产物 → 查看器 JSON；抽稀；配色 | `GET /api/viewer3d/<job_id>`（懒加载） |

* `GET /viewer3d?job=<id>[&points=800][&bg=transparent]` —— 整页。`bg=transparent` 时页面与画布全透明，
  给内嵌用（宿主卡片兜底底色）；不带就是独立页的亮底。
* `GET /api/viewer3d/<job_id>[?points=N]` —— JSON，缺省 **800** 点、上限 **4000**。

**状态码分开说**（不要都折成 404）：id 不认识 → 404；任务还在跑 / 跑挂 → **409**；
`points` 不合法 → **400**（不静默截断）；任务里没有图3（图1/图2）→ 404 并说清是哪一种。

### 8.2 数据契约（`traj3d.build()`）

```jsonc
{ "ok": true, "job": "<id>", "tag": "default", "points": {"requested": 800, "missile": 800, "target": 800},
  "rows": {"missile": 3322, "target": 3322},
  "missile_name": "PL-12", "hit": true, "t_hit_s": 69.172, "miss_m": null,
  "t_beam_s": 34.458, "anchor": { ... },                       // 开机时刻与反求口径
  "launch": [...], "target0": [...],
  "missile": {"t": [...], "p": [[x,y,z], ...], "split_index": 398,
              "before_color": "#9a9a9a", "after_color": "#4d4d4d"},   // 两段
  "target": {"t": [...], "p": [...]},
  "segments": [{"t0": 0.0, "t1": 8.0, "kind": "straight", "label": "...", "phase": "...",
                "color_key": "grey", "color": "#7f7f7f", "heading0_deg": ..., "heading1_deg": ...}],
  "marks": [{"name": "seeker_on", "t_s": 34.458, "note": "...",
             "target": [x,y,z], "missile": [x,y,z]}],
  "colors": {"segments": {...}, "missile_before": ..., "missile_after": ..., "mark": ..., "hit": ...,
             "miss": ..., "guide": ..., "fallback": ...},
  "axis_note": "x / z 是水平面（航向 0° = +x、90° = +z），y 是高度" }
```

三条口径值得单独记：

1. **坐标**：`x`/`z` 是水平面、`y` 是高度（与 `results/traj_*.csv` 的列名逐字对齐，别把 `y` 当水平面）。
2. **配色全部来自 `figures`**（`TRAJ_COLORS` / `TRAJ_MISSILE_COLOR` / `TRAJ_MISSILE2_COLOR` /
   `TRAJ_MARK_COLOR` / `TRAJ_HIT_COLOR` / `TRAJ_MISS_COLOR` / `TRAJ_GUIDE_COLOR` /
   `TRAJ_FALLBACK_COLOR`）—— 前端一个数据颜色字面量都不写，"沿用配色"这条是**可测**的
   （`tests/test_viewer3d.py` 逐键相等）。
   导弹切成两段是**两个色相**：开机后用静态图同色的 `TRAJ_MISSILE2_COLOR`（紫 `#8e44ad`，不淡化），
   开机前用 `mix_hex(TRAJ_MISSILE_COLOR, #f7f8f9, 0.45)` 的**同色相派生**（深灰向亮底混，表达"未激活"）。
   ⚠ 这两者必须不同：2026-10-02 合并 `3d-viewer` 与 `3d-viz` 时，查看器只取了
   `TRAJ_MISSILE_COLOR`（静态图当时还没第二条曲线），于是静态图是「深灰→紫」、查看器是「浅灰→深灰」，
   **而 `-k viewer3d` 照样全绿** —— 现在那条用例里多了"两色不相等"的回归钉。
3. **`split_index` 按响应里给的那份数算**：`t` 与 `t_beam_s` 都落到 3 位小数，客户端 `bisect` 一遍
   能复现同一个切分点（`t[split-1] < t_beam_s <= t[split]`）。用原始行算会差在 1e-4 s 上 ——
  实测默认工况的真实行 34.4583 与 `t_beam = 34.4583343` 在 3 位小数上相等，契约就不可复核了。

### 8.3 抽稀：**阶段拐点与节点时刻必须留下**

`traj3d.decimate_indices(n, n_max, forced)`：先把 `forced`（每个 `Segment` 的 t0/t1 最近采样 +
每个节点时刻最近采样 + 开机点）拿出去，再在**剩下的**点上等间隔取，总数**恰好 ≤ n_max**。

⚠ 别改成"先等间隔、再补拐点"：返回点数会变成 `n_max + len(forced)`，"默认 800 点"当场失效，
而画面上看不出任何异常。反证在测试里：纯等间隔（老 `make_viewer_data.py` 的做法）**恰好会抽掉**
crank→39 的拐点（`tests/test_viewer3d.py::...decimation_keeps_segment_corners_and_marks`）。

实测（本机，默认工况 3322 行，`json.dumps(separators=(',',':'))`）：

| 点数 | 响应字节 | 说明 |
| --- | --- | --- |
| 800（默认） | **53 201 B** | 首页内嵌的就是它 |
| 1200 | **78 340 B** | `?points=1200` |
| 4000（上限） | 206.8 kB | 原始 3322 行 ⇒ 到顶就是全部点 |

### 8.4 交互契约：「跟手」只有一处符号

拖动 = **抓住物体转**（跟手），不是镜像。判据可复现：

* 符号**只**出现在 `viewer3d.js` 的 `applyDrag()`：`cam.az += dx * AZ_PER_PX;`（`AZ_PER_PX = 0.008` rad/px）；
  全文件 `cam.az +=` 恰好 2 处（另一处是自动旋转 `tick` 的 `cam.az += dt * 0.35;`），`cam.az -=` 一处都没有。
  测试把**注释行去掉**之后数这个数，并且断言 `pointermove` 里没有第二个符号。
* 数值（`?dragtest=200` 会把同一张表打进页面；`tests/test_viewer3d.py` 用 node 跑同一份 JS）：
  1100×700 画布下，拖 Δx = **+200 px** ⇒ 视轴近侧见证点 dx = **+92.17 px**；镜像写法 dx = **−92.17 px**。
  ⚠ 见证点必须落在"物体正对观察者的那片表面"：环绕相机绕 center 转，离轴远的世界点
  （发射点/结束点/最高点）位移方向会**反过来**，它们在自检里只是参考、不作判据。
  ⚠ 尖刀稿自报的是 **+105.3 px**（它那份几何里带了 110°/90° 参考射线，拟合半径更大 ⇒ 视距更远、
  每米像素更多）；两处的**符号**一致，绝对值随视口/拟合半径变 —— 判据钉的是符号与镜像取负，
  数值只给一个宽松带（60~140 px）。

### 8.5 「不解算」怎么钉住

`traj3d.py` **不 import 求解器**；`tests/test_viewer3d.py::...solver_run_is_never_called` 把
`solver.run` 换成一个"一被调用就炸"的桩，然后走**数据层 + HTTP 路由**各一遍；
`test_webui_traj.py` 那条真跑一次的用例里，任务跑完后再取一次查看器 JSON（毫秒级，不是秒级）。

### 8.6 覆盖这一层的测试

`-k viewer3d`（12 项，1.5 s：契约 / 800 与上限 / 拐点保留 / 零解算 / HTTP 状态码分离 / 白名单 /
零第三方与亮色 / 跟手文本判据 / 跟手数值（有 node 才跑）/ `app.js` 内嵌）、
`-k webui`（**83 项**，30 s）里另含真跑一次的 e2e（`test_webui_traj_pinned_t_beam_solves_and_reports_the_hit`
尾部追加的那几条：真解算一遍 → 任务产物喂给查看器 → 800/1200/4001 三种点数 → `/viewer3d` 整页）。
全量：**361 项通过**（本轮之前 349 项，本层 +12；`-k traj` 72 项，因函数名含 `traj` 多收 1 项）。
⚠ 这是**当时（task-12 那一轮）的口径**；2026-10-02 合并五分支后全量已涨到 **402 项**，
`-k traj` 为 **68 项**（见 `NOTES.md` §30.2）。

### 8.7 真浏览器实测（2026-10-01，本机 Chromium / `browser-skill`）

| 项 | 实测 |
| --- | --- |
| 独立页 `/viewer3d?job=<id>` | 200，881 B；无 JS 报错（只有 `favicon.ico` 404）；三维轨迹、网格、坐标轴、图例、6 个节点都画出来了 |
| `?dragtest=200` 页内自检 | `物体近侧表面(视轴) 0px \| +16.8 -16.8 \| +17.9 -17.9 \| +92.6 \| OK`；`弹道最近视野中心点 20px \| +14.6 -14.6 \| +14.0 -14.7 \| +79.3 \| OK`；`DRAG primary_witnesses=2 follow_x_ok=2/2 follow_y_ok=2/2 ok=1`（画布 1348×703，dpr 1.25） |
| 滚轮缩放 / 「复位」 / 「自动旋转」 | 三者都生效；「复位」把视图精确还原到首帧（与首帧截图逐像素同款） |
| 首页内嵌（`figure=traj` 从页面提交 → 结果卡片） | iframe 出现在 `.v3d` 卡片里，顶部有「可拖拽三维轨迹：左键旋转 / 滚轮缩放 / 右键（或 Shift + 左键）平移」+ 右侧「在新标签页打开」；iframe 里渲染与独立页一致 |
| ⚠ 抓到并修掉的一个真 bug | `bg=transparent` 时清屏清成了**「亮底色 + alpha 0」**：WebGL 画布默认预乘 alpha，`RGB > A` 是非法预乘值，合成器把它当半透明暗色 ⇒ **整张图蒙一层灰雾、细线断成点线**（内嵌视图第一眼就能看出来，`-k webui` 完全测不到）。改成透明的清屏值 **(0,0,0,0)**，实测恢复正常。 |

**没做 / 没验**（写清楚，免得下次当成做过了）：

* **真正的鼠标拖拽手势**没有在浏览器里做（`browser-skill` 只给点击/滚轮/悬停，没有 press-move-release）。
  跟手这条链路上，"`applyDrag` 的符号 + 数值"用页内自检（`?dragtest=`）与 node 跑过，
  "pointermove → `applyDrag(cam, dx, dy)`（且没有第二处符号）"用文本判据钉住 —— 中间那段
  **指针事件接线**仍是人眼读代码，没人用真手势走过一遍。
  （**同日已由 Lead 用 `bsk evaluate` 发合成真事件补上，数字见 §8.8**；人手的"手感"仍只有人能给。）
* `-k viewer3d` 里的数值自检**需要 node**；没有 node 的机器会打印一行说明后跳过（文本判据照跑）。
* 查看器**不动**旋钮：点数只吃 URL（`?points=`），页面上没有点数输入框；改点数请直接改 URL。
* 没有做"动画回放/时间轴"（§7 参考站那条"图4 回放动画"仍是待办）。

### 8.8 Lead 外部验收（2026-10-01，与作者无关的一方重跑）

作者在 §8.7 里点名了一条"没人走过"的链路：**真指针事件 → 旋转**。Lead 用 `bsk evaluate` 在真页面补齐，
并且**不采信作者的自检**，另起一套判据（工具留在 `.tmp_test/`，不进仓库）：

| 判据 | Lead 的独立取证 | 结论 |
| --- | --- | --- |
| 判据重跑 | `-k viewer3d` **12/12**（1.3 s）、`-k webui` **55/55**（27.2 s），跑完工作树干净 | 与作者数字一致 |
| 契约 | `/api/viewer3d/<job>` 200、59 847 B、`points{requested:800,missile:800,target:800}`、`missile{before_color:#9a9a9a, after_color:#4d4d4d, split_index:399}` | 两段换色确实进了接口 |
| 拐点保留（比作者更严） | 5 段 × `t0/t1` + 6 个节点 = **16 个时刻**逐个在抽稀后的 800 点里找最近点：最大偏差 **0.007 s**（原始步长约 0.02 s） | 16/16 保住 |
| 点数与上限 | 1200 → 88 186 B / 1200 点；4000 → 238 545 B / **3322 点（原始行数到顶）**；100000 → **400** `points 最多 4000` | 上限不是静默截断 |
| 离线底线 | `/viewer3d` 整页 881 B；扫 `http(s)://` 外链 **0 个** | 无第三方 |
| 静态白名单（裸 socket，绕开客户端归一化） | 13/13：`app.js`(21 326 B) / `app.css` / `viewer3d.js`(30 874 B) / `viewer3d.css` → 200；`index.html`、`nope.js`、**`../webui.py`**、**`%2e%2e%2fwebui.py`**、**`..%2f..%2fREADME.md`**、`APP.JS`、`viewer3d.js.bak` → 404 | fail-closed ✓ |
| **真指针事件（补 §8.7 那条）** | 页面里 `fetch` 同一份数据 → `TRAJ3D.viewer(gl, d)` 起第二个实例 → 对它的 canvas `dispatchEvent` 真 `PointerEvent`（down/move/up）：拖 **+200 px** ⇒ `cam.az` **−1.05 → +0.55（Δ = +1.600 = 200 × 0.008，一位不差）**，**钉死的同一个世界点** `[27233.1, 12041, 4702.1]` 屏幕 x **449.39 → 531.75（+82.36 px，同向）**；再拖 **−400 px** ⇒ Δaz **−3.200**、dx **−163.35 px**（镜像） | 跟手 ✓，走的是真实事件接线 |
| 真页面（不是离屏副本） | 对可见 `#cv` 发 +200 px 拖拽 → 两张截图逐像素比：**3.33%** 采样像素改变，数据色（橙/红/青/蓝，容差 30）质心 **Δx = +152.9 px** | 真页面确实转了、且同向 |
| 入口形态（用户拍板项） | 从页面提交 traj → 结果卡片里 `iframe[src="/viewer3d?job=…&bg=transparent"]`（1013×518）+ `a[href="/viewer3d?job=…"]`「在新标签页打开」（**去掉 `bg`** ⇒ 独立页亮底） | 内嵌 + 新标签页都在 |

⚠ **三条诚实的边界**：

1. 事件是**合成**的（`isTrusted=false`，不是人手），但走的是页面**自己的监听器**。
   `cv.setPointerCapture()` 对合成 pointerId 会抛 `NotFoundError`（控制台可见，`viewer3d.js:480`）——
   无害，因为 `dragging` 在**前一行**赋值（源码顺序即证据）。真手势的"手感"仍只有人能给。
2. **垂向**跟手没能取到有说服力的证据：该轨迹 50 km 长、高 12 km，投影后弹道点几乎全挤在水平中线附近
   （连"最靠上"的点也只离画布中心约 20 px），拖 +50 px（Δel = +0.4，与 `EL_PER_PX` 一致）只让见证点动
   **−0.1 px**，拖 −100 px 动 **+3.22 px**。符号与 three.js OrbitControls 同惯例（`cam.el += dy * EL_PER_PX`
   只有一处定义），但"肉眼能看出随手上跑"这件事**未证** —— 要证得换一个垂向尺度更大的想定，
   或给初始视角加一点俯仰偏置。
3. **验收工具自己也会说谎**（这轮实测到两次，都改掉了）：第一版探针按 `missile: [...]` 取点数
   （实际契约是 `missile: {t, p, split_index}`）⇒ 误报"点数不符"；第一版见证点**每帧重选**
   "离屏幕中心最近的点" ⇒ 量到的其实是两个不同的物体。改成 `s.x / s.y` 并**钉死同一个世界点索引**
   之后结论才成立 —— 所以**先拿旧产物把验收器验出 FAIL，再去信它在新产物上的 PASS**。

## 9. 一次提交出四块（2026-10-03，C2）

用户需求原文（`docs/UX-TARGET.md` §0）：**"一次计算同时出所有图"**、**"初始不给定任何参数时直出 1、2、3 的
11 弹散点图"**、**"当用户给定输入后，置顶显示沙盒同时为 3 张图加入等时线/面"**。落地形态：

| 块名（台账键） | 是什么 | 静态形态 | 动态形态（给了输入） |
| --- | --- | --- | --- |
| `fig4` | 空战沙盒（`traj3d.build_replay()`） | **没有**（没给工况就不显示、不跑、不回放旧产物） | 严格随输入；**一落地就置顶** |
| `fig1` | ΔV–β（`plot_plane`） | 11 弹标称散点 | 加等时线 |
| `fig2` | β–ginv（`plot_bg_plane`） | 11 弹标称散点 | 加等时线 |
| `fig3` | ΔV–β–ginv 三维散点（`/fig3`） | 11 弹标称散点 | 加**等时面** |

* **入口**：表单 `figure=four`（首页主按钮；表单与下拉**也**接受 `all`），CLI `--figure four`（`--figure all` 同样接受）—— **同口径**：
  `workflow.run_four_job()` / `cli.main()` 的四块分支，四块**共用同一份输入**，没有任何一块另起一份。
* ⚠ **`all` ≡ `four`**（2026-10-03 裁决）：`all` 曾经 = 图1+图2+图4（**不含图3**）—— 一个叫 `all` 的开关
  不是 all，验收时会以为四块都出了。现在别名表只在 `workflow.FIGURE_ALIASES` + `normalize_figure()`
  折一次，CLI 与 WebUI 共用（判据：`-k four` 里的 `test_figure_all_is_an_alias_of_four`）。
* **回执与台账**：`POST /api/submit`（`figure=four`）立刻回 `blocks` + `block_titles`；
  `GET /progress/<id>` 的**顶层** `blocks` 给逐块台账（`state` / `order` / `error` / `message` / `result`），
  页面按 `r.blocks[k].result` 逐块渲染（`app.js` 的 `renderBlockResults()`，**每块只渲染一次**）。
* **图3 块的形态**：11 枚弹各一个**标称**三参数点（**不含立方体**）+ **当前基准弹一枚的等时面**
  （7×7×11 = **539 工况**）。11 弹整块立方体 5929 工况**只走显式按需**（CLI `--fig3-cube` / 页面按钮），
  不在提交里扫 —— `results/fig3_<tag>.json` 的默认产物里没有立方体。
* **等时面按需**（`GET /api/fig3/<id>/layers?missile=<key>`）：**命中缓存直接给**；否则起后台任务、
  先回 **202** + `scanning: true` + `retry` URL，前端轮询（`fig3.js` 上限 900 s）。
* **长块不饿死 HTTP 循环**（实测 2026-10-03，fast 档，45 km 冷启动）：四块端到端 **61.6 s**，
  逐块落地 fig4 **1.1 s** → fig1 26.6 s → fig2 43.0 s → fig3 61.6 s（基准弹等时面 539 工况 **15.2 s**）；
  61 次轮询里 `/progress` 最慢 **0.122 s**、`/` 最慢 **0.089 s**；另按需冷扫一枚新弹（16.5 s，13 层）
  期间 `layers` 最慢 **0.187 s**、`/` 最慢 **0.020 s**。扫描本来就在后台任务线程里跑，**不需要** worker 池。
* **迁移**（2026-10-03 改名，随下个破坏性版本删别名）：
  * 三维页 `/fig4` → **`/fig3`**（页面老路径**不留**别名 —— `/fig4` 已归沙盒页）；
  * 三维数据 `/api/fig4/<id>` → `/api/fig3/<id>`（**老路径原样兼容**，`-k fig4` 1 项判据钉住逐字节一致）；
  * 沙盒页 `/sandbox` → **`/fig4`**（老路径 **302 别名**，`-k sandbox` 1 项判据钉住）；
  * 沙盒数据 `/api/sandbox/<key>` **不变**（描述性名字，且旧 `/api/fig4/<id>` 已被三维数据占用过）；
  * 代码标识符 `fig4.py` / `fig4scan.py` → **`fig3.py` / `fig3scan.py`**；`figures.FIG4_*` → `FIG3_*`。

## 10. 按块就绪、自动等时面、网页产物（2026-10-03 裁决）

§9 那套"一次提交出四块"上线后，真浏览器截图又暴露了三件事，这一节是**改契约**后的现状。

### 10.1 闸门：那一块就绪，不是整任务（裁决 1）

四块是**顺序**跑的：图4 块 **1.1 s** 就好，整任务 **61.6 s**。原先 `/api/sandbox/<job>` 与
`/api/viewer3d/<job>` 要等**整任务** `done` 才服务，于是页面在"图4 块完成"时设的 iframe
撞上 `任务还没跑完（state=running）`，而且 iframe **不会自己重试** ⇒ 图4 块里留下停摆的空框
（实测三个 iframe、两个停在错误页）。现在：

| 端点 | 就绪条件 |
| --- | --- |
| `/api/sandbox/<job>` | `blocks["fig4"].state == "done"` 且有 `result` |
| `/api/viewer3d/<job>` | 同上（它吃的是**图4 块自己**的产物） |
| `/api/fig3/<job>` 与 `/api/fig3/<job>/layers` | `blocks["fig3"].state == "done"` 且有 `result` |

判定集中在 `webui.block_ready(job, name)`；非四块任务（单跑一张图）没有 `blocks` 台账，
退化成"整任务 done 即这块 done"（这是**对**的，别删）。前端同步：`app.js` 在**块就绪**时就设
iframe 的 `src`（不再有 `JOBDONE` 那种整任务闸门），并保证同一块只嵌一个 viewer、产物图去重
（块渲染一次 + 收尾摘要再一次，追加式会出两张同图）。

### 10.2 图3 自动出等时面 + "当前弹"＝基准弹（裁决 2）

用户口径是"同时为 **3** 张图加入等时线/面"，而图3 原先要手点「生成等时面」。
现在四块提交给图3 块带 `&iso=1`（`/fig3?job=<id>&iso=1`），`fig3.js` 见到它就**自动**对
**基准弹**拉一次 `/api/fig3/<id>/layers?missile=<基准弹>`；命中缓存秒回，没命中走 202
`scanning` 轮询（复用 `requestLayers()` 里已有那条路径）。

"当前弹"的来源也统一了（优先级）：`?missile=` 显式指定 → `?iso=1` 时用基准弹 →
`localStorage` → **基准弹** → 第一枚。基准弹取自 payload 的 `standard`
（`fig3scan.build_nominal_record()` 写的），画布标题写成`（当前弹＝基准弹，命中时间 t_hit）`。
⚠ 不统一的话，用户把左栏基准弹改成 R-77 之后，图3 这块还停在 120A 上，而且**看起来一切正常**。

### 10.3 按钮主次（同批看图标出）

「**提交并出全部四块（后台 + 进度条）**」是用户的核心动作 ⇒ 它是 `#bk` 且带 `class="primary"`
（蓝色主按钮）；「单工况试算（同步）」`#bs` 与「只出图不扫描」`#bp` 是次要样式。

### 10.4 网页产物是临时的（裁决 3）

网页提交会往 `figures/`、`results/` 写 `<图>_web.*` 副产品（tag 由页面给），它们**不是交付物**、
**不入库**：`.gitignore` 里有 `figures/*_web*` 与 `results/*_web*`。交付物是仓库跟踪的
`*_default*` / `*_static*` 那一套，用 `python -m missile_sim` 系列命令可逐字节复现。

**但要注意首页贴的是哪一套**（2026-10-04 真实事故）：`index.html` 硬编码的是 **`_static`**
（"无输入静态形态"，图1/图2 各一张），而**提交后**出的、你平时在浏览器里看到的是 **`_default`**
（含扫描/等时线）。两者同名（都叫"图2"）却是**两个文件**：

| 形态 | 谁在用 | 重出命令 |
| --- | --- | --- |
| `fig_bg_plane_default.*` | 提交后那一路（`/api/...` 回放、四块按钮） | `python -m missile_sim --figure bg --tag default` |
| `fig_bg_plane_static.*` | **首页无输入时直接贴的那一张**（`index.html`） | `python -m missile_sim --figure bg --bg-no-scan --tag static` |
| `fig_isotime_plane_default.*` | 提交后的图1 | `python -m missile_sim --tag default` |
| `fig_isotime_plane_static.*` | **首页无输入时的图1** | `python -m missile_sim --no-iso --tag static` |

⚠ 换纵轴那次只重出了 `_default` ⇒ **用户一打开首页看到的仍是旧 γ 轴**，而
"HTTP 200 / 字节数 / 包内探针全部 200"**都只证明文件在，不证明内容是新口径**。
⇒ 重出产物**只走唯一入口** `python scripts\refresh_products.py`（一次刷完全部形态 + 自校验），
判据 `-k page_assets` 会把「页面引用 → 文件存在/入库/轴口径」与「同一张图两个形态轴标签逐字相同」
一起钉住。

## 11. `/fig3` 的轴重排 + 三轴自适应 + 角部光晕（2026-10-04，用户口径）

用户对图3 三维页面的五条口径（**这一节是页面侧的唯一说明**；数据/口径侧见 `docs/FIG3.md` §10）：

1. **横轴 = ΔV**；2. **纵轴 = β**；3. **第三轴 = 1/γ**，摆在正视图里**看不见的那条底面轴**上；
4. **三根轴都像图1/图2 那样自适应**（不许写死区间）；5. **红/绿标"差角/好角"**，
   **不是死板区域涂色**，而是由红绿各自向白底渐变的"**四分之一球**"光晕。

### 11.1 轴摆位：页面只认 `role`，不认轴名

响应 `d.axis_order = {order: ["dv","beta","ginv"], roles: ["x","y","z"], note: …}`（`fig3.build()` 与
`figures.FIG3_AXIS_ORDER / FIG3_AXIS_ROLES` 同源），每根轴另有
`slots`（世界坐标槽位）/ `edge`（刻度贴在哪条棱上）/ `better`（越大越好）。`fig3.js` 的
`axisSlots()` **缺 `role` 直接抛**（fail-fast：不许靠轴名猜），
`TICK_EDGE = {x: [u,−0.5,−0.5], y: [−0.5,u,−0.5], z: [0.5,−0.5,u]}` 是**按 role 取**的三条棱
（前下缘 / 左竖棱 / 底面右缘），刻度文字按 role 给偏移 `{x:(0,10), y:(−10,0), z:(10,0)}`。
⚠ 相机在 (+x,+y,−z) 八分象限 ⇒ 屏幕上看 ΔV 是**从左往右**（与今天 β 的走向同一手性），
"第三轴放在看不见的那条底面轴"= 该轴投影最短（`test_fig3_web` 的 `spans` 判据：
`|ginv| < 0.7·min(|dv|,|β|)`）。

### 11.2 三根轴的域：从响应来，页面零默认值

页面**没有任何区间常量**：每根轴的 `lim` 来自 `d.axes[].lim`（`figures.fig3_axes()` 唯一出口，
ΔV 走图1 口径、β/1γ 走图2 口径），`fig3.js` 里 `#rrggbb`/`rgb(` **一个都没有**
（判据 `test_fig3_frontend_has_zero_color_literals_and_light_theme`，颜色全从 `d.colors` 取，
含 `colors.halo`）。`fit()` 的系数是 **1.10**（原来是 0.80）：0.80 会把立方体的角推到画布外，
实测 911×812 画布上**只剩 11/25 个刻度数字可见** —— 刻度数字就是这张图的读数面，
所以留约 10% 余量；判据直接读源码里的系数，并要求 911×812 / 823×706 / 1243×706 / 1600×900
四种画布下 **25/25 全在画布内**。

### 11.3 角部光晕：六块面（每角三块）+ 幂律衰减

好角 = **三轴都取最大**的那个角（`FIG3_AXIS_BETTER` 全 `"high"` ⇒ `(0.5,0.5,0.5)`），
差角 = 三轴都取最小的角。相机在 (+x,+y,−z) 象限，第一版**只画朝向相机的背面三块**
（x=−0.5 / y=−0.5 / z=+0.5）⇒ 好角只落在 **1** 块面上、差角落在 **2** 块上，
"两个角对等"在结构上就不成立（Lead 2026-10-04 复核抓到的缺陷：红实绿淡）。
现在**六个面全画** ⇒ **每个角恰好被三块面共用**（8 角 × 3 = 6 面 × 4），两角的合成强度同量级。
着色是**纯函数**（`haloParams/haloWeight/haloColorAt/mixRGB`，顶点着色器把世界坐标 `v_world`
传下去、片元着色器**同一公式**重算）：

```text
w = pow(clamp(1 − |p − corner| / R, 0, 1), p)      R = 0.92, p = 1.6
c = mix(base, bad,  w_bad)   →   c = mix(c, good, w_good)      base = 画布底色 #f7f8f9
alpha = 0.32 · max(w_bad, w_good)                  ← 六面共用同一个 alpha
```

⇒ 角上 `w=1`、到 0.92 世界单位处整团消失（`alpha = 0`、颜色**正好等于底色**）——
这是"**四分之一球**"而不是"沿某根轴拉一条渐变"的判据。六个面**先画**且 `depthMask(false)`、
`blendFunc(SRC_ALPHA, ONE_MINUS_SRC_ALPHA)`，所以它们**压在所有散点之下**、不会遮点
（判据 `test_fig3_frontend_halo_is_drawn_first_and_cannot_occlude_points`）。

⚠ **六面之后不能按远近分两档 alpha**：好角 =「2 近面 + 1 远面」、差角 =「2 远面 + 1 近面」，
任何远近分层都会让两个角的合成结果不等（远面被立方体自身挡住/衰减）。所以**六面同 alpha**、
总强度整体降到 0.32：角峰 `1−(1−0.32)³ = 0.686`（≈ 旧红团的 `1−(1−0.42)² = 0.66`）。
两个角的实测可见强度与截图见 `docs/FIG3.md` §10.1。

### 11.4 覆盖这一层的判据（改前端必跑）

| 判据 | 钉住什么 |
| --- | --- |
| `test_fig3_axis_roles_follow_the_user_layout` | 响应里 `dv→x / beta→y / ginv→z`（反证：换回 `("beta","dv","ginv")` 立刻红） |
| `test_fig3_axis_placement_comes_from_the_payload` | 页面按 `role` 取槽位，不认轴名 |
| `test_fig3_three_axes_are_adaptive_like_fig1_and_fig2` | 三根域的数值 = 图1/图2 口径（11 弹 + 单弹两档） |
| `test_fig3_halo_covers_all_six_faces_so_both_corners_are_shared_by_three` | `face_count=6`、`faces_per_corner={'good':3,'bad':3}` |
| `test_fig3_halo_every_corner_is_shared_by_three_faces` | 逐角数面（含**角端点颜色**：面里等于某角的顶点，`haloColorAt()` 必须等于该角 RGB、alpha 整面一致） |
| `test_fig3_halo_corners_match_the_greater_is_better_wording` | 好角必须落在**每根**轴"越大越好"的那一端（反证：`FIG3_AXIS_BETTER["dv"]="low"` 立刻红） |
| `test_fig3_halo_math_and_axis_placement_in_node` | 真跑 `fig3.js`（node）：公式/六面 36 顶点 36 索引/两角各三面且同色同 alpha/`fit≥1.0` + 25/25 刻度可见 |
| `test_fig3_frontend_has_zero_color_literals_and_light_theme` | 零颜色字面量（含 `colors.halo` 必须来自响应） |
| `test_fig3_chrome_hugs_the_window_edges_at_every_width` | chrome 贴边（见 §11.5；反证：撤 `max-width:none` / 改回 `bottom:12px` / 塞回 `position:static` 三条都会红） |

**真浏览器取证**（端口 8781，Edge 154，dpr 1.25，画布 1302×812 CSS / 1628×1015 device，
截图 `.tmp_test/fig3_six_default_canvas.png`、`.tmp_test/fig3_six_rotated_canvas.png`）：
25 个刻度数字的**预测落点与截图里的文字重心差 ≤8 device px**（映射 = `projectToScreen` + 贴边偏移），
两个角的可见强度比 0.986 / 1.099（详见 `docs/FIG3.md` §10.1 的表与量法）；
控制台 0 个 JS 错误。<br>
⚠ 页面里那两块半透明面板（`#hud` `rgba(247,248,249,.74)`、`#side` `rgba(255,255,255,.78)`）
会盖在角部光晕上：默认视角下"好角"在**左上方**、正好压在 `#hud` 底下 ⇒ 量强度时把这两块
面板的像素遮掉（量法里就是这么做的），或点"自动旋转"换个角度再看。

### 11.5 chrome 紧贴左右：别让 `.mainview` 吃 `app.css` 的通用 `main`

用户 2026-10-04 现场口径："窗口打开后左侧图例与右侧颜色刻度会向内收窄的动画不在预期之内，
紧贴左右即可。" 病根与修法（都在 `webui_static/fig3.css`，**不动**共用的 `app.css`）：

| 病根 | 后果 | 修法 |
| --- | --- | --- |
| `app.css` 的元素选择器 `main{max-width:1100px;margin:0 auto;padding:18px 24px 60px}` 也套在 `<main class="mainview" id="main">` 上 | 画布列被封顶 1100 并居中 ⇒ 窗口越宽、两侧留白越宽，贴边的 chrome 往中间收（就是那点"向内收窄"） | `.mainview{height:100vh;padding:0;max-width:none;margin:0}`（`fig3.css` 后加载，单类选择器足够） |
| `#side` 同时给了 `right:12px` 与 `bottom:12px`，媒体查询又补 `top:10px` | 绝对定位同时拿到 top+bottom、高度 auto ⇒ 色标面板被拉成**一整屏高**的白板 | `#side{position:absolute;right:10px;top:10px;bottom:auto}` |
| `@media (max-width:900px){#side{position:static}}` | 窗口跨过 900 px 时色标先从右上角退成行内块再弹回去 | 删掉；窄窗口（含 `.rail` 抽屉态）**不改锚定**，退回既有的"抽屉压在画布左 chrome 上"的行为 |

实测（真浏览器 1680×950 ⇒ 视口 1658×812 CSS / dpr 1.25，量法 `.tmp_test/probe_chrome_edges.py`）：
色标面板右边缘离窗口右边 **112.0 → 10.4 CSS**（= `right:10px` + 边框）；图例最左非底色像素
离画布左边 119.2 → **17.6 CSS**（= `left:12px` + `padding:6px`）；面板高度从"整屏"变 **288 CSS**；
画布 CSS 宽 1100 → **1302**（铺满轨道右侧整列）；reload 后连拍两帧**逐字节相同**（无载入位移）。

## 12. 首页图注：图内文字外移后的承载（2026-10-04）

用户口径（2026-10-04 22:32）：**图内文字描述搬到页面**。`figures-fig3` 随后把两张平面图
**坐标轴下方的批注全部移出图外**，文本改成单一出处（`figures.PLANE_FOOTNOTES / plane_notes()`、
`BG_FOOTNOTES`、`BG_READ_NOTE`、`bg_scan_def()`、`bg_scan_note()`）。
⚠ **承载方有两处，必须同时接** —— 2026-10-04 用户报的缺陷就是只接了第一处：
「dist 里的版本缺乏 site 中从图中移出后的备注」。

| 承载方 | 谁接的 | 判据 |
| --- | --- | --- |
| 静态图册 `build/site/index.html` | `sitebuild.figure_notes()` | `-k static_site`（`test_page_carries_the_text_moved_out_of_the_figures`） |
| **应用首页 `/`**（`webui_static/index.html`） | `webui.py::render_page()` 的三个占位符 `__FIG1NOTES__` / `__FIG2NOTES_STATIC__` / `__FIG2NOTES_SCAN__` | `-k webui`（`test_webui_home_shows_the_notes_that_moved_out_of_the_plots`） |

两条铁律：

* **数字不许写死**：弹数取 `results/plane_static.json` 的 `points` 长度，ΔV 取该产物里 `standard`
  认领到的那枚弹的 `dv`，"跑没跑仿真层"取产物自己的 `with_scan`；**产物缺件时少写那一行**，不编数字。
* **文案只有服务端一处**：图2 给两份文本（静态那份 = `bg_scan_note(False)`；计算那份 = `bg_scan_note(True)`），
  `app.js` **只切显示**（`showFigures()` 切 `ul.notes-static` / `ul.notes-scan` 的 `hidden`），
  **前端一个字都不拼**（判据钉着 `app.js` 里不许出现那些文案常量）。

⚠ **换图不换 `alt`**：`app.js` **不更新 `<img alt>`**，所以它永远写着"静态形态" ——
**别用 `alt` 判断当前显示的是哪一版**（2026-10-04 Lead 实测栽过：差点据此误判首页状态）。
要判就读 DOM 里**哪条 `ul` 可见**、以及作业结果里的 `figure_notes`。

⚠ **已知缺陷（2026-10-04 Lead 真浏览器验收抓到，已退回 `webui-author` 修）**：
`出哪张图 = bg` + 「**只出图不扫描**」时，图2 显示的确是**没有仿真等时线**的那一版
（图例只有「等 n* 线」），但图注块里可见的是 `#fig2notesScan`（通用扫描文本），最后一行写着
「本次**已跑**仿真层」⇒ 替用户宣布了一件没发生的事。期望：这一跑没扫 ⇒ 必须说 `bg_scan_note(False)`。
证据截图 `E:\导弹包线图\.tmp_test\stage1-webui-noscan-note-wrong.png`。
**服务端这一层要有判据**（POST 一次 `bg --no-scan` 的真实任务，断言响应里的说法是"未跑仿真层"）。

**真浏览器验收步骤（以后每次改首页都照这个走）**：

```text
python -m missile_sim.webui --port <n>
展开侧栏 → 「忘记上次输入」 → `出哪张图` 选 `bg` → 「只出图不扫描（后台）」
  ⇒ 期望图注最后一行 = 「本次未跑仿真层（--bg-no-scan）…」
再点「提交并出全部四块（后台 + 进度条）」
  ⇒ 期望图注最后一行 = 「本次已跑仿真层：叠了固定 ΔV 的仿真等时线…」
（顺手看：图1 卡片一条、图2 七条、默认展开；图内**不再**有坐标轴下方那整块批注）
```



## 13. 图面导出按钮（2026-12-04）

用户口径：**每张对比图的右上角**两个**半透明小按钮** —— 「复制」（PNG 进剪贴板）与「导出」（下载 PNG）。
范围 = 图1、图2、图3 + 机动性能三块（man1/man2/man3）；**飞行轨迹沙盒 `#sandbox` 不挂**
（它是「跑一次求解器→回放」的产物，不是一个已经画好的对比图；静态站上它整块还会被 `page_drop` 摘掉）。

### 13.1 实现（`app.js` 末尾那块「图面导出」）

| 函数 | 干什么 |
| --- | --- |
| `FIGTOOLS` | 六张图的清单（宿主选择器 / 类型 / 下载文件名 / 提示名） |
| `figCssText()` | 把 `document.styleSheets` 里能读到的规则拼成一段文本 |
| `figSvgToCanvas(svg, scale)` | SVG → canvas：克隆 → **内联整份样式表** → `XMLSerializer` → `<img>` → 2 倍像素绘制 |
| `figComposite3d(box)` | WebGL 画布 + `.fig3-labels` 标签层**合成**（标签不在像素里，只截 canvas 会丢一半信息） |
| `figMakeBlob(item)` | 按 `kind` 分派，取成 PNG Blob；没画好返回 `null`（按钮那边**如实报错**，不静默） |
| `figCopyBlob` / `figSaveBlob` | `ClipboardItem` 写剪贴板 / `createObjectURL` + `<a download>` |
| `figToolsBoot()` | 在每张卡的右键右上角挂 `.figtools`（已挂过就跳过），由 `pageBoot()` **在渲染之后**调用 |

三条纪律：**零第三方**（不引 `html2canvas`）、**零网络**、**PNG 一律 2 倍像素**。

### 13.2 三个静默坑（都是「页面看起来完全正常」的那种）

1. **WebGL 必须 `preserveDrawingBuffer: true`**（`fig3.js`）：默认上下文在合成后会被清空，
   `drawImage(canvas)` / `toBlob()` 拿到的是**一片空白**。
2. **SVG 必须内联样式表**：SVG 丢进 `<img>` 就是独立文档，外部 `<link>` 的 CSS 不跟过去 ⇒
   等 `n*` 虚线、标签字体会全部丢失。
3. **样式必须留在 `#region-backend` 之外**：`lite` 构建会把那个区段整段剥掉。
   2026-12-04 实况踩过两次 —— 先让 `.figtools` 落在区段里（线上 CSS 一条都没有），
   后才发现**区段本身**画得太宽（253~403 行），把顶栏/品牌/卡片都圈了进去 ⇒
   线上只剩 `:root` + 骨架，截图里品牌方块与图例放大成几个黑疙瘩。
   判据：`test_export_styles_are_not_in_the_backend_region` 与 `test_lite_build_keeps_the_layout_css`。

### 13.3 判据与实测

`-k figtools`（**14 项**，含 5 条反证）：范围（六张、不含沙盒）/ 挂载 / 像素（WebGL 缓冲、样式内联、
标签合成）/ 纪律（零第三方零网络、过 `check_app_asset` 闸门）/ 样式（右上角+半透明+悬停）/ 真构建一次。

真浏览器实测（本机 Edge `--headless=new`，iframe 里把六个 Blob 逐个解回 canvas 数色）：

| 图 | 导出尺寸 | 采样到的不同颜色数 |
| --- | --- | --- |
| 图1 | 1520×840 | 120 |
| 图3（3D） | 771×420 | 47 |
| 机动 01 | 1760×864 | 204 |
| 机动 02 | 1520×776 | 222 |
| 机动 03 | 1440×1120 | 141 |

颜色数远大于 1 就证明**不是白图**（空白 PNG 只会数出 1 种颜色）。
`ClipboardItem` 与 `navigator.clipboard.write` 在该环境里都存在（真实复制仍要人工点一次确认）。
