# 机动性能（Maneuver Envelope）—— 口径与数据契约

> 用户 2026-11-25 口径：**左栏选择区块不变**，右栏加「远射性能 / 机动性能」两个页签；
> 「机动性能」= 三块内容：
> 1. **机动过载包线**：横轴动压 q、纵轴**最大可用过载** n_max
> 2. **动压对应的（速度, 高度）取值图**：真空速与马赫数两个版本
> 3. **机动沙盒**：实际发射后**始终按最大过载转弯**的轨迹（俯视，左右两条对称），
>    不同弹不同颜色以便对比

## 1. 最大可用过载 n_max 的口径（**唯一出处：内核**）

内核 Body.__init__（vendor/wt-missile/wt_missile.py:752-782）给出：

    lift_area   SL   = 0.3 · caliber · length · wingAreaMult      # 升力面积
    cy              = p.get("CyK", 2.2)                            # 升力线斜率
    cy_peak         = p.get("CyMaxAoA", 1.0)                       # 升力系数的饱和峰值

Body.forces() 的 aero()（:800-811）里升力系数是 cy_actual = cy·sin(迎角)，
且 cy_actual 超过 cy_peak 就折回 2·cy_peak − cy_actual，
⇒ **气动侧的法向过载上限**（准平衡、线性升力段）：

    n_aero(q, m) = q · SL · CyMaxAoA / (m · g0)

导引头的指令上限来自 blk 的 guidance.guidanceAutopilot.reqAccelMax，
Controller.pid()（:940）把它当硬上限：cap = reqAccelMax · 9.81，超过就按比例缩。

**所以最大可用过载 = 两者取小**：

    n_max(q, m) = min( reqAccelMax , q · SL · CyMaxAoA / (m · g0) )      [G]

两个物理区间（这张图要讲清的正是它们）：

| 动压区间 | 谁在限 | 现象 |
| --- | --- | --- |
| 低动压（高空 / 低速） | **气动** | 曲线沿 q 线性上升，斜率 ∝ SL·CyMaxAoA/m |
| 高动压 | **过载指令** | 曲线走平，等于 reqAccelMax，各弹差在指令值上 |

⚠ **质量取哪个**：气动上限 ∝ 1/m，所以同一条 q 上，发射质量 m0 与燃尽质量 m_dry 给出
**两条不同的曲线**（中间是助推过程中的过渡带）。图1 画 m0 与 m_dry 两条，中间区填成带 ——
不替用户挑一个质量。

⚠ **不把重力 / 推力算进「可用过载」**：trajectory_normal_g 是**实际角速度法向加速度**，
含重力分量与推力法向分量，在助推段可以显著超过气动上限（2026-11-25 实测：PL-12 在
t=0.7 s、q=37 kPa 处 n_g=17.1 G 而气动上限只有 8.8 G）。“可用（可维持）过载”是**气动能力**，
不是某一瞬间的加速度读数，两者不可混。

## 2. 图2：（q → 速度, 高度）

由 q = ½ ρ(h) v² 反解。ρ(h) 与声速 a(h) **只从内核拿**（solver.atmosphere() → 内核
_atmosphere()），外壳不写大气公式。给定 q 与 h 求 v = sqrt(2q/ρ(h))；
马赫数版本 = v / a(h)。两层数据（真空速 / 马赫数）是**同一组 (h, v) 的两种标注**，不是两套计算。

### 2.1 2026-12-06：图1 的竖直截线 → 图2 只画**一条**动压

用户口径：「为机动的图一添加竖直的截线，代表指定动压值（同理与包线交点加上标签），
使动压能单独对应到图2 的动压分解图，**而不是现在的等高线方案**。截线可点击定位和拖动移动，
X 轴下方还可加入单独的拖动刻度条以供调整。」

| 项 | 旧 | 新 |
| --- | --- | --- |
| 图1 的动压指示 | 只有参考工况一条灰色虚线 + 几个圆点 | **一条可交互的竖直截线**（默认 = 参考工况的 q） |
| 与包线的交点 | 无 | 每个可见型号一个点 + 标签「型号 n_max」；两侧分列，最小行距 11.5 px |
| 改 q 的方式 | 只能改左栏高度/初速（改的是参考点） | **点击画区**定位、**按住拖动**连续改、**X 轴下方滑杆**同值双向同步 |
| 图2 的内容 | 6 层 q 等高线（pickLayers 均匀挑层） | **只画截线那一个 q** 的 v(h)/M(h)，并标出 q 值 |

判据（`tests/test_maneuver.py`）：

* `test_cut_line_is_pure_and_clamped`：node 直接验 `M.cutPoints`（线性插值、端点截断、按 n 降序）、
  `M.setQCut`（夹到 q 网格端点）、`M.qCurve`（给定 h 的 v 随高度升高）；
* `test_cut_line_is_wired_in_the_shell`：`index.html` 有 `man1qcut`/`man1qval`，
  `app.js` 有 `manSyncCut` 与 `onQChange`，`maneuver2d.js` 导出 `setQCut/cutPoints/qCurve` 且
  `renderQAxis` 不再读 `model.layers`；
* 既有的「零网络 / 零颜色字面量 / 无 markdown 星号」判据照旧覆盖新增代码。

### 2.2 2026-12-06：参考工况**跟左栏联动**

用户口径：「左栏联动」。

以前图1 的灰色参考虚线 / 圆点、图2 的两个空心环读的是**产物里固定的** `reference`
（10 km / 300 m/s），而右上角标签写的是左栏当前值、还标着"参考点取左栏" ——
左栏一改，标签变了、圈子不动，是明确的误导。

现在：

* 参考动压 `q = ½ρ(h)v²`，`h` / `v` 取左栏（`sp-alt` / `sp-vm0`），
  `ρ` 从产品大气表在**当前高度**线性插值（不再用固定的 10 km 那个 ρ）；
* 图1 的灰虚线 / 圆点、图2 的两个空心环、截线的**初始值**都读这一份；
* 截线只在**第一次渲染**取左栏参考 q，之后**不跟左栏**（它是光标，不是参考点）：
  左栏再变只动参考标记（灰虚线 / 圆点 / 两个空心环），截线不动；
* 参考点的位置是纯函数：左块 `x = v_input·3.6`、`y = h_input`，所以
  **改高度只上下、改速度只左右**；右块的 `M = v/a(h)` 会随高度有 0.1% 量级的水平移动
  （Mach 的定义如此，不是联动）。
* 壳里由 `manApplyRef()` → `M.setRef(data, alt, speed)` 喂给渲染器，
  右上角 tag 的 `q≈` 也改读 `M.refOf()`（同一个数）。

判据：`test_cut_line_is_pure_and_clamped` 的 node 探针现在钉住
`setRef(0,200) → 24.5 kPa`、`setRef(0,300) → 55.125`、`setRef(1000,300) → 50.04`，
以及"没动过 → 截线跟着 ref 走 / 动过 → 保留用户值"；接线由
`test_cut_line_is_wired_in_the_shell` 钉 `manApplyRef`、`M2.setRef(`、`M.refOf`。


## 3. 图3 机动沙盒：始终最大过载转弯

内核的制导律是比例导引，不会“一直拉满”。所以沙盒用一个**固定的过载指令**驱动内核的
**同一套物理**（气动 / 积分子系统一字不改）：

    request = side · reqAccelMax · 9.81 · 水平面内垂直于速度的单位向量

side = +1 / −1 ⇒ 向左 / 向右两条轨迹。做法是在 solver.py 里**继承内核自己的
missile_class() 并只覆盖 guide()**（内核源码只读，不修改）。

⚠ **指令给到 reqAccelMax ≠ 真能拉到**：低动压时气动不够，实际只有 n_aero。
这正是沙盒相对图1 的价值 —— 图1 说“能拉多少”，沙盒说“真的拉出来多少”。

## 4. 数据契约 results/maneuver_envelope.json

> ⚠ **schema 3**（2026-12-05）：`solver` 块多了 `timing_basis` / `data_version`，
> 且 `identity(version)` 跟着数据版本走（以前恒报内核自带的 2.59.0.28）；
> 另加 `unmeasurable_missiles`（见 §4.1）。

```jsonc
{
  "schema": 3,
  "generated_utc": "...",
  "solver": {"solver", "model", "version", "sha256"},
  "reference": {                      // 图1/图2 的参考工况标记点（左栏高度 + 速度）
    "alt_m": 10000.0, "speed_ms": 300.0,
    "rho": 0.4136, "sound": 300.7, "q_pa": 18613.5, "q_kpa": 18.6
  },
  "style": {                          // 配色**只在这里**定义，前端零颜色字面量
    "point_color": "#D32F2F", "base_color": "#388E3C", "nstar_color": "#90A4AE",
    "text": "#555555", "grid_major": "#CCCCCC", "grid_minor": "#E9E9E9", "axis": "#8A8A8A"
  },
  "g0": 9.81,
  "q_kpa": [5, 10, 15, 20, 30, 40, 50, 60, 80, 100, 120, 140, 160, 180, 200],
  "atmosphere": [[alt_m, rho_kg_m3, sound_m_s], ...],   // 0..21000 m，步长 250 m
  "track_alt_m": [5000, 10000, 15000],                   // 沙盒支持的发射高度（左栏按最近取）
  "track_speed_ms": 300.0,                               // 沙盒的发射速度（固定）
  "unmeasurable_missiles": [          // 没有过载指令上限的弹（X-4 一类）；**跳过但留名**
    {"key": "de_x4_ruhrstahl", "native": "de_x4_ruhrstahl",
     "reason": "ManeuverError: de_x4_ruhrstahl: blk 里没有正的 guidanceAutopilot.reqAccelMax"}
  ],
  "missiles": [
    {
      "key": "PL-12", "label": "PL-12", "native": "cn_pl12",
      "n_cmd": 38.0,            // [G] reqAccelMax
      "sl_m2": 0.4312, "cy_peak": 1.0, "mass0": 198.0, "m_dry": 132.0,
      "n_dry": [1.7, 3.4, ...], // 与 q_kpa 等长：燃尽质量下的 n_max
      "n_m0":  [1.1, 2.2, ...], // 与 q_kpa 等长：发射质量下的 n_max
      "q_cross_kpa": 114.1      // 气动上限与指令上限相等处的动压（null = 全域气动受限）
    }
  ],
  "tracks": [
    {
      "key": "PL-12", "alt_m": 10000.0, "speed_ms": 300.0,
      "t_end_s": 14.0, "peak_n_g": 36.4, "radius_m": 2180.0,
      "left":  [[x_m, z_m], ...],   // 俯视：+z 为左
      "right": [[x_m, z_m], ...]
    }
  ]
}
```

* missiles 覆盖**目录里可画的全部型号**（catalog 的 duplicate_of / default_hidden 之外）。
* tracks 只含**默认 11 弹池**（pool.POOL）× track_alt_m 每一档，避免文件过大。
  左栏选了池外的型号时，沙盒卡片显示“该型号无预计算轨迹”。
* **不落盘任何 Gaijin blk 数据**：只发派生数值（与 missile_catalog.json 同一口径）。

## 4.1 一枚弹算不出来时：跳过并留名（2026-12-05）

自托管刷新按上游最新版本重算时，AAM 集里会混进 **X-4** 这类没有 `guidanceAutopilot.reqAccelMax`
的弹（它是指令制导弹，没有"指令过载上限"这个概念）。以前 `build()` 会**整份失败**，
于是"上游一更新就自动重算"变成"上游一更新就红"。

现在：单枚失败 ⇒ 记进 `unmeasurable_missiles`（带内核原话）、其余照常出曲线，
产物照写。判据 `test_build_skips_a_missile_without_a_command_limit`（打桩验：坏的那枚进留名单、
好的那枚曲线还在）。

## 5. 判据（tests/test_maneuver.py）

1. n_max 与**内核自己的**上限表达式逐值一致：拿 wt.Body(dict(profile)) 的
   lift_area / cy_peak 与 guidanceAutopilot.reqAccelMax 重算，不许外壳另写一套。
2. 单调性 + 分段：低 q 段严格递增，高 q 段恒等于 n_cmd；q_cross 两侧行为正确。
3. n_m0 <= n_dry 逐点（质量越大越吃亏）。
4. 大气表与 solver.atmosphere() 逐行一致。
5. 轨迹：left 与 right 的 |z| 逐点相等（左右对称）、点数一致、首点在原点附近。
6. 轨迹的 peak_n_g **不超过** min(n_cmd, n_aero(该时刻)) + 1.0 G（重力那一份的容差）
   —— 这条是“跑出来的确实是内核物理”的反证。
7. 产物 JSON 往返 + 星号计数为 0。

## 6. 沙盒的时长为什么是 9 s

指令给到 `reqAccelMax` 时弹转得极快，时长不能任意给。2026-11-25 实测的累计转角（**20 s**）：

| 弹 | 5 km | 10 km | 15 km |
| --- | --- | --- | --- |
| PL-12 | 441° | 339° | 194° |
| MICA | 445° | 343° | 190° |
| 120C | 416° | 308° | 181° |
| R-77-1 | 342° | 259° | 165° |
| AAM-4 | 336° | 227° | 126° |

转过 270° 就开始自己弯回来，快的弹与慢的弹卷成一团、半径差异反而看不出来（第一版 20 s 就是这样）。
9 s 时最快的约 200°、最慢的约 57°，都是看得清的弧且不自叠。**改这个数字前先重跑上表**。

## 7. 沙盒的配色

一枚弹的颜色由它在 `tracks` 里的**固定位置**决定（`maneuver3d.js` 的 `stableIndex()`），
不随“选了几枚”而变 —— 否则同一枚弹在不同选择下是两个颜色，横向对比就失真了。
色相按 `i/n` **绕整圈**铺开（不是 0.82 圈：那样最后一条会贴着第一条），明度奇偶错档。

**数据版本（P2，2026-12-16）补充**：按目录名次染色会被「同名两实例」打破（_跨版本对比_ 时 `PL-12` 与
`PL-12 (2.58.0.35)` 的 `key` 相同、名次也相同 ⇒ 撞色）。现在三处配色统一改走 `VERSIONSTORE.palette(style, insts, baseInst)`：
每个**实例**（`{key, tag}`；本地数据 `tag=null`）依次用黄金角在 `point_color` 的色相上转开、亮度三档轮转，
基准实例用 `base_color`；没有加载器时退回原 `seriesColor`/`rankOf`。机动包线（`maneuver2d.js`）、机动沙盒
（`maneuver3d.js`）与远射两图（`figs2d.js`）都按实例着色。`M.trackFor / M.seriesColor / M.stableIndex`
仍是纯函数、零网络（`stableIndex` 保留给未加载版本加载器时的旧回落）；带 `tag` 的实例从加载器已加载的该版本数据取行/轨迹，没加载就不画（不拿本地冒充），
加载失败的 tag 回退本地数据并在图例/曲线上标注「（本地回退）」。

## 8. 沙盒的环境参数：左栏给什么就用什么

用户 2026-11-25 口径：**环境参数参照左侧输入的发射高度与初速**，不再是 3 个固定档位。

静态站没有求解器，不能现场解任意输入。所以把 (高度, 初速) 做成**二维网格**在构建期解好，
前端按实际输入取四个角点做**双线性插值**：

| 轴 | 取值 | 为什么 |
| --- | --- | --- |
| 高度 | 1–20 km，步长 1000 m（20 档） | 高度敏感度大（每 250 m 约 4.7% 半径） |
| 初速 | 200 / 300 / 400 / 500 / 600 m/s | 初速敏感度小（每 10 m/s 约 0.5% 半径） |

共 11 弹 × 20 × 5 = **1100 条**轨迹（只存左侧，右侧前端镜像）。进程池并行约 44 s。

**实测插值残差**（6 个非网格点，与真解逐点比）：

| 高度 / 初速 | 最大偏差 | 占半径 |
| --- | --- | --- |
| 10500 m / 350 m/s | 16.5 m | 0.50% |
| 7300 m / 270 m/s | 20.4 m | 0.88% |
| 12800 m / 480 m/s | 8.4 m | 0.19% |
| 15500 m / 320 m/s | 20.6 m | 0.41% |
| 4200 m / 560 m/s | 149.2 m | 4.07% |
| 18800 m / 230 m/s | 34.8 m | 0.82% |

网格点上插值**逐位精确**（不引入任何平滑）。超出网格按边界取，页面的环境标签会写明。


### 8.1 2026-12-05：全目录覆盖 + 逐弹增量缓存（用户："重算全量并缓存"）

用户口径：沙盒要能算**任何选中的型号**，且上游更新时只重算变了的那些。于是：

| 项 | 旧 | 新 |
| --- | --- | --- |
| 覆盖 | 只跑 11 弹池（1100 条） | **目录里全部可画型号**（168 型 × 28 = 4704 条） |
| 高度网格 | 1–20 km，步长 1 km（20 档） | 2/5/8/11/14/17/20 km（7 档） |
| 初速网格 | 200/300/400/500/600 m/s（5 档） | 200/300/450/600 m/s（4 档） |
| 重算策略 | 每次全量 | **逐弹指纹缓存**：内核 sha + 算法版本（`MANEUVER_ALGO`）+ 该弹 blk + 全部参数，相同就整枚复用 |

* 缓存文件：`results/cache/maneuver/<native>.json`（gitignore；云端由 `actions/cache` 持久化，
  key 带 run_id、restore-keys 带内核+代码哈希前缀，保证每轮都能捞回上一份）。
* 判据：`test_maneuver_cache_reuses_unchanged_missiles`（第二次构建**一次仿真都不跑**）、
  `test_maneuver_cache_invalidates_when_the_missile_changes`（blk 变了必须重算）。
* 代价：插值步长放粗（2~3 km / 100~150 m/s），按上面旧表的实测口径约 **4~5% 半径**误差；
  与"能算任意型号"相比这是可接受的交换，页面上的"高度/初速"本来也是近似读数。

## 9. 沙盒的缩放

> ⚠ 2026-12-31：本节与 §12.1 的旧缩放口径（图心锚点、无拖动）已被 §17 **整体取代**；下面仅作历史记录。

**只在框线内**响应滚轮（以图心为锚缩放）与双击复位，右上角另有 − / ＋ / ⟲；
框线外滚轮直接放行给页面滚动。判定不依赖 CSS 尺寸假设：用 `getBoundingClientRect()`
与 `preserveAspectRatio="xMidYMid meet"` 的等比映射把指针换成 viewBox 坐标，再和 `rectOf(VIEW)` 比；
拿不到尺寸/坐标（无头环境、桩对象）时按「在框内」处理 —— 宁可能滚，也不要静默失灵。

轨迹的末端标记、引线与型号标签属于**数据**，被裁进框线（`#m3d-clip`）；
抬头、轴题、图例属于**版式**，留在框线外。

⚠ **缩放只乘比例 `s`，不碰 x/z 的相等关系**：`projectPoint` 仍是 `px = cx + s·x`、
`py = cy − s·z`，`panX/panY` 是屏幕像素平移。所以放大后圆还是圆 —— 判据
`test_renderer_samples_the_grid_by_bilinear_interpolation` 里的 `zoomIsotropic` 钉住这一点。

## 10. 2026-11-25 的第二轮修改

### 10.1 过载口径统一为空重

只画**一条**曲线（燃尽质量 = 空重），不再区分发射质量、也不填两条之间那条带。
理由：这张图问的是"这型弹的**结构**能扛多少 G"，那是结构重量下的属性；
发射质量那条曲线把"还剩多少燃料"混进来，反而让型号之间比不出结构差异。

### 10.2 机动延迟（发射后先直飞一段）

沙盒里弹**离架后先直飞** `delay_s`，之后才进入满过载转弯。延迟期间不发令也不上舵，
但引擎、气动、积分照常跑 —— 那才是"已发射、但尚未开始机动"。

延迟值只从 blk 取，两个字段相加：

| 字段 | 含义 | 全表取值 |
| --- | --- | --- |
| `guidance.warmUpTime` | 舵机预热 | 全是 0.3 s |
| `guidance.guidanceAutopilot.timeOut` | 制导指令生效前的等待 | 120A/C/D = 0.6 s，其余**无此键** |

⇒ **AIM-120 系列 0.9 s、其余 0.3 s**。用户 2026-11-25 口径"AIM-120 系列的延迟更长"，
实数据正好如此，不需要另立经验值。

### 10.3 标签放到线旁 + 引导线

型号标签排在画区**右侧的预留带**里（画布同时加宽），按 y 顺序排开、彼此不叠，
每个标签从曲线端点拉一根引线过去。按用户口径 **不处理标签与曲线的重合**，有引线指明即可。

### 10.4 三张图都能缩放

图1 / 图2 / 图3 统一：滚轮以指针为锚点缩放、拖拽平移、双击复位，卡片上另有 − / ＋ / ⟲。

⚠ 这一条已被 2026-12-04 的口径取代，见 §12 的最后两行。

⚠ **拖拽的两处坑**（用户实测反馈）：

1. **不跟手**：`mousedown` 后第一个 `mousemove` 才建基准，手指已经动了却还在用旧原点。
2. **松手还在走**：左键在**窗口外**松开时，宿主收不到 `mouseup`，`drag` 永不清空。
   修法是在 `mousemove` 里看 `ev.buttons & 1`，并在 `window` 上补 `mouseup` / `blur` 兜底。

### 10.5 为什么 Derby 在沙盒里垫底（**不是 bug**）

用户反馈："包线里 Derbe 中规中矩，与沙盒的实际表现不一致（垫底且差距极大）"。实测拆分：

| 弹 | 包线 n@100kPa | 沙盒 9 s 半径 | 峰值 G | 空重 | 推力 |
| --- | --- | --- | --- | --- | --- |
| Derby | 31.0 G | **4939 m** | 32.2 | 80 kg | 20145 N |
| PL-12 | 33.3 G | 3107 m | 36.6 | 132 kg | 34960 N |
| 120C | 30.7 G | 3168 m | 35.6 | 110 kg | 15542 N |
| MICA | 45.5 G | 1929 m | 51.4 | 74 kg | 24840 N |
| AAM-4 | 24.2 G | 3687 m | 24.8 | 155 kg | 27025 N |

**两者并不矛盾，它们量的是两件事**：

* 包线（n_max）是**稳态能力**：给定动压下结构能承受、舵面能维持的最大法向过载；
* 沙盒半径 ∝ **v²/n**：它同时取决于"能拉多少 G"和"还剩多少速度"。

Derby 的 n（31.0 G）确实中规中矩（和 120C 的 30.7 基本并列），但它是**最早燃尽的一枚**
（6.45 s，PL-12 是 7.35 s、AAM-4 垂直 8.85 s）。到 9 s 那个统一截断点上，它已无推力、
速度衰到 207 m/s（PL-12 还有 434 m/s）—— **半径吃亏在速度，不在过载**。

这正是沙盒相对包线的价值：包线说"能拉多少"，沙盒说"以当时的速度真能拐多急"。
两图不一致是**物理结论**，不是数据错。若想让两者可比，应当比较**同一速度状态**下的半径，
而固定的 9 s 截断做不到（各弹燃尽时刻差 2.4 s）。

## 11. 2026-11-25 第三轮：包线改成实测

用户判断："德比的过载肯定还是有问题的……**注意是气动上导致拉不满 40G，而不是 40G 上限**"。
这个判断是对的，而且比我想的更严重：**解析式在两端都错**。

### 11.1 三个反例（内核原物，只换制导律）

| 现象 | 解析式说 | 内核实测 |
| --- | --- | --- |
| PL-12 @ q=33 kPa | 11.0 G | **23.5 G**（解析式**低估**） |
| Derby @ q=161 kPa | 40.0 G（指令上限） | **27.3 G**（解析式**高估**） |
| Derby @ q=609 kPa | 40.0 G | **28.1 G**（**回落**） |

原因各不相同：

* **低动压低估**：`n_max = q·SL·CyMaxAoA/(m·g0)` 假设升力系数已饱和到 `CyMaxAoA`；
  实际拉满指令后弹还在继续压角速度，升力系数走完整条曲线才饱和。
* **高动压高估**：舵面偏转被 `control_limit/(q·fins)` 压住（内核 `Body.forces()`），
  高动压时**舵反而转不动**。这正是用户说的"气动上拉不满 40 G"。
* **非单调**：Derby 在 q≈360 kPa 达 41.7 G 峰值后下降。任何 `min(常数, k·q)` 都写不出这种形状。

### 11.2 所以改成实测

做法：在内核里让弹"始终满过载转弯"，逐帧记录 `trajectory_normal_g` 与当时的
高度/真空速，换算成**瞬时动压**，再按 q 的对数分箱取最大值。

采样网格：高度 2/5/8/11/15 km × 初速 120…1050 m/s（9 档）× 3 s，每型约 2700 个样本。

### 11.3 不能实测的型号要如实说

9 个短程 IR 弹（Stinger / Igla / SRAAM 一类）内核直接拒绝：
`ValueError: Duplicate endSpeed values require a verified BLK getter decision`。
它们进 `unmeasurable` 字段并带内核原话，**不是**画一条空线了事。

## 12. 2026-11-25 第三轮的交互降级

| 改动 | 原因 |
| --- | --- |
| **去掉拖拽平移**（图1/图3） | 拖 1 动 2：屏幕像素与 viewBox 单位不等（CSS 宽度 ≠ viewBox 宽度），一个 CSS 像素等于多个 viewBox 单位 ⇒ 每次拖动都被放大一倍 |
| 缩放锚点改成**图心** | 不再依赖任何屏幕→图内坐标换算，任何 CSS 尺寸下行为一致 |
| **图2 去掉缩放** | 它是（高度, 速度）对照图，放大只会裁掉刻度、反而读不出数 |
| **沙盒只留左转一半** | 右转与之严格对称，画上去只是把图拉宽一倍 |

## 12.1 缩放范围收紧（2026-12-04 用户口径）

用户原话：「滚轮放大区域过大了，一不注意就容易在图1和3上触发缩放，去除图1缩放能力，图3严格限制在框线内」。

| 改动 | 做法 |
| --- | --- |
| **图1 去掉缩放** | `maneuver2d.js` 里 `zoomOf / zoomSet / zoomedProject / bindZoom / ZOOM` **整块删除**（不是留着不调用），投影回到默认那一条；`index.html` 撤掉 `man1zin/man1zout/man1zreset`；`app.js` 撤掉接线 |
| **图3 只认框线内** | `maneuver3d.js` 新增 `insidePlot(svg, ev)`；wheel 与 dblclick 都**先判框线再 preventDefault**（顺序反了等于整块宿主照吃滚动） |
| **标签不乱跑** | 末端标记/引线/型号标签挂进 `#m3d-clip` 裁剪层；抬头、轴题、图例仍在框外 |

判据：`-k zoom`（4 项，含 2 条反证）—— 图1 源码里一个缩放出口都不许留、按钮 id 不许回页面；
图3 的 wheel 必须先 `insidePlot` 后 `preventDefault`、降级分支必须 `return true`、`drawEnd(plotted,` 必须在裁剪层里。
（2026-12-31 §17 重做视口后，旧的两个缩放实现细节全部替换；「图1 不缩放」与「图3 只在框线内响应」这两条口径不变。）

## 13. 双脉冲弹在这一页的口径：**只覆盖第一脉冲**（2026-12-01）

本页两处实跑（`_sample_envelope` 的最大过载包线、`track` 的最大过载转弯）都把目标摆在
**1000 km 外，永远打不到**。这个设置对单脉冲弹毫无影响，但对 PL-15 这类**条件点火**弹会出问题：

> 游戏的第二脉冲由三道锁触发，其中第二道是"接近率 / 剩余命中时间"。
> 目标在 1000 km 外 ⇒ 这两个量**无从判定** ⇒ 任何"自动点火"都只能是猜。

所以这一页**显式声明**：`launch.motor_start_times_s = (0.0, 600.0, …)`，即
「第一脉冲照常，后续脉冲推迟到 600 s」—— 600 s 是内核 `validate()` 允许的上界，
而实际时域是 3 s（包线）/ 9 s（转弯），等价于"这一段不点火"。

**质量仍是整枚弹**（燃料没烧就还在弹上），动力只有第一段。这是**声明**，不是近似：
页面上该弹的曲线说的就是"第一脉冲能做到多少"，而不是"这枚弹最终能做到多少"。

实现：`solver.first_pulse_only(native)`（单 motor 弹返回 `None` = 内核默认，一字不动）。

⚠ 不要把这条与包线图/三维图/沙盒混起来 —— 那三处的目标是真的，`solver.run()` 会**自动**
按三道锁做两遍法（见 `docs/PLAN-B-ARCHITECTURE.md` §15）。


## 14. 2026-12-05 审计：实测包线有 91 个点物理上不可能 + 理论替代方案

用户问：「能否把机动包线换成理论呈现而不是实测数据？先前用公式呈现时与机动沙盒误差较大。」

审计 `results/maneuver_envelope.json`（109 型 × 15 个 q 层 = 1500 点），与**纯气动上界**
`n ≤ q·SL·CyMaxAoA/(m_dry·g0)` 逐点比：

* **91 点（6.1%）超过上界 2%**，其中 **13 点超过 2 倍**；
* 最差 **MICA @ q=5 kPa：31.7 G，上界 2.3 G ⇒ 13.9 倍**。

根因：`_sample_envelope` 每帧取 `trajectory_normal_g`（内核 `wt_missile.py:2828` 附近），
它是**加速度里垂直于速度的那一份**（含**推力法向分量**、不含重力），再按 q 分箱**取 max** ⇒
画出来的是"这一档 q 里出现过的最猛一瞬"，不是"能稳定拉多少"。

⇒ 结论与后续（**准稳态理论 + 声明状态**、与沙盒对齐的口径、三条可选路线、闭式理论对拍数字）
写在 `docs/MANEUVER-THEORY-VS-MEASURED.md`，复现脚本 `spikes/maneuver_theory_audit.py`。
本节不改代码，只记录"为什么现在这张图的名字与它画的量不一致"。


## 15. 2026-12-27：开始机动标点 + 右下角局部放大（含 9X / R-73 / R-74 分段 PID 观察）

用户口径（2026-12-27）：在机动沙盒图上「添加标点展示开始机动也就是考虑机动延迟后的时间和位置；
并在轨迹最不容易到达的右下角放这些位置的局部放大图」。随后更正观察：**游戏实测 9X / R-73 / R-74
这类多段 PID 会先较为直飞一段距离再猛回头，而我们的网站基本看不出**，需要排查是我们的机动延迟还是
分段 PID 口径有问题。

### 15.1 实现（只改前端，不改数据层/内核物理；不重算 `results/maneuver_envelope.json`）

- `maneuver3d.js` 新增纯几何函数（node 探针逐值钉住）：
  - `M.delayFor(data, key)`：从同一份 payload 的 `missiles[]` 读该弹的 `delay_s`（缺字段/旧产物按 0，不猜）；
  - `M.trackFor()` 返回结果补上 `delay_s` 与 `t_end_s`（原先这两个字段在返回对象里丢了）；
  - `M.startPoint(track)`：按 `delay_s / t_end_s` 的时间比例在 `left` 采样点之间**线性插值**，返回
    `{t_s, x, z, index, duration_s}`。轨迹 9 s 共 61 点（0.15 s/点），delay=0.3 s 正好落在采样点；
    delay=1.0 s 落在 0.90/1.05 s 之间，所以必须插值而不是取最近点（9X 得 x≈369.3 m 而不是 391 m）；
  - `M.trackSlice(track, tEnd, durationS)`：从发射点截到 tEnd（含端点插值），用于局部放大只画初始段；
  - `M.insetRectOf(rect)` / `M.insetInnerOf(box)`：固定在主画区右下角、离右/下边 12 px 的 inset 盒（252×184）；
    主图缩放时 inset 不跟着动。
- 主图：每条已选轨迹在开始机动位置画空心菱形 + 实心小圆心（`g.m3d-startmark`，基准弹菱形更大/线更粗），
  `data-start-t/x/z` 与 `<title>` 写「开始机动：t = … s · x = … m，z = … m」；悬停即可看到每枚弹的时间与位置。
  `drawLaunch` 的「发射点 (0, 0)」挪到轴线下方，避免挡住 z=0 处的开始机动标点。
- 右下角局部放大图（`drawInset`，`g.m3d-inset`）：不透明卡片底（`app.css` 的 `.m3d-inset-bg` 用 `var(--card)` / `var(--line)`，
  不新增色值）；画 x/z 等比例的局部坐标系（`M.fitPoints` 同一个 s）与 x 轴刻度；局部轨迹 = 发射到
  `min(track_duration_s, max(delay_s) + 1.35 s)` 的各弹 slice，标点同主图（`data-where=inset`）。
  图例加一行「◇ 开始机动 = 延迟结束（t = delay_s）；右下角是这些位置的局部放大」；html 副标题与 app.js 的 `man3notes` 同步更新。
  ⚠ inset 是固定叠加在右下角的：用户口径就是放在轨迹最少到达的角落；只选少数弹时，个别大半径弧段的下半部可能被它盖住。
- 不改 `results/maneuver_envelope.json` 的 schema/字段：`delay_s` 已经在 `missiles[]`，时间由 `t_end_s` 与 `left.length`
  推得（61 点/9 s）。因此不用等全量重算，现有/归档版本数据直接可用。

### 15.2 对「游戏先直飞再猛回头、网站看不出」的复核

- 拉取线上当前 payload（`maneuver.js` 的 solver.data_version = **2.63.0.47**，184 型 / 4900 条轨迹）核对：
  - 9X `us_aim9x_block_2_sidewinder`、R-73、R-74M、R-74M2 的 `delay_s` 都是 **1.0 s**；PL-12 / MICA 是 **0.3 s**；
    `il_python_4` 1.2 s、`il_python_3` 1.5 s、`uk_aim132_asraam` 1.2 s、`su_pl5e2` 1.5 s。
  - 在 11 km / 300 m/s 的网格点：9X 的 `delay_s` 完全落在 (369.3 m, 0)；z 到 1.20 s 仍为 0，1.35 s 为 4 m、
    1.50 s 为 11 m、1.80 s 为 40 m、2.10 s 为 87 m；R-73 delay 点 (373.0, 0)，R-74M2 (363.7, 0)。
    PL-12 delay 点 (98.0, 0)，0.60 s z=1 m、0.90 s z=10 m。
  - 也就是说**网站的数据里本来就有「先直飞再拉起」**：9X/R-73/R-74 在 11 km/300 m/s 下要先直飞约 1.0–1.2 s
    （370–460 m）才开始出现可辨的横向位移；此前主图横向跨约 5 km，这一段只占 ~10 px，肉眼自然看不出。
    新加的 inset 把前 ~2.8 s 的局部单独放大，正好把这段直飞和随后快速抬头展示出来。
- 用内核实跑 9X（2.62.0.21，11 km/300 m/s，逐 0.05 s 读 `trajectory_normal_g`）对照「有延迟」与「无延迟」：
  - delay=1.0 s：t≤1.00 s 法向过载 ~0.8–1.0 G（直飞）；1.10 s 2.6 G → 1.15 s 8.4 G → 1.20 s 13.1 G →
    1.25 s 17.8 G → 1.30 s 20.8 G，随后在 ~20.5 G 附近；
  - delay=0：0.20 s 已 6.9 G、0.30 s 13.6 G、0.40 s 15.1 G（z 已 3.1 m），没有直飞平台。
  ⇒ **「先直飞再猛回头」主要是当前沙盒的 `delay_s` 造成的**；这个 1.0 s 来自 `guidance.warmUpTime=1.0`（9X/R-73/R-74 的 blk），
  不是分段 PID 独自制造出来的。
- 分段 PID 的现状（`vendor/wt-missile/wt_missile.py` 未改）：这批弹的 `guidanceAutopilot` 有 `pid0..pid3` 时间表
  （2.62.0.21 上 9X：0.8 s / 1.5 s / 5.25 s / 5.3 s 四段；R-73 与 R-74M：0.8 / 1.5 / 4.8 / 4.9 s；R-74M2 末段 6.25 s），
  `Controller.pid()` 用 `_interp(table, age)` 在线性插值各段 `prop/intg/diff/intgLim`。沙盒的 `max_turn_class`
  只覆盖 `guide()`：延迟期间 `request=0` 且直接 `return zeros(2)`，延迟后 `request` 给满侧向过载并调用同一个
  `self.controller.pid(...)` —— 所以内核的分段 PID 增益仍按 age 生效。
  ⚠ 本轮没有改动延迟公式（`warmUpTime + timeOut`，2026-11-25 口径）或 PID 插值口径；如果后续排查确认这两者之一要改，
  改 `maneuver.py`/内核后重新生成轨迹即可，前端的开始机动标点/inset 会自动读取新的 `delay_s` 与 `left`，不需要再改。
- 判据：`tests/test_maneuver.py` 新增 3 项（`...start_point_and_inset_math` 逐值验插值/slice/inset 右下象限；
  `...renders_start_markers_and_lower_right_inset` 用真 DOM 桩验主图 3 个标点、inset 内 3 个标点、3 条局部轨迹、
  位置/标题、zoom 后 inset 不动；`...page_copy_documents_delay_markers_and_staged_pid` 锁文案与导出函数）。

### 15.3 2026-12-28 追加：inset 内可见的「时间、距离」数据标签

用户反馈（2026-12-28，配图）：「标点可见，但我需要的是时间、距离的数据标签」——上一版的 t/x/z 只在
`<title>` 悬停里，截图上没有直接显示。

- `M.startPoint()` 增加 `dist_m = hypot(x, z)`（距发射点距离；延迟期间直飞 z=0，数值上就是 x），
  `drawStartMark` 的 `data-start-d` / title 也带上它：`t=… s · 距发射点 d=… m（x=…，z=…）`。
- inset 内每个开始机动菱形旁新增**可见数据标签**：`1.0s · 369m`（格式 `时间s · 距发射点m`），
  文字颜色沿用页面文字色（`st.text`），`.m3d-startlabel{paint-order:stroke;stroke:var(--card);stroke-width:2.4px}`
  在压到曲线时保留卡片色描边；细引线（颜色 = 该弹曲线色）从菱形引到标签。
- 标签排版：`M.packStartLabels(items, bands, opt)` 把标签在 inset 内按行排成表格状（不是逐个贴边互压）：
  优先用 z=0 线下方的空白带（再不够用上方），每行在 x 方向按真实标签宽度找最近空位、避让其他标签；
  13 弹默认选择下全部 `data-kept=1`、无互压。inset 宽度由 252→270（高仍 184）给 4 个/行留空间；
  底部说明改为「标签：时间(s) · 距发射点(m) · x/z 同比例」；图例第三行与 app.js 读图说明同步（不再只写悬停）。
- 判据更新：`-k start_point` 增 `packStartLabels` 两标签挤一起必须分开、`dist_m` 逐值（p1=40、p2=hypot(90,4)、…）；
  `-k renders_start` 增 3 个 `.m3d-startlabel` 的 text（0.2s·40m / 0.45s·91m / 0.0s·0m）、全在 inset 且 `kept=1`；
  `-k page_copy` 增标签/halo 契约。`-k maneuver` 69/69、`-k version_select` 16/16；全量项数仍 859。
  ⚠ 主图上的 13 个标点挤在原点几十像素内，所以时间/距离文字标签只画在右下角局部放大图里；主图悬停菱形仍看 t/x/z。
  真浏览器（live 2.63.0.47 数据、13 弹选择）：inset 内 13 个标签全部可见且不重叠，例：9X「1.0s · 369m」、
  R-74M2「1.0s · 364m」、il_python_4「1.2s · 474m」、su_pl5e2「1.5s · 845m」；单选 9X 时也显示「1.0s · 369m」。

### 15.4 2026-12-28 追加：时间/距离标签文字改用对应曲线颜色

用户反馈：「标签页带颜色或者名字方便区分喵」。不改标签的尺寸/行式排版，只把 inset 里 `.m3d-startlabel` 的
`fill` 从统一文字色 `st.text` 改成该弹实例色 `it.color`（= `palette()` 给它的轨迹色；基准弹 = `base_color`）。
现在菱形、引线、标签文字、主图曲线四者同色；`data-key` / `data-start-t/d` 仍在，悬停菱形有名称与 x/z。
图例第三行改「右下局部放大标时间/距离，标签颜色同曲线」；inset 底部改「标签：时间(s) · 距发射点(m) · 文字颜色同曲线 · x/z 同比例」；
app.js 读图说明补「标签文字颜色与该弹曲线一致」。

判据：render 探针新增读取每个 `.m3d-startlabel` 的 `fill` 与每个 `.m3d-track` 的 stroke，断言 A/B/C 三个标签分别等于
各自曲线颜色、三者互不相同、且不是统一文字色 `#555555`；copy 测试增「标签文字颜色与该弹曲线一致」与 `fill: it.color` 契约。
真浏览器（live 2.63.0.47 数据、13 弹选择）：13 个标签的 fill 与各自曲线 stroke 逐项相等（如 9X #36d32f、R-74M2 #388E3C、
il_python_4 #dc5985）；13 个 `data-kept=1` 仍全部无互压，截图确认可读。

### 15.5 2026-12-31 紧急加更：局部放大图改到左下角 + 左下角隐藏/显示开关

用户口径：「局部放大图改为左下角且在左下角添加隐藏/显示开关」。

- `M.TOGGLE = { w: 118, h: 21, gap: 6, margin: 12 }`；`M.insetRectOf()` 改为 `x = rect.x + 12`、
  `bottom = toggle.y - 6`（贴左；box y=285、h=184、w=270 不变），即左下角；`M.insetToggleRectOf(rect)`
  返回左下角按钮矩形（x=rect.x+12, y=rect.bottom-12-21）—— inset 与开关都固定在左下角且不随主图缩放。
  （§15.1–15.4 里“右下角”的旧位置口径由本节取代。）
- 开关是 SVG 内 `g.m3d-inset-toggle[role=button][tabindex=0]`（`aria-pressed`/`aria-label`），带小方框 + ✓/空框
  + 文案「隐藏局部放大」/「显示局部放大」；点一下（或键盘 Enter/Space）切换。状态按宿主存
  `host._m3dInsetHidden`（默认 false；跨重画/切弹保留），helper：`M.insetHiddenOf / setInsetHidden / toggleInset`。
  隐藏时只不画 inset 及其轨迹/数据标签；主图开始机动菱形/曲线/开关本身仍在；再点恢复。
- CSS：`.m3d-inset-toggle{cursor:pointer}`、`.m3d-toggle-bg{fill:var(--card);stroke:var(--line);stroke-width:1}`、
  focus 边框 `var(--accent)`（不写色值）。
- 文案：图例第三行改「左下局部放大（可隐藏）标时间/距离，颜色同曲线」；index.html 副标题改「左下为局部放大（可隐藏/显示）」；
  app.js 读图说明「左下角插图…左下角按钮可隐藏/显示」。
- 判据：math 测试验 `tog` 在左下角、`box.y+box.h == tog.y-6`；render 测试点击开关后 `insetGroups=0`、
  `labels=0`、`mainMarks=3`、文案变「显示局部放大」；再点恢复 `insetGroups=1`、`labels=3`；copy 测试锁新文案/helpers/CSS。
  真浏览器（live 数据 13 弹）实测：隐藏后 inset 与 13 个标签消失、文案变「显示局部放大」；再点恢复。

## 16. 2026-12-31 紧急加更：远射性能散点里的 PL-15 双脉冲「仅一级」独立点

用户口径：「针对 PL-15 双脉冲导弹额外考虑只燃烧一级的情况作为单独点」→ 经确认：**在远射性能散点图里**，
「仅一级」实质上类似一枚单独的弹、拥有独立坐标；**选 PL-15 时会同时自动添加这两个点**（全燃主点 + 仅一级点）。

- **数据（`catalog.py` / `bg.py`，只加派生字段，不改主字段）**：
  - `bg.point_of_mass(entry, m_dry, version)`：与 `point_of` 共用 `_point()`，只把燃尽质量换成给定值。
  - `catalog.stage1_point_of(native, version)`：仅 `cn_pl15`、且 `stages_of` ≥2 时返回
    `{dv, bc, gamma, ginv, dry_kg}`：ΔV = `mapping.vacuum_dv(stages[:1])`（只第一段推进）；第一段烧完后第二段装药还在弹上 ⇒
    `m_dry = stages[0][1]`，β/γ 走 `bg.point_of_mass`。其他弹返回 None。
  - `catalog.SCHEMA` 3→**4**；`cn_pl15` 行新可选字段 `stage1`（其余行不变；旧归档没有该字段仍可用）。
  - 本地 2.62.0.21 重算结果（也写入 `results/missile_catalog.json`）：全燃 `ΔV=1306.363, β=3063.965, γ=92.876, ginv=0.010767`；
    **仅一级** `ΔV=1016.215, β=3475.926, γ=105.363, ginv=0.009491, dry_kg=135`。
- **前端（`figs2d.js`）**：
  - `buildSel()` 在压入 PL-15 主点后，若该行有有限 `stage1`：克隆一份，`inst = id+'~stage1'`、
    `label = 主label+'（仅一级）'`、dv/bc/ginv 用 stage1 的独立坐标（gamma 只在目录/后端 stage1 里保存，figs2d 的零物理词检查不允许前端出现 gamma）、`hollow: true`、
    `title = 标签 + ' · 只烧第一脉冲'`（renderPlane/renderBg 再自动追加本图的 ΔV/β 或 β/ginv）；颜色同主点，但空心圆区分。
  - `dots()` 支持 `hollow`：fill `#ffffff`、stroke = 该点颜色、stroke-width 1.8、`data-hollow=1`（主点仍是实心）；
    `renderPlane` / `renderBg` 都传 `hollow`，因此 **ΔV–β 与 β–ginv 两张散点都同时出两个点**。
  - 旧归档里没有 `stage1` 字段 → 只画全燃点（向后兼容；本轮不重算旧 `versions/<tag>/catalog.json`）。
- **判据**：`test_catalog.py` 增 `test_pl15_stage1_point_is_independent_and_only_on_pl15`（仅 PL-15 有、
  stage1<主点 ΔV、β 更大、ginv 更小、helper 逐值一致）；`test_figs2d.py` 增 node 探针
  `test_pl15_stage1_auto_adds_a_separate_hollow_point_when_pl15_selected`（两张图各 2 点、main/仅一级 inst、hollow/填色/标题/
  坐标不同、无 stage1 时退回 1 点、PL-12+PL-15 混合 3 点）。真浏览器（本地新 catalog）选 PL-15：
  ΔV–β 图 2 点 `cn_pl15`（实心）+`cn_pl15~stage1`（空心），标签 `PL-15` / `PL-15（仅一级）`，坐标 1306.4/3064.0 与 1016.2/3475.9；
  图2 同样 2 点（β 3064/3475.9，ginv 0.01077/0.00949）。

### 16.1 2026-12-31 追加：三维空间图（图3 / β–ginv–ΔV）同步 PL-15「仅一级」点

用户反馈：「三维空间图没有同步」。前面只改了 ΔV–β / β–ginv 两张 2D 散点，3D 图3 的 `modelOf()` 仍只输出主点。

- `fig3.js` `modelOf(catalog, keys, st)`：仅当 `keys` 显式包含 `cn_pl15` 且该行有有限 `stage1` 时，在主点后追加一个独立点：
  同样 `key: 'cn_pl15'`、`label = 主 label + '（仅一级）'`、`dv/beta/ginv = stage1`、`hollow: true`；追加发生在
  `fig3Axes(pts)` 之前，所以三根轴域把仅一级点也包进来（不会被裁到盒外）。`keys=null` 的旧全量调用口径不变。
- `viewer.buildCloud()`：普通点仍走 disc 程序 `B_HIT`（size 0.020）；`hollow` 点走现成的 ring 程序 `B_MISS`（FS_RING，size 0.032）
  → 三维里是空心环，与 2D 空心圆同一语义。颜色仍按 `it.key === baseKey` 决定（PL-15 当基准时主点+仅一级环同为绿，否则同红）；
  标签由 `paintLabels()` 的 `d.points` 自动带上；`labels` 用主 label 派生的「（仅一级）」。
- 旧归档 catalog 没有 `stage1` 时：3D 也只画一个主点（向后兼容）；选 PL-12 等其它弹不会多出环。
- 判据：`tests/test_fig3_static.py` 的 NODE_HOST 增 `models` 读取，新测试
  `test_fig3_model_syncs_the_pl15_stage1_hollow_point` 验：`modelOf(cat,['cn_pl15'])` 2 点（main hollow=false / 仅一级 hollow=true、
  坐标等于 stage1、labels 区分、三轴 lim 包住仅一级）；无 stage1 回退 1 点；选 PL-12 仅 1 点。`-k fig3` 87 通过 / 3 跳过 / 0 失败。
  全量项数 861→**862**；`make_dist --sync-docs` 更新计数。
- 真浏览器（部署后）：选 PL-15 的远射性能页，2D 两张散点各 2 点，**3D 图3 里同时看到实心主点和空心仅一级环（两处位置不同）**；
  标签含「cn_pl15」「cn_pl15（仅一级）」。


## 17. 2026-12-31 机动沙盒视口重做：缩放 + 拖动平移（从头构建）

用户口径：「为机动沙盒图加入缩放能力，不参考此前旧版的缩放实现，从头构建」「不止缩放，还有有拖动能力」。

- **旧实现整套删除**（不是留着不调用）：`maneuver3d.js` 的 `M.ZOOM / M.zoomOf / M.zoomSet / M.scaled / M.resetZoom / bindZoom`、
  宿主上的 `_m3dZoom / _m3dZoomBound`、`fit.panX/panY`、中心锚点滚轮与旧 dblclick 绑定全部移除。
  `maneuver2d.js` 的图1 不缩放口径（§12.1）保持不变。
- **新视口状态**：宿主 `host._m3dViewport = { k, dx, dy }`（重画/切弹保留）。k 是相对 `fitPoints` 的倍数
  （1..40）；dx/dy 是相对画区中心、以 viewBox 像素计的平移。
  屏幕 = 画区中心 + k·(适配投影 − 画区中心) + (dx, dy)；只有唯一比例 `s·k`，x/z 仍共用一个比例（放大后圆还是圆）。
- **纯函数**（node 可逐值）：`viewClamp`、`viewStateOf/viewStateSet`、`viewFit`、
  `viewZoomedAt`（指针锚定：锚点底下的画面保持不动）、`viewPanned`（叠加屏幕位移，1:1）。
  平移夹取 `|dx| ≤ (k−1)·rect.w/2`、`|dy| ≤ (k−1)·rect.h/2`：放大后的原画区永远盖满框线，
  拖不出空白，也不会把图拖丢。
- **指针坐标**：`clientToView` 首选 `svg.getScreenCTM()`（含 CSS 缩放），拿不到退到 `getBoundingClientRect()`
  + `preserveAspectRatio="xMidYMid meet"` 的等比映射；两者都拿不到返回 null。
  滚轮以指针 viewBox 坐标为锚（factor = 1.0015^(−deltaY)，deltaMode 归一）；拖动每步把两次 client 坐标
  都换成 viewBox 再相减，所以任何 CSS 宽度下都 1:1 跟手 —— 旧版 2026-11-25「拖 1 动 2」的根因正是直接拿 CSS 像素当 viewBox 单位。
- **交互**：
  - 框线内滚轮 = 以指针为锚缩放（向上滚放大）；框线外放行页面滚动（先 `insidePlot` 再 `preventDefault`）。
  - 放大后、框线内按住拖动 = 平移。移动/松手监听挂 window（每次重画会替换 SVG，节点上的 pointer capture 会随节点一起丢）；
    `pointercancel` / `blur` 兜底；非主键、非主指针、以及按在 inset 开关上都不启动拖动；
    放大时 SVG `touch-action:none`，光标 grab（拖动中 grabbing），适配视图恢复默认。
  - 双击框线内 = 复位；卡片右上 − / ＋ / ⟲ 走 `M3.zoomBy(host, factor)`（缺省锚点 = 画区中心）与 `M3.resetView(host)`。
  - 标题栏新增 `#man3zoom` 标签：`M.onViewChange` 回调 → app.js `manSyncZoom()` 显示「缩放 N×」，1× 时隐藏
    （不再把倍数写进图内右上角，那里会压住复制/导出按钮）。
  - 放大/平移后末端点已出框的轨迹不再画末端标签（否则标签全挤到框角）；框内的照旧 `labelLayout` 避让，
    基准加粗随 item 走。半径环、轨迹、开始机动菱形、发射点随视口；左下 inset 与隐藏/显示开关仍固定不动。
- **文案**：index.html 卡片副标题与读图说明改为「框线内滚轮缩放 · 按住拖动平移 · 双击复位」；按钮 title 注明以图心为锚；
  app.js 图注同步。
- **判据**：
  - `test_sandbox_viewport_is_rebuilt_from_scratch`：旧缩放出口整套不存在；新纯函数与 wheel/pointerdown/dblclick、
    window pointermove/up、pointercancel/blur 都在；app.js 只接 `M3.zoomBy/M3.resetView`，含 `manSyncZoom`/`onViewChange`；
    index.html 有「按住拖动平移」与 `#man3zoom`。
  - `test_sandbox_view_model_zooms_at_pointer_and_pans_1to1`：3× 等比例；指针锚定前后误差 <1e-9；
    `viewZoomedAt({k:2},→3.4,锚点)` = `{dx:−42, dy:28}`；`viewPanned` 1:1；k=2 时夹到 ±286/±237；k∈[1,40]；
    `clientToView`（1440×1120、left 10/top 20 → 2×；client(610,320) → view(300,150)）；insidePlot 内/外/映射失败三态。
  - `test_sandbox_viewport_wheel_and_drag_are_really_wired`：node DOM 桩真喂事件 —— 框外滚轮不拦不缩、
    框内放大且 `preventDefault`；按下→window `pointermove` 位移 (40,15)→dx/dy +40/+15；超界拖到夹取上限；
    `pointerup` 清掉拖动状态与 window 监听；双击复位；适配视图/inset 开关上按下不启动拖动；重画多次 wheel 监听仍只有 1 份。
  - `test_sandbox_viewport_only_reacts_inside_the_frame` + 反证（删 `insidePlot` / 把 `preventDefault` 提前都必须红）；
    `_START_RENDER_PROBE` 用 2.5×（dx=30, dy=20）验 inset 不动、`pixelsPerMeter` 正好 ×2.5。
  - 真浏览器（本地站，左栏 13 枚选中、11 枚有轨迹）：鼠标在 (670,401) 滚轮 −240 → `k=1.4329, dx=16.28, dy=−3.63`，
    锚点反算 (300.12,279.82)（鼠标坐标取整前为 300,280）；按钮 + 两次 → k=1.8225；
    按住从 (670,401) 拖到 (720,430) → dx 16.28→85.36、dy −3.63→36.43（≈ +69.08 / +40.07 viewBox 像素，1:1）；
    拖动中 cursor=grabbing、松手 grab；双击复位 k=1/0/0；连点 + 到 40× 封顶；框线外顶边滚轮不缩放且页面滚动 +200px；
    标题栏显示「缩放 1.43×」；inset 11 标签、主图 11 个开始机动菱形不变。


## 18. 2027-01-01 局部放大图像图片一样改大小（拖边框 / 四角）

用户口径：「顺手小功能：局部放大图像图片一样可以拖住边框和顶点改变窗口尺寸」。

- **交互**：局部放大图边框上画 8 个手柄（4 角 + 4 边中点），另有整圈 8px 透明的边框命中带。
  拖四边只改那一维（对边固定），拖四角同时改宽高；不翻面、不丢失。
  命中用 `M.insetDirAt(box, x, y)` 纯几何判定（四角优先），不依赖具体 SVG 节点，所以重画后也能抓。
- **约束**：最小 180×120；不超出主画区（x/y/右/下都被夹住）；底边不超过左下开关上方 6px（开关始终可点）。
  默认仍是左下角 270×184（`M.insetRectOf` 不变）。
- **状态**：`host._m3dInsetBox = {x, y, w, h}`（viewBox 坐标）；重画 / 切弹 / 主图缩放 / 隐藏再显示都保留。
  没有存状态时用默认 box；读时统一走 `M.insetBoxOf(host, rect)`（总会夹一次），写时 `M.insetBoxSet`。
- **与主图交互的优先级**（pointerdown）：① inset 边框/四角/四边命中 → 改 inset 尺寸（任何主图缩放级别都可用）；
  ② 点在 inset 内部 → 不拖主图（小窗是独立对象）；③ 其余、主图已放大 → 拖动平移主图。
  窗口移动/松手事件挂 window（沿用上一轮的 `followPointer`；每次重画替换 SVG 也不会丢）；主图视口不受 inset 改尺寸影响。
- **渲染**：`drawInset(..., box)` 用传入的 box；手柄/透明边框只随 inset 一起绘制（隐藏时连手柄一起消失）；
  x 刻度数量随窗口宽度自适应（`floor(inner.w/55)`，2..6 档）；下方注脚按宽度选「长/中/短」文案，窄窗不溢出；
  手柄色只用 CSS 主题变量（`.m3d-inset-handle{fill:var(--card);stroke:var(--line)}`，悬停 `var(--accent)`）；
  光标按 `data-inset-dir` 给 `ns-resize / ew-resize / nwse-resize / nesw-resize`；拖动中根光标同向（`M.insetCursorOf`）。
- **文案**：index.html 卡片副标题在「左下为局部放大（可隐藏/显示）」后追加「可拖边框/角改大小」；app.js 读图说明新增一段
  「局部放大图像图片对象一样可以改大小：拖四边只改那一维，拖四角同时改宽高…最小 180×120…」。
- **判据**：
  - 纯数学（`test_sandbox_view_model_zooms_at_pointer_and_pans_1to1` 内）：默认 `{64,285,270,184}`；
    `insetClamp` 下限 `{52,34,180,120}`、上限 `{52,34,572,435}`；八向 resize 逐值：
    east+60→w330；west−100→x 夹 52（w282）；west+100→x=154、w=180（不缩到最小以下）；south+50 停在 469；
    north+100→y=349、h=120；nw(−100,−100)→{52,185,282,284}；se(60,30)→{64,285,330,184}；
    `insetDirAt` 四角/四边/band/内部/外侧；`insetCursorOf` 四种；`insetBoxSet/Of` 持久与下限。
  - 渲染（`test_inset_renders_eight_handles_and_uses_the_saved_box`）：8 个手柄（dir 排序后 `nw,n,ne,e,se,s,sw,w`）、
    4 条透明边；自定义 box `{100,180,330,210}` 传入后 bg/inner/手柄全跟；极端 box 进渲染夹到 `{52,34,572,435}`；
    隐藏时 inset 组与手柄都为 0，再显示仍为 `{100,180,330,210}`。
  - 事件（`test_sandbox_viewport_wheel_and_drag_are_really_wired`）：西边从中点 (64,377) 拖到 (94,377) → box `{94,285,240,184}`、
    主图视口逐字不变；nw 角从 (94,285) 拖 (−100,−60) → `{52,225,282,244}`；松手后 window 监听清空；
    在主图 2× 时点 inset 内部 → 既不拖主图也不改 inset。
  - `test_inset_resize_has_css_affordances_and_copy`：新函数/事件接线/`m3d-inset-handle|edge|resize` 类/光标 CSS/文案都在。
  - 真浏览器（本地站，13 枚选中、11 枚有轨迹）：右边框中点拖动 +60px → w 270→352.896；再向左拖 300px → 夹到 w=180；
    左上角拖 (−40,−20)px → `{x:52, y:257.368, w:192, h:211.632}`（x 夹到主画区左边）；底边向上拖 100px → h 夹到 120；
    主图放大到 1.35× 后 inset 尺寸不变、主图平移仍可；在 inset 内按下拖动主图不动；左下开关隐藏/显示后尺寸保留、手柄随隐藏消失。
    （§15.5 里「固定」指不随主图平移/缩放；默认位置仍固定，但允许用户拖边/角改尺寸，左/上边拖时 x/y 随之变化。）
