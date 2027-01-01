# NOTES — 交接文档（结论优先；压缩上下文或换会话后看这一份即可接上）

**最后更新**：**已启用 git 管理**（`main` 分支，初始提交 `11a5976` = 启用前的全部状态）。
第二阶段——只维护 `fig_missile_bc_overlay_crossplot` 一张图并美化：
等时线步长 10 s → **1 s**、**线性拟合已彻底移除**、坐标轴范围/刻度分辨率**改用 `自动化分析` 工作流规格**（800~1110 / 2450~3850）。
第三阶段——**升力/诱导阻力升级已实现并实机验证**（全部见 **`AERO_PLAN.md`**）。
**证据规则（用户指定）：信源交付的文件包为准，聊天记录转述冲突处一律算转述错误。**
要点：① 气动三档 `legacy/mach/full`（默认 `full` = f(M) + 升力配平 + 诱导阻力），
`--aero legacy` **逐字节复现旧扫描结果**；
② 信源那个文件包里的仿真器**能在这台 Windows 上跑**（装 unicorn 即可），直接执行游戏 2.59.0.28 原生代码。
第四阶段——**标准弹落地（默认 PL-12、11 弹池自选）+ 通用 N 段有限燃烧**，见 **`AERO_PLAN.md` §14–§17**：
① 弹池 `results/missile_standards.json`（11 型，与权威 ΔV/BC 口径逐值一致），`--standard` 可切；
② 燃烧从 blk 读取（PL-12：198→160→132 kg、34 960 N/2.5 s + 12 880 N/5.0 s），
`--burn instant` **逐字节复现升级前产物**（A1 安全绳，`results/*_a1_std_refactor.*` 钉住）；
③ **与 Pro 对拍：速度偏差从 +801 m/s 降到 ≤11.8 m/s、质量/推力时序逐点吻合、
≥50 km 命中时间进 1% 以内**；
④ **高抛退出判据已换成游戏口径**（`|λ̇|≥loftTargetOmegaMax` 或 `λ≤loftTargetElevation`，逐弹从 blk 填），
<40 km 的偏差从 −57% 一次性收到 −1.7%：**全包线 9/9 可对拍、中位 0.65%、最大 2.57%、绝对误差 ≤0.23 s**；
旧口径组合变为五件套（多一个 `--loft-rule heuristic`）。
⑤ 遗留：高抛**控制器**仍顶 γ 而非 θ（朴素改法不稳定，正解是隐式解，见 `AERO_PLAN.md` §17.5）；过载滞后未做。
第五阶段——**Flash 后端落地 + 工作流升级 + 11 弹标签**（见 `AERO_PLAN.md` §18）：`backend` 成为配置/CLI 一等字段（`--backend pro` 明确报错退出，接口留给下一阶段）；新增 `src/missile_sim/provenance.py`，**workflow / sweep / 交叉图三处产物共用同一份出处块**（后端 + 标准弹名/指纹/回退 + 燃烧 + 高抛 + 气动 + dt）；工作流输入支持 `backend`/`standard`/`sim.loft_rule`，逐弹评估改为**每型用各自标准弹**，主图的"ΔV–BC 拟合关系"面板按二阶段决定**换成出处面板**，轴规格与出图元数据与交叉图共用（工作流图现在也是字节可复现的）；`iso_step` 默认 10→1 s；Web 表单加标准弹/燃烧/高抛选择器。自检 142 → **156/156**（新增 `tests/test_workflow.py` 14 项）。
另：逐项对照 `charts.md` 后确认交叉图**本来就合规**（轴范围/刻度/网格/字号/点标签规格），只补了"标签全部 bold"；把标签偏移与样式抽成共用常量并把**工作流主图的 11 型标签**补上（此前只有红点没有名字），图例移出轴外避免压住 Derby/MICA/R-77 那簇。
**下一阶段已定调：美化 / 新功能 / Pro**，具体清单见 §10。

---

## 0. 30 秒接上（新会话请按序执行）

```powershell
cd E:\导弹包线图
$env:PYTHONUTF8="1"          # 中文控制台
$env:PYTHONPATH="src"        # 免安装直接跑仿真器
$env:WT_NATIVE_PKG="E:\WT\wt-missile-backend-runtime-1.0.1"   # 原生运行包（Pro 后端必需）

git log --oneline -5         # 已启用 git：main 分支，先看最近提交
git status -s                # 应干净

# 三段式流水线（见 AERO_PLAN §22）：四段可分别单跑
python scripts\pipeline.py stat                     # ① 第一层：blk 统计 → 弹池
python scripts\pipeline.py model --standard PL-12   # ② 第二/三层：一个工况 + 结构化记录
python scripts\pipeline.py scan  --standard PL-12   # ③ 第二部分：ΔV/BC 扫描（1824 工况 ≈ 44 min）
python scripts\pipeline.py plot  --iso-step 1       # ④ 第三部分：aam_fit 版式 + 等时线

python -m missile_sim                    # 旧入口单工况（Pro 后端；PL-12 命中 45.10 s）
python -m missile_sim --aero legacy --backend flash   # 旧口径回归：命中 60.81 s
python tests\run_tests.py                # 249 项自检（约 500 s，含原生用例）
```

⚠ **多进程必须从 `.py` 文件跑**：Windows 的 spawn 会重新 import 主模块，
从 `python - <<EOF`（stdin）跑会 `BrokenProcessPool`。

读文档顺序：**本文件 → `README.md`（权威规范：模型/口径/产物/局限）→ `AERO_PLAN.md`（§22 三段式架构、§19~21 Pro 口径）→ `AGENTS.md`（仓库约定、数据源、提交约定）**。

---

## 1. 一句话状态

`E:\导弹包线图` 下是一套**三段式流水线**：**模型（三层：输入/计算/输出）→ ΔV/BC 扫描器 → 绘图**。
模型层默认走 **Pro 后端**（信源包里执行游戏机器码的原生仿真器）；扫描器改基准弹的**推力倍率与 CxK**
来扫 `(ΔV, BC)`，结果带版本戳与时效判定；绘图是 **`aam_fit` 版式 + 等时线叠加**。
基准弹默认 **PL-12**（11 弹池可选）；50 km 迎头 / 10 km / 300 对 −300 m/s 下 PL-12 命中 **45.10 s**。
Flash 快模型保留为近似档（`--backend flash`，无原生包时可用），**不再是正式口径**。

---

## 2. 当前产物清单（按用途）

| 类别 | 文件 | 说明 |
| --- | --- | --- |
| **本阶段唯一主图** | `figures/fig_missile_bc_overlay_crossplot.png`（+`.pdf`/`.svg`） | **交叉图**：1 s 等时线（按命中时间着色 + 色标）+ 最新版 11 型弹值；120C 加环为高抛基准；**无拟合线** |
| 主图 | `figures/fig_sweep_isotime_baseline.png` | 等时线 + 散点（ΔV 800~1500 × BC 1700~4000，2 s 步长） |
| 工作流 | `figures/workflow_<tag>_main.png` / `_detail.png` | 自定义输入 → 等时线 + 弹点 + 拟合 + 逐弹结果表 |
| 辅助图 | `fig_range_sweep.png`、`fig_loft_family_baseline.png`、`fig_traj_baseline.png`、`fig_baseline_time_baseline.png` | 距离/高抛角/单弹道/存速曲线 |
| 数据 | `results/cases_baseline.csv`、`isolines_baseline.csv`、`summary_baseline.json` | 360 工况逐点结果、等时线顶点、扫描摘要 |
| 数据 | `results/missile_points.json` | **最新版弹值（出图默认口径）** |
| 数据 | `results/missile_shot_crossplot.json` | 交叉图的全部出图参数（轴规格/网格/等时线等级/命中率）+ 11 型逐条结果 |
| 数据 | `results/base257_missiles.json`、`missile_sources_all.json` | 2.57 基线（对照）、三套口径快照+拟合 |
| 数据 | `results/version_metrics.json`、`blkx_vs_table_vs_figure.json` | 各版本 ΔV/BC、历史三方对照（核对用，已不出图） |
| 历史 | `results/reference_fig.png`、`reference_points.json` | 用户提供的参考图与其像素点（**不再进图**） |
| 方案文档 | `AERO_PLAN.md` | **气动升级的评估、实施与实机验证**（公式验收、冲突裁决、α 闭合方式、量化影响、§9 原生对拍） |
| 探针 | `scripts/probe_aero_upgrade.py` → `results/aero_upgrade_probe.json` | 三种阻力口径同工况对比；**不改模型**（运行时替换 `_accel`） |
| 气动代码 | `src/missile_sim/aero.py`、`tests/test_aero.py` | 三档气动模型（f(M)/F(M) 双实现、升力配平、诱导阻力）+ 28 项对拍测试 |

---

## 3. 权威口径（唯一来源，改这里才改口径）

`E:\WT\War-Thunder-Datamine\自动化分析\skills\wt-aam-analysis\scripts\plot_version_compare.py` 的 `metrics()`，
在本仓库复刻为 **`scripts/missile_metrics.py`**（逐行同式）：

```text
fu1 = mass - massEnd                      # 一级装药
fu2 = massEnd - massEnd1                  # 二级装药（无 massEnd1 时为 0）
Isp1 = force*timeFire/(9.81*fu1);  dV1 = Isp1*9.81*ln(mass/(mass-fu1))
Isp2 = force1*timeFire1/(9.81*fu2); dV2 = Isp2*9.81*ln((mass-fu1)/(mass-fu1-fu2))
ΔV   = dV1 + dV2（有二级）或 dV1
dry  = mass - fu1 - fu2 = massEnd1
BC   = dry / (CxK * (caliber/2)^2 * pi)   # caliber 在 blkx 里已是【米】
```

**两个曾算错的坑**：① 只读 `mass - massEnd` 当全部装药、按单级算（二级装药在 `massEnd1` 里）——
120A 会从 820.5 变 252、PL-12 从 932.6 变 490；② 把 `caliber` 当毫米（它是米）。
历史版本用 `git show <tag>:<路径>`（datamine 是真 git 仓库，tag 例：`2.57.1.132`）。

---

## 4. 已验证的数值（可复现）

**最新版弹值（WORK = 2.59.0.11）**，复现：`python scripts\version_metrics.py`

| 弹 | ΔV | BC | t_hit（50 km 迎头） | 弹 | ΔV | BC | t_hit |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 120A | 820.5 | 3609.0 | 62.2 s | PL-12 | 932.6 | 3078.1 | 63.3 s |
| 120C | 897.4 | 3624.0 | 59.9 s | PL-12A | 989.1 | 3245.9 | 60.4 s |
| 120D | 891.3 | 3653.8 | 59.9 s | R-77 | 965.7 | 2568.8 | 67.9 s |
| AAM-4 | 826.3 | 3683.9 | 61.5 s | R-77-1 | 1099.5 | 2705.6 | 63.2 s |
| MICA EM | 947.0 | 2636.0 | 67.6 s | Derby | 932.8 | 2567.0 | 68.8 s |
| R-Darter | 913.9 | 2631.2 | 68.5 s | | | | |

其他已核实项：

* **实机 = 解包数据**：`E:\War Thunder\warthunder.yup` 索引里 `aces.vromfs.bin`
  length=18,691,594、mtime=1789133674，与 datamine 解包源一致；实机 `content\pkg_*.ver` = `2.58.0.36`
* **版本漂移**（2.57 → 当前）：MICA ΔV −155.5/BC +649.1、120A −67.8/+745.1、AAM-4 −16.5/+594.2、
  R-77 +13.5/+378.1、R-77-1 −23.8/+409.9；Derby / R-Darter 无变化
* **WT.xlsx 表内公式复算 vs 缓存值**：32/34 列一致（例外 R-27ER 的 BC、AIM-7F high-alt 的 ΔV，工作簿自身有问题）
* 基准单工况（ΔV=865.3、BC=3624、full 档）：50 km 迎头命中 **45.11 s**、最高 15 040 m、命中点 **672.0 m/s**、高抛 11.70 s 结束
  （legacy 档：60.81 s / 14 970 m / 366.5 m/s / 14.27 s，`--aero legacy` 可逐位复现）
* 高抛角（50 km，full）：0°→45.82 s/533 m/s；10°→44.73 s/639；22°→45.11 s/672；39°→47.38 s/685
* **与游戏原生代码对拍**（信源 2 仿真器执行 2.59.0.28 ELF）：15/30/50/70 km 偏差 +3.87/+0.63/+0.25/+0.72 s
* 距离：70 km 无高抛能量耗尽未命中，有高抛 92.59 s 命中
* 网格：360/360 全命中，t_hit 45.5~86.6 s，每个 ΔV 列内 t_hit 随 BC 严格递减（等时线成立前提）
* 交叉图网格（1 s 等时线专用）：ΔV 800~1110 /10 × BC 2450~3850 /25 = **1824/1824 全命中**，
  t_hit **53.4~73.9 s**（≈ 20 条等时线：54~73 s），仿真 ~25~35 s
* 自检：`python tests\run_tests.py` → **92/92 通过**

---

## 5. 复现命令（按依赖顺序）

```powershell
$env:PYTHONUTF8="1"; $env:PYTHONPATH="src"
python scripts\version_metrics.py              # ① 权威口径：各版本 ΔV/BC（WORK + git tags）→ results/version_metrics.json
python scripts\build_missile_sources.py        # ② 生成弹值数据（最新版 + 2.57 基线）→ results/*.json
python -m missile_sim --sweep --tag baseline   # ③ 等时线扫描 → results/cases_*.csv, isolines_*.csv, summary_*.json, figures/*
python scripts\make_missile_bc_overlay.py                    # ④ 交叉图（1 s 等时线 + 着色 + 色标，默认出 png+pdf+svg）
python scripts\make_missile_bc_overlay.py --formats png      # ④' 只要位图
python scripts\make_missile_bc_overlay.py --no-colorbar      # ④'' 单色蓝线版（无右侧色标）
python scripts\workflow.py run                 # ⑤ 完整工作流（命令行）
python scripts\workflow.py web                 # ⑤' 网页表单 http://127.0.0.1:8765/
python tests\run_tests.py                      # ⑥ 自检
# 历史核对（不再进图）：extract_wt_table.py / extract_reference_points.py / compare_*.py
```

**提交（每一阶段收尾一次）**

```powershell
git status -s                                  # 先看这一阶段到底动了哪些文件
git add <本阶段涉及的文件…>                    # 不要 git add -A 夹带无关改动
git commit -m "一句话说清这一阶段做了什么"
git log --oneline -5                           # 核对
```

约定见 `AGENTS.md` "Version Control"：身份是**仓库级**的（`MK <MK@localhost>`，本机没有全局身份）、
`figures/` 与 `results/` **照常入库**（它们是交付物且可复现）、`.gitattributes` 固定 `* -text`
（行尾原样存储，**不要开 `core.autocrlf`**）、绝不把 `E:\WT` 下的东西加进来。

---

## 6. 下一阶段的接口（直接可用的接缝）

| 想扩展的方向 | 现有接缝 |
| --- | --- |
| 目标机动（蛇形/桶滚/俯冲） | `src/missile_sim/sim.py` 里目标运动只有 `tx = tx0 + vt*t`、`th = target_alt`；`Case` 已支持 `vt/alt/target_alt/range0/mass` |
| 高度差交战 | 已实现：`--target-alt`、`Case.target_alt`、`scenario.target_alt`（单工况与批量都支持） |
| 阻力标定 | `configs/baseline.json` 的 `drag.drag_base`（现 1.0）；单工况可直接 `--drag-base` |
| 换弹/换口径 | `scripts/build_missile_sources.py` + `--source latest/base257`；`configs` 里 `mass.mass_anchor`、`Case.mass` |
| 扫描范围/步长 | `--dv-min/max/step`、`--bc-min/max/step`、`--iso-step`；交叉图默认 ΔV/10 × BC/25（配 1 s 等时线） |
| 换图规格/版式 | `scripts/make_missile_bc_overlay.py` 顶部常量：`FIG_SIZE/FIG_DPI/XLIM/YLIM/X_MAJOR/X_MINOR/Y_MAJOR/Y_MINOR/ISO_CMAP/AX_RECT/LBL_OFFSETS`；轴规格来源 = `自动化分析/skills/wt-aam-analysis/references/charts.md` §一 |
| 多工况批量 | `missile_sim.simulate_batch(cfg, dv, cxk, theta_loft_deg=…, target_alt=…, mass=…)` 返回 `BatchResult`（扁平数组） |
| 单工况含弹道 | `missile_sim.simulate_one(cfg, Case(...), record_trace=True, stride=n)` → `SimResult.trace` |
| 网页/脚本集成 | `scripts/workflow.py::run_workflow(cfg_dict, verbose=…)` 返回带 `_paths` 的汇总字典 |
| 用现成的外部工作流 | `E:\WT\War-Thunder-Datamine\自动化分析\skills\wt-aam-analysis\scripts\run_plot.py`（旧 vs 新 + 箭头 + adjustText 风格） |

---

## 7. 未解决 / 已知偏差

1. **气动已按游戏口径实现（原"缺 `f(M)`"已修）**：`D = q·S_ref·CxK·drag_base·f(M) + 诱导阻力`，
   三档 `legacy/mach/full` 默认 `full`。与游戏原生代码对拍 ≥30 km 偏差 ≤2.4%。
   剩余三条气动偏差：α 是准定常配平（非姿态量）、过载无建立时间、需求超升力峰值时诱导阻力低估。
   见 `AERO_PLAN.md` §2/§9。`--aero legacy` 可逐位复现旧数字。
2. **高抛项公式用错（残差主因，2026-09-25 由原生探针定论）**：真值 `a_loft = k_loft·(θ_loft − θ_body)`，
   **无速度因子、目标角是弹体俯仰 θ**；本项目是 `k_loft·(θ_loft − γ)·v`（乘了 v 且用 γ）。
   退出判据本身已于第五阶段换成游戏口径（`loft_exit_game`），且"退出即永久"的语义经 50 km 原生轨迹
   反解证实**是对的**。见 `AERO_PLAN.md` §19.1/§19.2；改法与 Flash 侧新增 θ 状态的方案见 §10.2。
3. **法向过载上限写死 35 g**：权威文档给的是 `staticG ≈ min(kappa·q_kPa, B)`，
   `kappa = 1000·SL·min(CyK·finsAoa, CyPeak)/(m·g)`、`B = finsLatAccel·massInit/m ≈ 51 g`。
   ⇒ 10 km/300 m/s 只有 **5.7 g**；高动压侧被 B 卡在 51.3 g。本项目 `reqAccelMax = 35 g` < B，故 B 当前不生效。
   见 `AERO_PLAN.md` §2.4（`aero.clip_lift_peak` 是部分修法，默认关）。
4. **过载"立刻生效"，没有建立时间（末段系统性乐观）**：原生机器码实测 0→20 g 阶跃的
   `t90,50` = **65~146 ms**（AIM-120C5 新参数 81.25 ms，一阶 τ ≈ 35 ms）。
   末速 700 m/s 时 81 ms ≈ **56 m**，而引信半径只有 12 m。修法见 `AERO_PLAN.md` §2.2/§2.3。
5. **制导增益表按统一口径硬编码**：一律用 `timeToHitToGain` + 固定 0.3 s 延迟；
   但 MICA **没有** `timeToHitToGain`、120C **没有** `timeToGain`，R-77/PL-12 的 `timeToGain` 是
   `(0.3,0)→(0.31,1)`、MICA 是 `(0.15,0)→(0.16,1)`。见 `AERO_PLAN.md` §4.2。
6. 目标不机动、等高平飞；未建模离轴角、导引头锁定距离、中制导/数据链、引信延时、杀伤概率。
7. 测试运行器自建（pytest 因网络受限装不上），语法兼容但功能子集（无 `-x/--lf`）。
8. `terminal_gamma_err_deg` 只在擦碰工况有意义（正命中时最近点距离为 0）。
9. WT.xlsx 表内 PL-12 / PL-12A 各有重复列（X/Y、Z/AA），当前取 Y/AA；改 `scripts/wt_missiles.py` 的 `PREFERRED`。
10. 未把 `自动化分析` 工作流整体接进来（只复用公式、tag 取数与 `charts.md` 的轴/网格规格）。

---

## 8. 踩过的坑（避免重复）

* 高抛退出判据若用"γ ≤ 视线角"：高抛段把 γ 顶在 +22°，判据永远不成立 → 120 s 能量耗尽
* 命中半径取 0：末段 10~16 m 擦碰被误判为脱靶（现用 blkx `proximityFuse.radius = 12 m`）
* 批量路径终止状态未冻结：命中后被 `miss_overshoot` 覆盖（曾 360 工况只命中 13 个）
* `prev_rng = rng` 未 copy、裁剪时循环变量 `m` 被 `keep` 覆盖、`np.float64` 是 `float` 子类导致误入标量分支
* 源码改动后行为不变时：先清 `__pycache__`（已踩两次）
* 参考图红点标签必须先核对（放大裁剪看标签锚线），否则会把 R-77 的坐标贴到别的名字上
* **AGENTS.md 是 CRLF 行尾**：多行字符串匹配容易失败，改它优先用 Python 脚本（指定 `newline=''`）
* **写文档时 Windows 路径里的反斜杠会被当转义**：`\figures`/`\results`/`` ```\text `` 曾把 `\f`、`\r`、`\t`
  真写进了 README.md（表现为行首字母丢失、代码块围栏被吃掉）。路径一律写成 `figures/...` 或用正斜杠/代码反引号包裹
* `fig.add_axes` 手排版式时脚注别贴太近：`bottom=0.135` 时 x 轴标题会压在脚注第一行上（现用 `bottom=0.175` + 脚注 y=0.088/0.040）
* 图例放在图内左下角会盖住从下边缘出去的等时线线名（72/73 s），现改为放在坐标区**上方**一行的无框图例
* `clabel(manual=[...])` 的落点必须**由该等级的折线几何反推**（现按"出口端沿折线回退 54 px"算），
  随手给点会被吸附到最近的另一条线，导致某条线永远没有线名
* **PowerShell 不支持 heredoc**：`git commit -F - <<'EOF'` 会直接 `ParserError`；提交信息先写文件再 `git commit -F <文件>`
* git 身份是仓库级的（本机没有全局 `user.name/user.email`）：换机器/换人提交前先 `git config user.email "…"`，
  否则提交会失败（提示 "Please tell me who you are"）
* **本仓库行尾是混的，而且"混"是正常状态**：`AGENTS.md`、`README.md`、`scripts/workflow.py` 是 CRLF；
  **全部 `results/*.json` / `*.csv` 也是 CRLF**，因为 Python 在 Windows 上 `Path.write_text()` 默认把 `\n`
  翻成 `\r\n`（脚本每次重跑都如此，是确定性的，所以 git 里不会抖）；`src/`、`tests/`、`configs/`、
  `NOTES.md` 是 LF。`.gitattributes` 用 `* -text` 原样存储，**别开 `core.autocrlf`、也别去"统一"行尾**
* 判断某文件到底是哪种行尾：`python -c "b=open('x','rb').read(); print(b.count(b'\r\n'), b.count(b'\n'))"`，
  或直接看 git 里的 blob：`git show HEAD:AGENTS.md | python -c "import sys;b=sys.stdin.buffer.read();print(b.count(b'\r\n'))"`
* **matplotlib 出图默认不是"可复现"的**（启用 git 后才暴露）：PDF/SVG 会写创建时间（`CreationDate`/`dc:date`），
  SVG 还用 `id(obj)`（内存地址）当元素 id（前缀 `m`/`p`/`image`…）——同一份数据每次出图整篇都不一样，
  git 里全是假 diff。`make_missile_bc_overlay.py` 已处理：`savefig(metadata=SAVE_META[ext])`
  （PDF `CreationDate/ModDate=None`、SVG `Date=None`、PNG `Software=None`）+ `normalize_svg_ids()` 顺序化 id。
  **验证**：连跑两次，PNG/PDF/SVG 三者 sha256 全一致；PNG 像素与改动前 **0 差异**（只少一个 Software 元数据）；
  SVG 仍是合法 XML、175 个内部引用 0 个解析不到。**注意**：id 正则要写成"字母 + ≥5 位十六进制"
  （`[A-Za-z]+[0-9a-f]{5,}`），只写 `m[0-9a-f]{6,}` 会漏掉 `p*` 裁剪路径和 `image*` 内嵌位图的 id

---

## 9. 会话记录（本阶段）

| 阶段 | 做了什么 | 结论/证据 |
| --- | --- | --- |
| 搭建 | 仿真器从零实现（标量+数组双路径、决策核心共用、测试与工作流） | 61 项自检全绿；默认工况 60.81 s |
| 参考图核对 | 从用户参考图像素解出 11 个弹点，与自算值比对 | 发现 9/11 对得上，MICA/R-77 系差得多 |
| 口径纠错 | 按用户指引从 `WT.xlsx` 表 `AAM (ARH)` 复核公式 | 表内公式复算与缓存值 32/34 一致；定位到 `massEnd1` 与 `caliber` 两个坑 |
| 找到源头 | 用户指出 `自动化分析` 文件夹里有生成参考图的原始工作流 | 权威公式 = `plot_version_compare.py::metrics()`；参考图 = **2.57 基线**值 |
| 版本确认 | 核对实机归档与 datamine | `warthunder.yup` 指向的 `aces.vromfs.bin` 与解包源同 length/mtime；实机 pkg = 2.58.0.36 |
| 统一口径 | 新增 `scripts/missile_metrics.py` + `build_missile_sources.py`，交叉图/工作流改为默认最新版 | 拟合 `BC=-3.942·ΔV+6752.4`（R²=0.391）；11 型全命中 |
| 清理 | 按用户要求移除参考图读点图层与 ΔΔV 列，文档同步 | 两张主图只剩最新版内容；61/61 仍通过 |
| **二阶段·改图** | 只保交叉图并美化：等时线 10 s→**1 s**；**删除线性拟合**（含 R²、`fit_main` 字段、`linear_fit()`）；轴范围/刻度改用 `自动化分析/references/charts.md` 规格 | 20 条等时线（54~73 s）全部自动标名；1824 工况全命中；61/61 仍通过 |
| **二阶段·版式迭代** | 三个渲染版本对比后才定稿：①色标+5 s 线名 → ②色标+贴边框 1 s 线名（x 轴标题压脚注、图例压 72/73 s 线名、70 s 线名丢失）→ ③图例移到坐标区上方、脚注下移、色标贴近、120C 加环 | 定稿图：`figures/fig_missile_bc_overlay_crossplot.png`（另存 pdf/svg） |
| **二阶段·启用 git** | `git init -b main` + 仓库级身份 `MK <MK@localhost>`；写 `.gitignore`（只忽略缓存/临时）与 `.gitattributes`（`* -text`，行尾原样存储）；初始提交 `11a5976` 收录启用前的全部状态（96 个文件） | `git status` 干净；`figures/`、`results/` 入库；`__pycache__`、`.tmp_test` 已忽略 |
| **二阶段·出图可复现** | matplotlib 默认把创建时间写进 PDF/SVG、SVG 还用内存地址当元素 id → 重跑必假 diff。改为 `savefig(metadata=…)` 关时间戳 + `normalize_svg_ids()` 顺序化 id | 连跑两次 PNG/PDF/SVG sha256 全一致；PNG 像素与改动前 0 差异 |
| **三阶段·升力可行性** | 只按 `E:/War Thunder/_recon/升力与诱导阻力_实现规格.md` 逐条对着实机数据验收（其余 `_recon` 文档不作为依据）；写探针 `scripts/probe_aero_upgrade.py` 量化三种阻力口径 | `f(M)`/`F(M)` 与文件 §7 自检表 10 点吻合到 4.8e-9；**发现最大偏差 = 缺 `f(M)`**；`CyMaxAoA=1.8` 与 `CxK=1.405` 均为旧版/串味，AIM-120 全系无该键（查 9 个 tag + 扫 676 个 blkx） |
| **三阶段·声速修正** | 从 `atmosphere.cpp/.h` 取到游戏精确模型 `T=T0·poly(TEMPERATURE_COEFFS)`、`a=20.1·√T`，替换原 ISA 实现；加对拍测试 | ISA 在 **15 km 差 −2.2%**（295.07 vs 288.69）；改后 `T(5 km)=255.58 K`、`a=321.34 m/s` 与规格文件 **完全一致**，参考实例 `D_base` 差 **0.00%**；自检 61 → **62/62** |
| **三阶段·第二信源** | 按用户给定的**证据规则**（信源交付的文件包为准、聊天转述冲突即转述错误）重读其 `FORMULAS-PLAIN.md`/`MISSILE-VARIABLES.md`/`response-time/README.md` | 阻力侧**逐条印证**（含结构体偏移、`sin²α`、`CxAoA=9`、`BC=betaEnergy` 与我们定义相同）；**推翻"由过载反解 α"**（α 是姿态状态量）；新增三项硬数据：**静态包线 `staticG=min(kappa·q,B)`**（我先前漏了 `B=51.3 g` 这道控制上限）、**过载建立时间 `t90,50`=65~146 ms（原生实测）**、以及我们**制导增益表用错型号**（MICA 无 `timeToHitToGain`、120C 无 `timeToGain`） |
| **三阶段·气动升级落地** | 新增 `src/missile_sim/aero.py`（f(M)/F(M) 双实现、升力配平、诱导阻力保能形式）；`AeroConfig` 三档；`_accel`/`_accel_arr` 两处接入 + 批量两条每工况数组随淘汰收缩；trace 加 `alpha_deg`；`--aero` 进 CLI/交叉图/工作流；`tests/test_aero.py` 28 项 | **92/92 通过**；`--aero legacy` 的 cases/isolines CSV 与 git 里旧产物**逐字节一致**；full 档基准 45.11 s / 672 m/s |
| **三阶段·原生对拍** | 装 `unicorn`+`pyelftools`，把信源文件包里的仿真器在本机跑起来（它执行游戏 2.59.0.28 原生代码），对同一场景逐距离对拍 | 15/30/50/70 km 原生 13.30/25.91/44.86/65.32 s；我们 full 档偏差 **+3.87/+0.63/+0.25/+0.72 s**（≥30 km ≤2.4%）；legacy 档偏差 +3.0/+6.9/+16.0/+27.3 s |
| **四阶段·标准弹落地** | 建 11 弹池 `results/missile_standards.json`（`build_standard_pool.py`）+ `standard.py` 解析层 + `StandardConfig`；默认 **PL-12**，`--standard` 可切；配置改名 `configs/baseline.json` | 池与权威 `missile_points.json` 的 ΔV/BC/干重/CxK/口径 **11/11 逐值一致**；`tests/test_standard.py` 26 项；**A1 逐字节回归**（`--standard 120C --burn instant --ve-equiv 2266.0` 复现升级前产物） |
| **四阶段·有限燃烧** | `burn.py`（质量/推力为 t 的纯函数，N 段）+ `_accel(h,v,gamma,t)` 与批量接入 + aero 质量比 μ + trace 加 `mass_kg/thrust_N` | 真空 ΔV 守恒 **+0.004~0.021%**；瞬时档**精确 0.0000**；`tests/test_burn.py` 25 项；自检 142/142 |
| **四阶段·Flash×Pro 复验** | 新增 `native_speed_check.py`、`native_compare.py --standard`；对同一场景并排速度/质量/推力历程 | **速度偏差从 +801 m/s 降到 ≤11.8 m/s、质量与推力时序逐点吻合**；A2 通过 |
| **四阶段·高抛判据** | `ballistics.loft_exit_game`：**退出 ⇔ \|λ̇\|≥loftTargetOmegaMax 或 λ≤loftTargetElevation**（逐弹从 blk 填）；`sim.loft_rule` game/heuristic；`loft_min_time` 2.0→0.5 s | <40 km 误差从 **−57% 收到 −1.7%**；全包线 **9/9 可对拍、中位 0.65%、最大 2.57%、绝对误差 ≤0.23 s** |
| **五阶段·Flash 后端落地** | `backend` 成一等字段（`--backend pro` 明确报错退出）；新增 `provenance.py`，**workflow/sweep/交叉图三处产物共用出处块**；工作流输入接 `standard/burn/loft_rule`、逐弹用各自标准弹、主图拟合面板换成**出处面板**、轴规格与出图元数据抽到 `plot.py` 与交叉图共用 | 工作流图**字节可复现**；`tests/test_workflow.py` 14 项；自检 **156/156** |
| **五阶段·标签与规格** | 逐项对照 `charts.md` 后确认交叉图本已合规；把标签偏移/样式抽成共用常量（`MISSILE_LBL_OFFSETS`/`LBL_COLOR`/`LBL_FONTSIZE`/`LBL_LEADER`），**工作流主图补上 11 型标签**、图例移出轴外、交叉图标签全部 bold | 两张图标签位置一致；产物全部重出 |
| **六阶段·信源第三份文档对表** | 收到 `D:\Download\CALCULATION-FORMULAS.md`（实为包内 `FORMULAS-PLAIN.md` 的改写版）；写三个原生探针把高抛项**实验定论**，并用已有 50 km 原生轨迹反解高抛激活态 | ✅ 阻力/大气/发动机/PID/限幅**逐条已一致**；❗**高抛项真值 = `k·(θ_loft−θ_body)`、无速度因子、目标角是弹体 θ** ⇒ 本项目 `k·(θ_loft−γ)·v` **两处都错**；❗`CyMaxAoA` 有 4 型覆盖（R-77 系 1.3、MICA 1.35）；包已迁至 `E:\WT\wt-missile-backend-runtime-1.0.1`；原生 CLI 50 km 基准实测 **62.9 s** |
| **七阶段·Pro 后端落地** | `pro.py`（运行时/ELF 校验/进程池/缓存/解析缩放/**blk 注入**）+ `flight.py`（后端无关入口）+ `sweep.run_sweep_pro`（装进现有 `BatchResult`）+ CLI/config 默认改 pro + workflow 7 处改 `TrajectoryRunner`；新增 `scripts/pro_missiles.py` | **11/11 命中、11 次原生运行 17.4 s**；Derby/R-Darter 靠注入跑通（`resource="INJECTED …"`）；一次性 15×24=360 工况 **490.9 s**、命中 360/360、等时线 15 层；踩坑：进度回调签名、缓存只在正常路径保存、逐弹没重解析标准弹 |
| **八阶段·三段式重构** | 拆 `model/` 三层（io/native/runner/record/cache/grid）+ `scanner.py` + `crossplot.py` + `scripts/pipeline.py` 四段 CLI；`pro.py` 变兼容 shim；`CALC_VERSION` 升到 4 | 新增 `test_model_io/record/cache`（65 项）+ `test_crossplot`（25 项）；既有 187 项无回归；修掉两个真 bug（`to_record` 丢轨迹、线名少一个）与三处版式问题；绘图三格式**字节可复现** |

---

## 10. 下一阶段（用户 2026-09-25 定调：**美化 / 新功能 / Pro**）

当前状态一句话：**Flash 后端已跑通并与 Pro 对齐到中位 0.65%，一切产物自描述、可复现、自检 156/156。**

### 10.1 美化（低风险，可随时做）

1. **点标签带 t_hit**（二阶段遗留）：现在标签只有型号名；可在型号后附本次弹道下的命中时间。
2. **等时线加白描边 + "命中时间递减方向"提示箭头**（二阶段遗留，`charts.md` 未规定，属自选）。
3. **`fig_sweep_isotime_baseline.png` 与交叉图统一视觉**：它现在是转置版（BC 横轴）、无弹标签、
   色标与网格风格也不同——要么并入交叉图规格，要么只保留为"扫描诊断图"并在 README 标注。
4. **工作流 detail 图**（t_hit–BC / 初距 / 弹道剖面）与主图统一字体、网格、脚注位置。

### 10.2 新功能与 Flash 修正（**注意：Flash 已于 §10.3 让位给 Pro**）

> ⚠ 本节 1~4 项是针对 **Flash 快模型**的修正；Pro 后端落地后，**Flash 只剩"无包/探索"用途**，
> 所以这些修正是**可选**的（要做就得先想清楚还要不要维护 Flash）。条目已按 `AERO_PLAN.md` §19 修正过口径：
> 原文的"隐式解"修法建立在错前提上，**不要按它实施**。

1. **高抛项改写**（`AERO_PLAN.md` §19.1，残差的**唯一**已知主因）：真值是
   `a_loft = k_loft·(θ_loft − θ_body)`，**没有速度因子**，目标角是**弹体俯仰 θ** 而不是航迹角 γ。
   实测证据：`req_y = mult×Δθ`（20×20=400），对速度 200~800 m/s 完全无关；弹体 20°/速度 0° 时
   高抛项 = 0，弹体 0°/速度 20° 时 = 400。
   ⇒ 需要给 Flash 引入**独立的姿态角 θ 状态**（现在是"指令→法向加速度"直接映射，没有 θ）。
   `decide.guidance_command_scalar/array` 现有的 `cmd = k_loft·(θ_loft − γ)·v` **两处都要改**。
   （原 §17.5 的 `a = k_loft·Δθ·v / (1 + k_loft·(k_alpha·μ/q)·v)` 作废；朴素改法的不稳定结论仍有效。）
2. **`CyMaxAoA` 逐弹入池**（§19.3）：R-77 / R-77-1 / RVV-AE = **1.3**、MICA EM = **1.35**，其余默认 1.0。
   我们现在全按 1.0 ⇒ 两处受影响（诱导阻力 `Da`、升力峰值限幅 `sin_alpha_peak`），
   R-77/MICA 的可用迎角被砍 ~25%/20%。
3. **过载建立时间（P3）**：原生实测 `t90,50`≈81 ms，一阶滞后 τ≈35 ms。与 1 同属"指令→实际"动力学，
   建议一起做（引入 θ 状态时天然可以带上）。
4. **动态过载上限**：结论修正为 **B 平台基本不生效**（PL-12 `q_break`=290.85 kPa，正常交战动压低于此），
   真正卡住指令的是 `reqAccelMax`（PL-12 = 38 g = 372.8 m/s²，原生已实测）。见 §19.4.1。
5. **目标机动**：给目标加平飞外机动（蛇形/俯冲/拉起），看等时线形状怎么变——这是唯一的"新维度"。
6. **其它工况的交叉图**：`--range 30000`、`--vt -450`、`--target-alt 8000` 各出一张（脚本已支持，只差产物与文档）。
7. **制导增益表**：现在按"有 `timeToHitToGain` 就用它，否则 `timeToGain`"，等价于游戏的 min 规则
   （断点不重叠，见 `tests/test_standard.py`）；若将来出现重叠型号需补 min。

### 10.3 Pro 后端（**已完成落地**，详见 `AERO_PLAN.md` §21）

**用户定案（2026-09-25）**：弃用 Flash、完全移植到 Pro；扫描 ΔV 与 BC 时默认基准弹 PL-12、
可外部在 11 弹池里选；仍改 CxK 与推力乘数（后者改比冲）。并明确 **ΔV 是真空增速**，
推力倍率用**纯理论解析式**、不考虑损失率。

已落地：

| 件 | 状态 |
| --- | --- |
| `pro.py`（运行时/ELF 校验/进程池/缓存/解析缩放/**blk 注入**） | ✅ |
| `flight.py`（后端无关的"跑一条弹道"统一入口） | ✅ |
| `sweep.py::run_sweep_pro`（原生结果装进现有 `BatchResult`，等时线/CSV/出图原样复用） | ✅ |
| `backend` 默认改 **`pro`**；CLI `--jobs/--pro-dt/--pro-duration/--pro-observation/--no-pro-cache` | ✅ |
| `workflow.py` 去掉 Pro 拦截，7 处 `simulate_one` 换成 `TrajectoryRunner` | ✅ |
| `scripts/pro_missiles.py` → `results/pro_missiles_50km.json` | ✅ **11/11 命中，17.4 s** |
| 一次性等时线场 15×24=360 工况 | ✅ **490.9 s，360/360 命中，已落 `results/pro_cache.json`** |
| `tests/test_pro.py` | ✅ 30 项（含注入、回调签名、缓存异常路径） |

关键数字（50 km 迎头 / 10 km / 300 对 −300）：MICA **41.163 s** 最快、AAM-4 **46.772 s** 最慢；
末速 557（R-77）~786（120C）m/s；Derby/R-Darter 走注入（`resource="INJECTED …"`）。

**成本实测**：单工况 ≈ 1.4 s/工况（8 并发、dt=0.01）⇒ 360 工况 8.2 min；缓存命中后秒级。

**注意 Flash 的定位变了**：`--backend flash` 仍可用（无包环境/快速探索），但**不再是正式口径**。
§10.2 那几条 Flash 修正现在是可选工作。

**剩余（还没做）**：

1. **对称性检查**：在 52 km 处用 `vm0=-300` 起算，应等价于 50 km 基准（误差应 ~1e-3 s 量级）。
2. **多工况 sweep**：`--range` / `--vt` / `--target-alt` 各出一张 Pro 版交叉图。
3. `--observation locked` 对照（现在默认 ideal，locked 会引入原生滤波/多径）。
4. 11 弹的 `observation.locked` 与 `ideal` 差异量化。

---

## 10.4 三段式架构（**已完成**，详见 `AERO_PLAN.md` §22）

**用户定案（2026-09-25）**：把工作流分成三部分——① 模型（三层：输入/计算/输出）
② ΔV/BC 扫描器 ③ 绘图（`aam_fit` 版式 + 等时线）。落地后 **Pro 是正式口径**，Flash 只作近似档。

| 段 | 模块 | 已落地 |
| --- | --- | --- |
| ① 第一层 输入层 | `model/io.py` | blk 统计（复用权威 `metrics()`）、**两个参考面积分离**、逐级齐奥尔科夫斯基、解析乘数、`build_case` |
| ① 第二层 计算层 | `model/native.py` + `model/runner.py` | `NativeCase → NativeResult`；进程池 + 缓存 + **blk 注入** |
| ① 第三层 输出层 | `model/record.py` + `model/cache.py` | `CaseRecord` 稳定契约、表读写、`manifest`/`check_staleness`、`ProCache` |
| ② 扫描器 | `scanner.py` | `ScanSpec`/`Grid`/`Scanner`；run 级指纹 + 时效；**周期性落盘** |
| ③ 绘图 | `crossplot.py` | `make_figure`/`plot_points`/`plot_isotime`/`plot_crossplot`；三格式字节可复现 |
| CLI | `scripts/pipeline.py` | `stat` / `model` / `scan` / `plot` 四段可分别单跑 |

**关键数字**

* `CALC_VERSION = 5`（唯一失效开关）。4→5：轨迹默认不入缓存（见下产物体积一条）。
* 正式全网格（32×57 = **1824 工况**，8 并发）：**2620.8 s（≈44 min）**、**命中 1824/1824**、
  `t_hit` **38.56~52.63 s**；产物 `results/runs/full_pro/{manifest,cases.json,cases.csv}`。
* 缓存 1824 条 ≈ **1.06 MB**（cases.json 2.5 MB）→ 之后任何重跑/调图都是**秒级**。
* 主图：`figures/fig_missile_bc_overlay_crossplot.{png,pdf,svg}`（等时线 1 s，39~53 s 共 15 层）。

**本轮修掉的真 bug**（都补了回归测试）

1. `to_record(..., samples=None)` 写成 `downsample(samples or [])` ⇒ `None or []` 把 187 点原生轨迹**静默丢光**。
2. 等时线**线名少一个**：只擦到网格角点、形不成线段的层被 `zip` 静默截断。
3. **缓存只在 `close()` 落盘** ⇒ 小时级扫描中途中断就全丢；改为每 `flush_every`（默认 200）条落一次。
4. 题头三件套（标题/副标题/图例）抢同一块区域 ⇒ 改 figure 坐标手工排布。
5. 脚注压 x 轴标题 ⇒ 起点改由**实测的标题包围盒**反推（不再猜坐标）。

**下一步（未做）**

1. `pipeline.py plot --with-fit` 出"aam_fit 原版 + 等时线"双风格对照（可选）。
2. 多工况：`scan --range/--vt/--target-alt` 各出一张（每条只需再跑一次网格，缓存分层存放）。
3. HTTP 服务（P5，可选）：本机无 fastapi/uvicorn，需用标准库实现；包内 REST 依赖 `fcntl`，Windows 不可用。
4. 高抛项按 §19.1 改写（**仅 Flash 档**；Pro 已是游戏原生，无需修）。
---

## 10.6 模型接入 API 化（**已完成**，分支 `pro-api`）

> 用户 2026-09-25 定案：**取消"按 `CALCULATION-FORMULAS.md` 重建 Flash"这一路**，
> 先只做**模型接入的结构化 API 化**——让 Pro、Flash、以及将来从开源拿到的第三方模型
> 都能像换零件一样接进来，并保持版本管理闭环。**做完即收尾。**

### 为什么先做 API 化

原来的"引擎"是隐式的，三处耦合已经会咬人：

| # | 缺口 | 证据 | 后果 |
| --- | --- | --- | --- |
| 1 | **输入映射重复** | `native.py::simulate_native._apply` 与 `flash.py::flash_case_from` 各算一遍 `dv_blk`/`bc_blk`/乘数 | 两处口径一分叉就是静默数值错误（踩过 `dv_blk=536.9`） |
| 2 | **引擎协议隐式** | 无 Protocol，靠 `ProRunner`/`FlashRunner` 同名方法鸭子类型 | 新模型要么猜方法名，要么改上层 |
| 3 | **版本戳散落** | 两个整数 + `NATIVE_PROFILES` + 模块级全局 `chdir` | 新模型的身份没有落点 |
| 4 | **无自检入口** | 没有"接入即验" | 坏模型要等 44 min 扫完才暴露 |

### 落地内容

| 件 | 落点 | 说明 |
| --- | --- | --- |
| 契约 | `model/spec.py` | `ModelSpec`/`Capability`/`Engine`(Protocol)/`EngineEnv`/`EngineInputs`/`EngineResult`(=带 `EngineStamp` 的 `NativeResult`)/`SelfTestReport` |
| 输入映射唯一落点 | `model/io.py::build_inputs` / `inputs_from_case` | 乘数只在这里算；引擎**不得**重算（`EngineInputs.check()` 会查自洽） |
| 字段翻译唯一落点 | `model/io.py::normalize_blk_profile` | 完整 blkx `rocket` 块 → 结构化参数块（含 PID 两种形态、力臂、惯量缩放、增益表、高抛表） |
| 注册表 | `model/registry.py` | 内置 `pro`/`flash` + `$WT_MODELS_PATH` 第三方发现/加载；`models_table()` → `results/models.json` |
| 显式运行环境 | `model/env.py::build_env` | 替掉隐式 `pkg`/`chdir`/步长：按 `requirements` 只填该模型真要的东西 |
| 引擎实现 | `native.ProEngine`、`flash.FlashEngine` | 同一协议；`ProEngine.selftest` 查包/ELF/unicorn/映射自洽/能力声明 |
| 通用执行器 | `model/runner.py::EngineRunner` | **任意模型**都能跑：进程池 + 缓存 + 进度；`ProRunner` 保留（`bare=True` = 不要引擎，走模块级 `simulate_native`，是单测打桩点） |
| 按模型分派 | `scanner.py` | `ScanSpec.model`（`backend` 为别名）；`_get_runner` 由注册表驱动，删掉 `make_runner(**kw)` 猜测 |
| 版本分区 | `model/cache.py` | `schema` 取 `ModelSpec.calc_version`，路径按模型分（`pro`/`flash` 路径不变，第三方落 `results/cache/<名>.json`） |
| CLI | `scripts/pipeline.py` | 新增 `models [--check] [--write]`；`model`/`scan` 支持 `--model`（`--backend` 仍可用） |
| 接入规范 | **`docs/MODEL-API.md`**（新） | 第三方模型怎么写、注册、启用、版本管理、边界 |

### 可替换性的可执行证明

`tests/test_model_api.py`（33 项）里放了一个**最小第三方模型**（20 行、恒返回固定结果）：
写进临时目录 → 挂 `WT_MODELS_PATH` → `pipeline`/`Scanner` 全链路跑通，
产出与 Pro/Flash **同形**的 `CaseRecord`，`schema` 用该模型自己的 `calc_version`，
manifest 的 `calculator` 记它的注册名。这条用例就是"开源拿到新模型能统一接入"的证明。

### 硬验收（全部实测通过）

| 验收项 | 结果 |
| --- | --- |
| `results/pro_cache.json` 逐字节不变 | ✅ SHA-256 `7D6ED046…2741E` 前后一致 |
| 1824 条缓存键逐个相等 | ✅ 用 `full_pro/cases.json` 的 `case_id` 逐条重算，**0 不一致** |
| 键公式等价 | ✅ 1728 组参数化对比（弹型×ΔV×BC×距离×高度×步长×观测×引信×近炸）全等 |
| 全网格 Pro 扫描 | ✅ **1824/1824 命中，0.3 s，0 次原生运行** |
| `calculator_digest` | ✅ 仍为 `8779f3bc55d3d75c`（键集合冻结） |
| `inputs_digest` | ✅ 仍为 `05dba6a95908a88f` |
| `pipeline.py models --check` | ✅ pro/flash 双双通过（含 ELF SHA-256 校验、输入映射自洽、能力声明一致） |
| 单工况端到端 | ✅ PL-12 50 km：`t_hit=45.0985`、`max_alt=12723.2`、`v_impact=617.2`、903 采样点（与 `AERO_PLAN §21.4` 一致） |
| 全量自检 | ✅ 325 项（291 + 新增 33 + 1） |

### 分支现状（`main` 全程未动）

| 分支 | HEAD | 内容 |
| --- | --- | --- |
| `main` | `cf25120` | 基准（Pro 版三段式） |
| **`pro-api`** | 本阶段提交 | **本次交付**：模型接入 API 化 |
| `flash-backend` | `46aa393` | Flash 双后端闭环的进度锚点（**文档**），未含本次 API 化 |
| `flash-next` | `46aa393` | 与 `flash-backend` 同点（曾计划用作重建分支，已废弃） |
| `tmp-verify-0` | `608a635` | 临时快照（当时工作树，内容已并入 `pro-api`），**可删** |

### 后续（可选，不阻塞）

1. **Flash 内核重建**：按 `D:\Download\CALCULATION-FORMULAS.md`（唯一权威依据）替换
   `FlashEngine` 的内核为纵向平面 θ+α+PID 闭环——**对外形状不用改**（这正是 API 化的意义）。
   已知四处结构性错误（`a_loft = k·(θ_loft−γ)·v`、无姿态状态、无建立时间、`G` 用 min 而非乘积）
   见 `AERO_PLAN.md §19.1` 与 §17.5。
2. 第三方模型接进来后，用 `flash_vs_pro_report` 式的误差报告判定它值不值得当默认模型。
3. `lib` 侧的 `EngineRunner` 已支持任意模型多进程；给 Pro 的 `ProEngine` 也补上
   `simulate_many`（若将来原生包支持批处理）。
## 10.11 求解器整体替换为 wt-missile 两档（分支 `new`，2026-09-26）

用户定案：**用入库的第三方求解器整体替换两档**，档位更名为 `standard`（纯 Python 逐物理步，
正式口径）与 `fast`（同一物理的 C 编译内核；缺编译器时求自身回退 `python-legacy`）。

* 求解器：`vendor/wt-missile/`（2.59.0.28 原生 6DOF 的纯 Python 复刻，`MODEL = python-game-6dof-v1`；
  源码 SHA-256 `1BFA0FA2...`；**不执行 ELF**）。现有信源包的 `.28` 资源只有 11 份与本包 manifest
  对得上，所以必须整包入库。
* 新引擎：`src/missile_sim/model/wtgame.py`。两档只在算术路径不同；ΔV/BC 乘数仍然**只由
  `io.build_inputs` 算**，引擎 monkeypatch `wt_missile.load_profile` 只负责施加。
* 旧 `pro` / `flash` 保留为 **legacy 入口**（引擎、版本号、缓存一律不动），但不再注册为档位：
  `--backend`、`results/models.json`、`list_models()` 都只看 `standard` / `fast`。
* 已实测：金标（120D / 60 km / 双方 6000 m / 300 对 250，ideal 观测）`max_alt = 10629.9961 m`，
  与原生金标 10630.40 差 **-0.40 m（0.0038%）**；两档差 0.000000 m；PL-12 基准 50 km 的
  `t_hit` 差 0.029%（旧 Flash 对 Pro 是 0.65%，好 20 倍）。本机无 C 编译器，fast 档实测走回退。
* 顺带修掉一个既有 bug：`runner._worker_run_engine` 还原跨进程输入时没把嵌套参数块转回 dataclass，
  `EngineRunner` 一旦走多进程就抛 `'dict' object has no attribute 'dry'`（替换前从未跑到）。

⚠ **完整交接（卡点、剩余待办、行尾纪律、不可动摇的前提）见 `docs/NEW-SOLVER-HANDOFF.md`**；
本节只作索引，细节不在处重复。

## 10.12 两档求解器接线收尾（分支 `new`，2026-09-27）

§10.11 之后的提交把"替换"从"能跑"推到"**所有入口都走新档位**"，全量自检 332 → 346 全绿。

* 卡点收尾：`record.py` 的内置模型白名单曾硬编码 `("pro","flash")`（改名当天把 18 条记录判成
  "未知模型"），改为惰性查注册表；`make_manifest` / `check_staleness` 的 `backend` 默认值也是
  漏改的 `"pro"` —— 那才是 3 条 staleness 假阳性的真正根因。
* `cli` 单工况原先写死旧 Flash 引擎（`--backend` 对它**完全无效**，选 pro 也照样出 Flash 的数），
  改走 `TrajectoryRunner`；新档位没有 `sim.Trace`，新增 `flight.SampleTrace` +
  `trace_from_samples` 把两条路统一成弹道图认的形状；没产出的诊断量（`n_eff` / 终端航向误差 /
  高抛退出时刻）如实报"该档位不提供"，**不打 nan**（nan 会被读成"算出来是 nan"）。
* `--mass` **停用**：干重覆盖只在旧 Flash 里成立，而新两档的干重取自权威 blkx、同时是
  `ΔV_blk`/`BC_blk` 的锚。改造前 `--backend pro --mass …` 是**悄悄吃掉它还照常出数**。
* 修掉三个改造前就有的潜伏 bug：
  1. **缓存读写不对称** —— `save_trajectory` 不进 `cache_key()`，写侧只在无轨迹时落盘、读侧却照查
     ⇒ "先扫描（已缓存、无轨迹）→ 再要轨迹"拿到 `samples == []` 的旧记录，**弹道图静默消失且
     不报错**。11 处读写统一改走 `cache.cacheable()`。
  2. `scripts/pipeline.py model` 一进来就 `AttributeError`（读 `args.backend`，而 argparse 里是
     `dest="model"`），并且 `--model standard` 会**静默跑成旧 Flash 引擎**、产物却写着 standard。
  3. `cli.py` 的 `except ConfigError` 用了**没导入**的名字。
* `crossplot.provenance_lines` 两处修正：档位名取 `calculator.model`（不再按 `elf_sha256` 有无
  反推成 pro/flash）；**步长按档位选** —— 新两档报的是引擎外层步长 `pro.dt`，而 `prov["dt"]`
  是旧 Flash 的 `sim.dt`，两档根本不用它，以前在图上报的是**假步长**。
* 新增 `tests/test_wtgame.py`（14 条）：vendor 哈希/清单/预设计数、输入映射对上仓库权威值、
  **乘数确实施加到 `load_profile` 且不污染后续加载**、金标对拍、两档一致性、能力对声明、
  12 个型号被明确拒绝（不做近似替代）、失败路径。
* 文档订正三处与实测不符的记录：`results/pro_cache.json` 实为 **1844** 条（1824 是 32×57 的网格
  点数，两个数一直被混用）；`cache_key` 冻结测试在 `tests/test_model_api.py:72`（不在
  `test_model_io.py`）；`results/flash_cache.json` **既不存在也没入库**，"flash 缓存不能动"是空约束。
* `tests/run_tests.py` 的 fixture 现在**兑现 `scope`** —— 此前 `scope="module"` 被忽略，workflow 的
  `run_small`（一次完整工作流）被每个用到它的用例各跑一遍。

⚠ 与 §10.11 一样，**完整交接见 `docs/NEW-SOLVER-HANDOFF.md`**：§3.5/§3.6 是本轮技术细节，
§7 是不可动摇的前提（含行尾清单与 1844 条的订正），§9 指向下一步的岔路口。
另见 **`docs/SHELL-REBUILD-FEASIBILITY.md`**：独立评估"以 wt-missile 为核心、抛开现有外壳重建"
的可行性（结论：可行，属中等规模重写 + 大扫除；`src/missile_sim` 9506 行里 ≈30% 是两代旧引擎
留下的死代码；判据是"旧 Pro/Flash 口径还要不要"）。

## 10.13 修好 `fast` 档：17.5~23× 加速（2026-09-27）

`fast` 档此前一直报 `python-legacy`，原因不是求解器有问题，而是**编译器不在 PATH 上**。
本机其实装了 Visual Studio 2022 Community（MSVC 19.44），只是 MSVC 需要开发者环境来设
`INCLUDE`/`LIB`，普通终端里 `shutil.which("cl")` 找不到。

求解器的编译是**一次性**的：内核缓存在 `%LOCALAPPDATA%\wt-missile\compiled-fast\<hash>.dll`
（带 `.sha256` 校验），命中缓存时**根本不再找编译器**。所以在 VS 开发者环境里成功编译一次之后，
任何普通终端都走 `compiled-c`：

```bat
call "C:\Program Files\Microsoft Visual Studio\2022\Community\Common7\Tools\VsDevCmd.bat" -arch=amd64 -no_logo
set PYTHONUTF8=1 & set PYTHONPATH=src
python scripts\pipeline.py models --check      :: fast 档那行应从 python-legacy 变 compiled-c
```

实测（`cache=None` 的执行器，预热后取最快一次）：

| 工况 | standard | fast | 加速比 |
| --- | ---: | ---: | ---: |
| 金标 120D / 60 km / ideal | 1765 ms | **77 ms** | **23.0×** |
| PL-12 / 50 km / 300 对 −300 | 1243 ms | **71 ms** | **17.5×** |
| 1824 格点网格外推（jobs=8） | ≈4.7 min | **≈0.27 min** | 17× |

两档结果**逐位一致**：`Δmax_alt = 0.000e+00 m`、`Δt_hit = 0`、`Δv_impact = 1.03e-05 m/s`（末位）。
金标 `max_alt = 10629.99609375 m` 两档相同，对原生 10630.40 仍是 **−0.4039 m（0.0038%）**。

顺带修的两处：

* `wtgame.stamp()` 在没给 `summary` 时曾对**所有**档位报 `unreported`（上一轮的"不许猜"修过头了）。
  `standard` 档的 `fastmode` 恒为 `False`，后端是 `python-standard` —— 这是**构造事实**不是猜测，
  所以标准档不跑也能如实报；只有 `fast` 档在没跑过时才是 `unreported`。
* ⚠ **`.bat` 必须是纯 ASCII**：`cmd.exe` 按 OEM 代码页（本机 GBK）读批处理，中文注释会当场
  把解析搞坏（这次踩过，报了一串 `'xxx' is not recognized`）。

⚠ 完整交接与"怎么重编内核/什么时候会失效"见 `docs/NEW-SOLVER-HANDOFF.md` §4.1。

## 10.14 restart 分支：以 wt-missile 为核心重建外壳（2026-09-27）

用户定案：旧外壳不再修补，**从零重建**（"原本的外壳被改乱了"）。`restart` 从 `new` 的
`76c4671` 出，工作树里那批未提交改动**全部丢弃**。挑 `new` 而不是 `main` 出，是因为
`new` 上有三件不可重建的资产：`vendor/wt-missile/` 整包、权威公式 `scripts/missile_metrics.py`、
以及 `docs/SHELL-REBUILD-FEASIBILITY.md` 评估。

**规划与拍板全文见 `docs/RESTART-PLAN.md`**；**内核输入/输出契约见 `docs/SOLVER-API.md`**。

### 删了什么（提交 `abe3e5d`）

* `src/missile_sim/` **31 个旧模块全删**（两代旧引擎 `sim`/`aero`/`ballistics`/`burn`/`decide`/
  `atmosphere`/`pro`/`flash`/`native` 约 2800 行，加上外壳 10 个）；
* `scripts/` **22 个**：16 个标定/对拍脚本 + `pipeline`/`workflow`/`workflow_web`/
  `make_missile_bc_overlay` + `build_standard_pool`/`missile_sources`；
* `tests/` **16 个**用例文件（合计 8844 行 + src 侧）。
* 保留：13 个 `E:\WT` 数据出处链脚本（`missile_metrics.py` 是保留脚本的依赖）、
  tests 三件套、`vendor/`（只读）、旧 `figures/`/`results/` 产物（旧 Pro/Flash 口径，作历史）。

### 建了什么

10 个新模块：`spec`（契约）/ `solver`（**唯一** vendor 接触面）/ `mapping`（ΔV·BC ↔ 乘数）/
`pool`（11 弹池）/ `engine`（进程池 + 缓存）/ `grid`（网格 + 等时线）/ `figures`（**唯一**出图）/
`record`（产物）/ `workflow`（端到端）/ `cli`。清单与写 scope 见 `docs/RESTART-PLAN.md` §3。

**关键简化**：ΔV/BC **不再读 `results/missile_standards.json` 之类的 JSON 池**，改为
`mapping.blk_metrics()` **从 vendor 的 blk 现算**。实测 11 型与既有权威表**逐值一致**
（820.47/3609.0 … 1099.53/2705.6）—— 散点与求解器物理**同源**，不可能口径分叉。

**惰性旋钮不再存在**：旧外壳的 `--aero`/`--burn`/`--loft`/`--loft-rule` 对内核是惰性的却照常
打印；新外壳**不提供**它们 —— 少一个参数，少一次"以为自己改了物理"的误读。

### 已实测（可作验收基线）

* 默认工况（PL-12 / 50 km 水平 / 10 km 同高 / 载机 300 m/s 航向 0° / 敌机 300 m/s 航向 180°）
  `t_hit = 45.1861 s`、`max_alt = 12725.10 m` —— 与 `docs/NEW-SOLVER-HANDOFF.md` §4 记录一致。
* 两档（`standard` / `fast`）同工况**结果相同**，`backend` 分别 `python-standard` / `compiled-c`。
* 全网格 32×51 = **1632 工况 / 23.5 s**（fast，jobs=8），命中 1632/1632，等时线 13 层（39~51 s）。
* PNG/PDF/SVG **三格式连跑两次 sha256 全一致**（`SAVE_META` 关时间戳 + `normalize_svg_ids`）。

### 3D 扩位（用户定案：载机与敌机都给航向 + 俯仰）

`Scene.range_m` 语义改为**水平距离**（同高时与斜距相等，所以默认同高工况不受影响；斜距由
`range_slant_m` 现算）。新增 `target_bearing_deg` / `launch_heading_deg` / `launch_pitch_deg` /
`target_speed_ms` / `target_heading_deg` / `target_pitch_deg`，去掉带符号的 `vt`。
`CACHE_SCHEMA` 升到 **3**（语义变了就整库作废，不混口径）。

实测 3D 工况全部跑通：目标侧方 45° → 68.31 s；目标爬升 20° → 45.29 s；载机爬升 15° + 敌机
俯冲 10° → 45.89 s；高度差 3 km + 方位 30° → 50.96 s；水平 40 km（斜距 41.23 km）→ 42.62 s。

### 内核能力边界（实测，不是转述）

* **完整 3D ✅**：位置与速度都是 3 分量，输出 65 列含 `target_x/y/z_m`、`target_vx/vy/vz_m_s`、
  `target_accel_x/y/z_m_s2`。
* **实时敌机状态（闭环）❌ 没有入口**：只吃**预先给定**的完整目标时域。UI 上的"实时" =
  改一下就重算。
* `turn_rate_rad_s` / `maneuvers` / `samples` **三选一且互斥**，混用直接报错；
  `samples` 必须**从 t=0 起覆盖到 `duration_s` 末尾**（`no extrapolation`）。
* **本轮据此跳过自定义敌机轨迹**，只做带航向的直飞。

### ⚠ 并发写警告（真实踩过）

开工期间**有另一个会话在同一工作树**推进（路线是"渐进重构 + 不变量安全网"，与本分支的
"从零重建"互斥）。它的两份产物已备份为 `docs/_wip_PIPELINE-MAP.old.md` /
`scripts/_wip_e2e_check.old.py`，待处置。**同一工作树同一时刻只能有一个写入者** ——
派子代理时必须按 `docs/RESTART-PLAN.md` §5 的写 scope 严格隔离。
## 10.15 三块并行交付 + 文档换代 + 旧产物清理（2026-09-27）

§10.14 的收尾阶段。三块并行（A1 输入契约 / A2 WebUI / B 输出侧），Lead 独占其余模块、文档与提交。

### 已交付

| 块 | 文件 | 状态 |
| --- | --- | --- |
| A1 | `targets.py`（504 行）+ `tests/test_targets.py`（52 用例） | complete |
| A2 | `webui.py`（约 63 KB）+ `configs/web_default.json` + `tests/test_webui.py` | complete |
| B | `report.py`（277 行）+ `tests/test_report.py`（12 用例）+ `figures.py` 文案改造 | complete |
| Lead | 4 个用例文件（59 用例）、`AGENTS.md` 15 处修订、`README.md` 全文重写 | — |

**全量 `python tests\run_tests.py` → 129/129 PASS、exit 0、15.3 s。**

### 已验证（可复现的硬证据）

* 金标工况（`Scene()` + `cn_pl12`）：`t_hit = 45.1861 s`、`max_alt = 12725.1 m`、
  `event = proximity_fuse`、`backend = compiled-c`；`standard` 档同值（两档一致）。
* 11 型 ΔV/BC 与权威表**逐值一致**（相对差 < 1e-4）；`test_pool_mapping` 把这张表钉成黄金值。
* 6 个预置想定真跑全命中：45.1861 / 29.0827 / 50.4061 / 42.6405 / 35.7659 / 41.7199 s。
* 出图**字节可复现**：三格式连跑两次 sha256 一致（`test_figures_repro` 自动化守着）。
* 未命中渲染为空串 / `—`，绝不写 0 —— 否则会被读成"0 秒命中"。

### 踩到的坑（都值得记）

1. **测试运行器 collect 期崩溃**（最隐蔽的一个）：`tests/run_tests.py::_load_module` 用
   `spec_from_file_location` 加载模块却**不注册进 `sys.modules`**，而 Python 3.14 的 `dataclasses`
   解析 `@dataclass` 时会 `sys.modules.get(cls.__module__).__dict__` 回查 —— 于是任何在**模块级**
   定义 dataclass 的测试文件都会炸掉**整个**测试跑，报错还指向一个语法完全正常的 `@dataclass` 行。
   已修（先注册再 `exec_module`，失败时摘掉半成品）。连带结论：`-k` 是 collect **之后**才过滤的，
   所以别人的 import 错误会伪装成"你的测试坏了"。
2. **`solver.supported()` 返回的是拒绝原因**（可算时是 `None`），不是布尔值 ——
   写成 `if not supported(x)` 会得出完全相反的结论。`pool.py` 的 11 型全部返回 `None`。
3. **测试运行器的 `approx()` 不支持列表**：`pytest.approx([1,2,3])` 在 shim 里退化成精确比较，
   浮点向量必须逐元素断言。
4. **`arange_inclusive` 会补一个贴边界的端点**：网格最后一个 ΔV 是轴的 hi（如 1116.277）
   而不是步长格点（1110）。`test_grid_axis` 已把这个行为钉死，免得以后被当成 bug"修掉"。
5. **`adaptive_axis` 把轴范围归整到 2 位小数**，所以 `MIN_PAD=12` 实测是 11.99975 ——
   断言要留 0.01 容差。
6. **`PlaneRequest` 的字段漏了类型注解**会让 `dataclasses.fields()` 直接忽略它，`replace()`
   静默丢弃 CLI 值（早前 `--missiles` 就是这么失效的）。已在 `workflow.py` 写入警告注解。
7. **写补丁脚本时中文里的引号要用全角**：ASCII `"` 夹在中文中间会提前闭合 Python 字符串，
   而且报错行号指向**下一行**，很难一眼看出。
8. **默认档位刻意分层**：命令行 / WebUI / `workflow` / `report` 默认 `fast`，
   而 `solver.run()` / `engine.Engine` 默认 `standard`（底层 API 不该默认依赖 C 编译器）。
   两处不一致不是笔误，已写进 `README.md` §4。

### 清理（本阶段删除）

`docs/PIPELINE-MAP.md`、`docs/_wip_PIPELINE-MAP.old.md`、`scripts/e2e_check.py`、
`scripts/_wip_e2e_check.old.py`（四者都画/查已删的 `src/missile_sim/config.py` 那条流水线）、
`docs/MODEL-API.md`（描述已删的 `model/` 包）、`AERO_PLAN.md`（已删的 flash 气动方案）、
`configs/{baseline,standard_120c5,workflow_example}.json`（新外壳零引用）。
⚠ §10.14 里记为"待处置"的两个 `_wip_*` 备份随之删除，**该项已闭环**。

### 文档换代

* `AGENTS.md` 15 处修订：模块清单、命令块、行尾清单、两个 ⚠ 段（`flash` 引擎 / `atmosphere.py`
  已删）、交接说明、Agent 指引全部换掉。其中一处是**事实纠错** —— 旧文说"`cache_key()` 刻意不含
  tier，靠分文件隔离"，新架构恰好相反（`cache_key()` 显式含 tier），并把 `CACHE_SCHEMA` 必须随
  `Scene` 语义变化递增写成了硬规则。
* `README.md` 全文重写（576 → 204 行，保持 CRLF）：旧文描述的引擎、入口、输入文件全都不存在了。
* `docs/RESTART-PLAN.md` 增 §8 收尾记录。

### 遗留

* 高亮环图例文案仍是「基准弹 PL-12」（参考图只说"高亮环标弹名"）；若要纯弹名，改 `workflow.py` 一处。
* `Scene` 上仍缺 `samples` / `turn_rate` 字段（`targets.check_compatible` 用 `getattr` 探测，
  补上就自动生效）。
* 第二张图、等时线步长的用户自定义、出图美化：按用户指示"之后再告诉"。


## 10.16 免安装分发包（`make_dist.py`）

**目标**：发给没装 Python 的人，双击即用。根目录**只有一个 `启动.bat`**，其余全在二级目录 `app/`。

**产物**（实测 2026-09-27，Python 3.14.7 / numpy 2.5.3 / matplotlib 3.11.2）：
解压 **132.7 MB** / zip **53.8 MB**，2725 个文件。构成：`app/python/` 124.1（内嵌解释器 + 依赖，
已裁 tests）、`app/vendor/` 3.2、`app/fonts/` 3.6（思源黑体子集 7036 字）、产物 1.3。

### 三个关键设计

1. **目录形状不能改。** `spec.ROOT = Path(__file__).resolve().parents[2]` —— 只要 `app/` 下保住
   `src/ vendor/ figures/ results/` 的相对结构，所有路径自动正确，**业务代码零改动**。
2. **内核缓存靠 `LOCALAPPDATA` 重定向。** `wt_missile` 在 `%LOCALAPPDATA%\wt-missile\compiled-fast\`
   找编译产物，而且**只认这一个环境变量**（源码写死）。`run_ui.py` 在 `import missile_sim` **之前**
   把它指到包内 ⇒ 预编译内核随包走。ABI 对得上：本机 MSVC 19.44，内嵌 Python 也是 `MSC v.1944`
   且自带 `vcruntime140.dll`。**已在分发包里实测 `backend = compiled-c`** —— 对方没装 MSVC 也吃得到。
   ⚠ 一旦 `wt_missile` 被导入，它已经按默认路径找过一遍并缓存了失败结果，所以顺序不能反。
3. **中文字体必须随包。** 对方若是英文 Windows，`Microsoft YaHei` / `SimHei` / `SimSun` 一个都没有，
   图上全是豆腐块。带思源黑体 `NotoSansSC-VF.ttf`（**SIL OFL 1.1，可再分发**）的子集：
   GB2312 一二级汉字 + 希腊字母 + 常用符号共 7036 字，**17 MB → 3.6 MB**。

### 踩过的坑

* ⚠ **`PIL` 和 `fontTools` 是 matplotlib 的硬依赖**，看着像可选其实**删不得**：
  `matplotlib/colors.py:53 from PIL import Image`、`matplotlib/dviread.py:32 import fontTools.agl`。
  合计 32 MB。实测删掉立刻 `ModuleNotFoundError`，而且**只在第一次出图时**才报，极易漏掉。
  其余大头也都有硬依赖：`numpy.libs/`（20 MB OpenBLAS）是 numpy C 扩展链接的，
  `matplotlib/mpl-data/fonts/`（7 MB）含 mathtext 要用的 DejaVu 系列。
  真正能安全删的只有 numpy / matplotlib 自带的 `tests/` 目录和 pip 留下的 `bin/`，合计约 20 MB。
* `results/reference_fig.png` 从 `E:\WT` 那边拷来带**只读**属性，裸 `shutil.rmtree()` 在 Windows 上
  直接 `WinError 5` 把组装打断在半路 ⇒ `rmtree_force()` 用 `onexc` 回调先 `chmod S_IWRITE` 再删。
* `启动.bat` 的 `%*` 第一版被 `run_ui.py` 里写死的 argv 吞掉（传 `--port` 无效）⇒ 现在转发
  `sys.argv[1:]`，只在没显式给 `--no-browser` 时补 `--browser`。
* **内嵌 Python 存在 `._pth` 时进入隔离模式**：忽略 `PYTHONPATH`、不自动 `import site`。
  所以 `..\src` / `..\vendor\wt-missile` 只能写在 `._pth` 里（路径相对 `python.exe`，
  这样整包挪位置也不会坏）。
* python.org 直连下载**反复中断**（`unexpected EOF`），换**华为云镜像**
  `mirrors.huaweicloud.com/python/<ver>/python-<ver>-embed-amd64.zip` 成功；PyPI 走阿里云镜像。

### 验证

* 组装脚本**内置冒烟测试**：用分发包自己的解释器出 png + pdf + svg，任何一种失败就中止组装，
  不会等对方双击才发现。（故意带上 pdf/svg —— 那两条路径才走 fontTools，是最容易误删的依赖。）
* 双击路径实测：`cmd /c 启动.bat --port 8799 --no-browser` → **HTTP 200 · 19770 字节 ·
  页面含「等时线」「PL-12」**。
* 分发包自己的解释器 + 包内 `kernel-cache`：全尺寸 1632 工况 **命中 100%**、等时线 13 层、
  `backend = compiled-c`、43.6 s。
* 分发说明见 `docs/DISTRIBUTION.md`；`build/` 与 `dist/` 已在 `.gitignore` 里（组装产物不入库）。


## 2026-09-27 · 表单静默丢字段：图上写的工况和用户填的不是一回事

**现象**（用户报）：选了预置想定，把距离改成 50 km 再出图，图上写的还是预置的距离。
按要求"举一反三"复查后，挖出**另一个更隐蔽的**：改目标方位角 `target_bearing_deg`，
整张图**一个字都不变**。

### 根因 1 —— `targets.build_scene()` 在猜

HTML 表单**每次都会提交全部字段**，服务端因此分不清"没动过"和"特意填成默认值"。旧逻辑
（`preset` 非空时）把凡是等于 `DEFAULT_FORM[key]` 的字段一律当成"用户没动过"丢掉：

| 预置 | 用户填 | 后端收到 |
| --- | --- | --- |
| `tail_chase` | `range_m=50000`（恰好是默认值） | `20000`（预置值） |

复现时只有 5 个字段暴露出来，纯属那个预置的值恰好不等于默认值 —— **缺陷覆盖全部 17 个字段**。

**修法：前端如实上报。** `webui.py` 的 JS 加 `DIRTY` 集合：给每个 `[data-field]` 挂
`input`/`change` 监听，`collect()` 时发 `f._dirty = Array.from(DIRTY).join(",")`；换预置时
`DIRTY.clear()`。关键性质：`fillForm()` 用的是**程序性赋值** `el.value = …`，按规范**不触发**
`input`/`change`，所以"选预置自动填表"不会污染手改记录 —— 白拿的语义正确。

后端 `_parse_dirty()` 收 `"a,b"` / 列表 / 集合；`None` 或缺失 ⇒ **退回旧的猜法**，
CLI 与老客户端行为**一字不变**（有用例钉住）。`_dirty` **不进** `WEB_ONLY_KEYS`，
否则 `_scene_part()` 会把它剔掉。

### 根因 2 —— 图上的文字漏字段

`figures.plane_subtitle()` 与 `spec.Scene.describe()`（进脚注第三行）都**没写**
`target_bearing_deg`，所以改方位全图无反应；`describe()` 还漏了载机俯仰、时长、风、
地面高、命中半径、近炸开关。

**修法：非默认才写。** 两边统一规则 —— 只有**偏离默认工况**的量才出现在文字里。
于是默认工况的输出**逐字不变**，`figures/` 与 `results/` 产物**一个字节都不用重算**
（`git status` 实测确认）。

### 顺带修掉的测试地雷：`PORT = 8765` 是个假防护

Windows 的 `SO_REUSEADDR` 允许**第二个 socket 绑同一端口**，所以"端口被占"**不抛
`OSError`**：`serve()` 正常返回，HTTP 请求却全进了那个旧进程。真踩到了 —— 验收免安装版留下的
`dist\导弹包线图\app\run_ui.py`（PID 22624）没关，它带着自己的 `cache: True` 与产物目录，
4×4 网格**全部命中缓存**；而 `engine.Engine.many` 在 `todo` 为空时**一次进度回调都不发**
（`engine.py:198` 的 `if not todo: return out`），进度就永远停在 `0/0`，看起来像"扫描坏了"。
现在 `PORT = 0` 交给系统分配。**教训：那句 `except OSError` 分支从来没生效过。**

### 回归用例

新增 `tests/test_form_dirty.py`（11 条）：6 预置 × 17 字段手填默认值必须生效、`_dirty` 的各种
拼法、老客户端兜底行为不变、**每个场景字段改了图上文字都必须变**、默认工况文字逐字锁定。
全量 **146/146 通过**。

### 遗留

`_dirty` 是 `build_scene()` 契约的合法扩展（未知键仍硬报错，有用例），表单口径写在
`targets.build_scene()` 的 docstring 里（已同步成 6 条规则），**不进** `docs/SOLVER-API.md` ——
那是内核契约，换了求解器才要读。

### 补记（同一次修复的第二轮）

* ⚠ **工况文字有第三处。** 除了 `figures.plane_subtitle()` 与 `spec.Scene.describe()`，
  `targets.describe_scene()` 是**页面 `scene_text`** 用的那一套（`webui.describe()` 优先用它，
  失败才退回 `Scene.describe()`）。三处并列、措辞各异 —— 第一轮只改了前两处，于是"改方位"
  在图上修好了、**页面上还是没反应**。是分发包的端到端验收（走 `/api/single` 读
  `scene_text`）把它抓出来的：单元测试全绿，因为我自己写的可见性检查只覆盖了前两处。
  现在三处都写方位，并加 `test_the_three_scene_texts_agree_on_the_basics()` 钉住
  "同一批事实三处都得有"，免得下次又只改一处。
  **教训：查"改了参数图上没反应"时，先把该工况的字符串出口数一遍。**
* **分发包验收脚本的两个坑**（都白踩过一次）：单发接口是 `/api/single` 而**不是**
  `/api/submit`（后者只认 `kind=scan|plot` 的 JSON），且必须**表单编码**而不是 JSON；
  `scene_text` 来自上面那第三处实现，不是 `Scene.describe()`。
* **`--no-clean` 会被只读文件挡住**：`results/reference_fig.png` 自带 `ReadOnly`（从
  `E:\WT` 拷来时就带着）。`rmtree_force()` 会先 `chmod` 所以删除没问题，但 `copytree`
  **覆盖**它时直接 `PermissionError: [Errno 13]`，组装半途而废且已拷进去的部分留在原地。
  结论：`--no-clean` 只适合"改了几个 `.py`"的增量重建；动了 `results/` 或 `figures/`
  就走干净重建。
* **Windows 上删目录失败优先怀疑 CWD**：`dist\导弹包线图` 已经是**空目录**却仍报
  `WinError 32` —— 是早先验收时 `cmd /c 启动.bat` 留下的 `cmd.exe`（PID 15412）**把那个目录
  当工作目录**。`taskkill` 掉它，目录立刻可删。
* 本轮最终状态：仓库全量 **147/147**；分发包干净重建 **132.8 MB / zip 53.8 MB**，
  根目录只有 `启动.bat` + `app/`，包内自带自检 **147/147**，端到端验收 4/4 全绿
  （含用户报的"预置 + 把距离填成默认值 50 km → 图上必须写 50 km"）。


---

## 12. 图2：β–γ 能力平面（`图2` 分支，2026-09-27）

### 12.1 一张图两层

| 层 | 内容 | 数据来源 | 开关 |
| --- | --- | --- | --- |
| 参考层 | 11 弹气泡（面积 ∝ 权威 ΔV）+ 等 `n*` 双曲线 + 双优/双差象限底色 | `bg.rows()`，**不跑求解器** | 总是画 |
| 仿真层 | 固定 ΔV，在 β×γ 网格上只改 `CxK`/`CxAoA` 扫出的命中时间等时线 + 色标 | `Engine(scaling_of=bg.scaling_for)` | `--bg-no-scan` 关 |

默认网格 β 步长 30 / γ 步长 2 → **43×24 = 1032 工况**，fast 档 **14.2 s**（jobs=8），命中 1032/1032，
出 4 级等时线（44~47 s）。三格式逐字节可复现（连跑两遍 sha256 一致）。

### 12.2 ⚠ 一个静默 no-op（本轮最有价值的发现）

`_patch_profile()` 的 `walk()` **只遍历 `node.items()`，也就是只改"已经存在的键"**。
第一版照着"`node[k] = updates[k]` 直接赋值就能新增键"的假设写，而 **11 型 blk 里一个都没有
`CxAoA`** —— 于是注入**完全没生效**：不报错、不生效，产物看起来一切正常。

**症状**：γ 轴在图上**完全不动**。同一个 β、γ = 45/70/100 三个点，
`t_hit = 45.185932964507536` 逐位相同；命中时间只随 β 变（4.3 s），不随 γ 变（0.0000 s）。

**为什么差点漏掉**：代数层的自洽测试全过（乘数算对了、反解闭环了），只有"结果真的变了"
这条端到端断言能抓住它。所以现在有一条钉死的用例：
`tests/test_bg_scan.py::test_gamma_reaches_the_kernel_at_nominal_beta`
（γ↑ ⇒ `t_hit`↑、末速↓）。

**修法**：`walk()` 之后补一个"补缺"分支，把 `updates` 里 blk 没有的键写到**顶层**
（内核就是从顶层读这些字段）。同时注意注进去的是**有效值**：
内核读 `p.get('CxAoA', 9.0) × (wingAreaMult² if applyWingAreaMultToCxAoA)`，
所以 `solver.effective_cx_aoa()` 先把这条规则算准，注入时顺手把那个开关关掉。

**教训（检查清单）**：往内核注入新字段后，**必须**有一条"结果真的变了"的端到端断言，
不能只看"乘数算对了"。同类坑：`engine.cache_key()` 旧实现只收 `(ΔV, BC)` 两个数，
β–γ 扫描的 `cxaoa_scale` 进不了键 —— 同列不同 γ 会**互相命中缓存**，而且看起来完全正常。
现在键吃**整块 `Scaling`**，`CACHE_SCHEMA` 3 → 4。

### 12.3 一条物理结论

直飞不机动的工况（50 km 迎头 / 双方 300 m/s / 10 km 高 / ideal）下，命中时间**几乎只由 β 决定**：

* 固定 β，γ 从 45 → 100：`t_hit` 45.11 → 45.48（**0.37 s**）；
* 固定 γ，β 从 2600 → 3700：`t_hit` **4.3 s**。

所以仿真等时线在图上**近乎竖直**。这不是画错，是 `a_loss = q·f/β + γ·F·(n·g0)²/q` 里
"低过载时基础项主导"。图上脚注如实写了读法，`tests/test_bg_scan.py` 把这条钉住了。
γ 要显出来得有高过载需求：**40° 离轴那一档已经能看到 γ=100 直接脱靶**（`lifetime` 事件），
但本项目 UI 的预置工况都是直飞，本轮不引入机动目标（`Scene.maneuvers` 内核支持、接口留着但没暴露）。

### 12.4 接口命名的一个坑（`--bg-alt` vs `--alt`）

`BgRequest.alt_m`（图2 的**参考工况高度**，只影响等 `n*` 线）与 `Scene.alt_m`（载机发射高度）
同名但语义完全不同。第一版 CLI 让两个选项都写 `dest="alt_m"`，于是
`--bg-alt 3000 --alt 7000` 里后者覆盖前者，`_request()` 还会把 `bg_alt_m` 当 dataclass 字段名传进去
（`TypeError`）。**划不清就会"改参考高度顺手改掉发射高度"，而且不报错。**

现在有唯一一张改名表 `cli._BG_ALIASES = {"alt_m": "bg_alt_m", "speed_ms": "bg_speed_ms"}`：
CLI 的 `dest`、JSON 的键、WebUI 的表单名都用外部名，`_request()` 折回 dataclass 字段名。
同理 `WebUI.WEB_ONLY_KEYS` 必须收录 `figure` / `beta_step` / `gamma_step` / `dv_pin` / `n_ref` /
`bg_alt_m` / `bg_speed_ms`，否则 `targets.build_scene()` 会把正常提交判成"不认识的字段"。

### 12.5 测试与产物

* `tests/test_bg.py` 32 项（黄金值，来自 `_recon` 文档，不跑或只跑很少的求解器）；
* `tests/test_bg_scan.py` 16 项（反解闭环、缓存键、单调性双向、**注入真的生效**、Engine 钩子）；
* `tests/test_bg_pipeline.py` 10 项（`run_bg` 产物、CLI 字段覆盖、别名不串）；
* `tests/test_figures_bg.py` 12 项（图2 出图契约、三格式可复现）；
* `tests/test_webui_bg.py` 8 项（真起服务的图2 端到端：表单 → 后台任务 → 进度 → 产物）。

全量自检 **225/225**。正式产物：
`figures/fig_bg_plane_default.{png,pdf,svg}`、
`results/bg_default_points.csv` / `bg_default_cases.csv` / `bg_default_isolines.csv` / `bg_default.json`。
复现：`python -m missile_sim --figure bg --tag default`。
---

## 13. 机动目标可行性（2026-09-29）

用户："红区绿区没必要，另外图二的等时线也是固定条件然后改 CxK 扫描吗？那 γ 是改的 CxAOA 吗？
如果是我计划引入机动目标，我有几个设想的场景，你先打通可行性。"

### 13.1 象限底色删除

`BG_GOOD_*` / `BG_BAD_*` 常量、`_bg_quadrants()`、图例里那两块色标全部删除。
理由：两个阈值（β≥3250 且 γ≤70 / β≤3000 且 γ≥85）是对着 11 弹池目测定的，换池子即失效，
画在图上会被当成有物理含义的分界。`tests/test_figures_bg.py::test_no_quadrant_shading_anymore`
直接断言产物 SVG 里不再出现 `#E8F5E9`/`#FDECEA` 与"双优/双差"。图已重出。

### 13.2 等时线机制（确认）

图2 仿真层：**固定基准弹标称 ΔV（thrust_scale 吸收差值）**，在 β×γ 网格上
**只改两个阻力系数** —— β 走 `CxK`（`cx_scale = β_blk/β_t`），γ 走 `CxAoA`
（`cxaoa_scale = (γ_t/γ_blk)/cx_scale`）。其余量一个不动。实现见 `bg.scaling_for()`。

### 13.3 机动目标：内核全通，外壳只通一条

详见 `docs/MANEUVER-TARGETS.md`（全文）。要点：

* 三条通道 `maneuvers` / `turn_rate_rad_s` / `samples` 内核**全部生效**；
  只有 `maneuvers` 在外壳里全通（Scene 字段 + scenario_dict 出口 + cache_key + 校验）。
  另两条"内核认、外壳不认"（Scene 是 frozen dataclass，连 setattr 都挂不上）。
* `maneuvers` 是**世界系分段常值加速度** ⇒ 固定方向推不是转弯；真转弯要按
  ω = n·g0/|v_h| 逐段转动加速度方向（`.tmp_test/probe_maneuver.py::turn_schedule()` 是原型）。
* ⚠ **目标过载不是单调难度轴**（实测 β=3078/γ=56.6、30s 起转 8s）：
  0.5~9.5G 命中（t_hit 45.2→79.6s）→ 10~15.5G **脱靶**（峰值 1470 m @12.5G）→ ≥16G 又命中。
  因为 R = v²/(n·g0)，n 大 ⇒ R 小 ⇒ 目标"待在原地"。
  二分求"最大可对付过载"会给出虚假的 28G 饱和值 —— 这个坑当场踩过一次。
* γ 被激活：6G 转弯时 γ 40→140 使 t_hit 散开 **3.00 s**（直飞只有 0.67 s），
  8G 时 **10.43 s**；全程 3G 盘旋下 γ=100 命中而 γ=140 脱靶。
* 结论：不要让用户输入一个"最大过载"，而要让用户给**想定**，我们出图（命中窗口图 / β×γ 扫描）。

## 14. 想定一：crank → 正侧方（2026-09-30）

用户给了第一个机动想定：直飞 → 发射后一定时间转到 70°附近 crank（60~90 视战机而定）→
导弹开机后转正侧方 90° → 可选固定频率/振幅上下震荡。结论：**可行，且是目前最能体现
图2 两轴价值的场景**。全文与全部实测数字见 `docs/MANEUVER-TARGETS.md` §8。

关键结论（每条都有实测支撑）：

* **内核没有"导弹开机"事件**：`seeker_assumptions` 固定 `permanent_lock` /
  `unlimited_acquisition`，`observed_range_channel_valid` 是静态的。
  ⇒ 开机口径由外壳定，推荐"给距离 + 一遍法"：在**不含正侧方腿**的轨迹上取首次
  `range ≤ R` 的时刻。⚠ 拿已加腿的轨迹迭代会漂移（自指条件），别迭代。
* **模型层已入仓**：`src/missile_sim/flightpath.py`（航向指令 → `maneuvers` 解析编译）
  + `tests/test_flightpath.py` 21 项。三个坑都锁进测试了：
  (a) 腿重叠必须**截断**而非叠加（错法总转角只剩 70%，但结果看起来正常）；
  (b) 腿必须按时序（乱序静默按错序执行）；(c) `samples` 必须逐字覆盖到 `duration_s`
  （`t += dt` 累加会给出 149.99999999999997，被内核拒收）。
* **两条路互校有效**：`maneuvers`（0.1 s 分段常值）vs `samples`（精确积分）。
  段长 0.5/0.2/0.1/0.05/0.02 s ⇒ t_hit 与精确值的差 0.868/0.099/0.199/0.084/**0.037** s，
  收敛。**第一条路写错时就是靠这条互校抓出来的（差 6.06 s）。**
* **crank 必须早开始**：5G 转 70° 要 7.48 s。crank 排在发射后 25 s（距离只剩 20.5 km）
  时只转了 49°，于是 **crank 角 60/70/80/90° 给出完全相同的 t_hit** —— 参数是假的。
  取 t_crank=8 s 后：60°→65.0 s、70°→67.5 s、80°→71.2 s、90°→76.2 s（直飞 45.2 s）。
* **震荡能造成脱靶，但要选对角落**：代价由位移幅度 `v·amp/(2πf)` 与目标横向过载
  `v·amp·2πf` 共同决定。±6°/0.3 Hz（6G 却只有 17 m 位移）毫无影响；
  **±30°/0.1 Hz（10.1G、250 m）⇒ 脱靶 207.5 m**。
* **γ 第一次决定命中与否**：β 2580~2660 区间内，γ=40 **全部命中**、γ=91.2 **全部脱靶**
  ⇒ 两轴交换率约 80 个 β。γ=56.6 时 β 的命中阈值 β*≈2600，
  而**直飞时 β=2567 也命中** ⇒ 阈值完全是这条轨迹造的。
  机理：同 β=2800 下 γ 从 40 拉到 91.2，弹速只低 1.3%（549→542 m/s），
  但同一时刻距目标远 400~580 m ⇒ 轨迹被整体推后，末段闭合窗口收窄。
  **不是控制权限不够**（末段实际横向过载仅 4~5G），是"能量换位移"的账。
* **11 型弹命中 6/11**（t_crank=8 s）：低 β 的 R-77-1/MICA/R-Darter/R-77/Derby 全脱靶
  （897~1975 m）。且**排序与 β 不一致**：按 β 排第一的 AAM-4 按命中时间排最后
  （59.842 s vs 120D 的 59.390 s），因为它用最高 β 换来了最高 γ（89.32 vs 57.06）。
  ⇒ 这就是"两轴互相独立、合起来才完整刻画"的直接证据。
* **外壳尚未接入**：`Scene` / `scenario_dict()` / `cache_key()` / `targets._FORM_KEYS`
  都还没动，现在跑不出这条想定，只能用测试与文档里的实测数字。接入清单见 §8.7。
## 15. 用户确认四条口径（2026-09-30）——"开机距离"就在 blk 里

用户回复了四条（详见 `docs/MANEUVER-TARGETS.md` §8.8），前三条把契约定下来了：

* **开机距离 = `guidance.lockDistance`**（变量名找到了）。实测 120A/120C/120D、MICA、
  Derby、AAM-4、R-Darter = **20000**；PL-12/PL-12A、R-77/R-77-1 = **16000** ——
  和用户凭记忆给的"120 系列/德比/米卡 20 km、PL12/R77 系列 16 km"**完全一致**。
  ⚠ 内核 `wt_missile.py` 里 grep **`lockDistance` 零命中**（与 `permanent_lock` +
  `unlimited_acquisition` 一致）：它是 blk 里内核不用的字段，**正好当我们"开机"的定义**，
  不用改内核。另：`radarSeeker.receiver.range` 也是 16000 但全弹一样，不是区分项。
* **转向过载 6~14G 可调、默认 9G**；转 70° 用时 6G 6.23 s / 9G 4.15 s / 14G 2.67 s。
  用户的定性口径："**没转完正是对应实战中没能完成 39 干扰从而被击落**" ——
  所以"是否转完"和"开机时实际航向"要作为**输出量**报出来，不是把参数判为无效（原来 §8.4
  的措辞已改）。
* **39 干扰成败网格**（开机 20 km、crank 70°、PL-12、7 时机 × 6 过载 = 42 点）：
  只有 (crank 2 s, 10~14G) 这 3 格**脱靶**（= 干扰成功）；t_crank ≥ 22 s 时 6~10G
  **全都转不完 ⇒ 被击落**；中间一大片（6~22 s）都是被击落。
  ⚠ **非单调**：9G→10G 在 t_crank=2 s 时从"被击落"变"脱靶"，但在 6 s 时几乎无差别。
* **`crank_beam()` 补了边界语义**：开机早于 crank 时 `t_beam = max(t_beam, t_crank)`
  —— 弹已开机，crank 无从谈起，从当前航向**直接转正侧方**（180°→90° 一次转完）。
  原先这会生成一个乱序腿表而被 `PathSchedule` 拒绝（探针就是这么发现的）。测试 +1（22 项）。
* **⚠ 锚点必须用同一枚弹反求**：同一 crank-only 轨迹上"20 km 出现在何时"随 β/γ 变动 ——
  标称 29.40 s、β3000/γ40 29.44、β3000/γ91.2 29.77、β2500/γ91.2 31.10 s（弱弹差 1.7 s）。
  对 t_hit 影响约 0.4 s，**但在命中边界附近足以翻转结果** ⇒ 出图时每点各反求一次（成本 ×2）。
* **9G + 各自 lockDistance 下的 11 型弹**：仍命中 6/11，脱靶的还是低 β 那五型
  （R-77-1 1272 m / MICA 1989 m / R-Darter 2211 m / R-77 2378 m / Derby 2695 m）；
  按 β 排序与按 t_hit 排序**仍然不一致**。
  附带发现：**开机距离本身是战术量** —— 16 km 那组比 20 km 那组多 5 s crank 时间
  （t_beam 34.46 vs 29.40 s），所以 PL-12 家族"沾了开机晚的光"，但仍比 120 家族慢。
* **震荡默认值待用户经验数据**：接口按 (振幅 deg, 频率 Hz) 做，用户给之前**默认关闭**，
  不自造经验值（字段里放占位说明）。
* **外壳接入的最终形状**（§8.7）：表单字段 = crank 起始/角度、开机距离（默认 `lockDistance`）、
  正侧方角、转向过载（默认 9G）、震荡振幅+频率（默认关）；输出加"转完?"与"开机时航向"；
  第一优先出图 = **39 干扰成败图**。
## 16. 图2 附加俯视轨迹面板 —— 计划（2026-09-30 夜，未实施）

用户睡前给了取向：**不求 β/γ 主导交换的解析临界点**（沿用等时线 + 斜率读法就够直观）、
**图一保持不变**、**图二额外附加俯视轨迹**（敌机 + 导弹，标明"导引头开机 / 开始转入 crank /
crank 段 / 开始由 crank 转入 39 / 39 段"，不同段用颜色区分）。3D 渲染记入后续。
完整计划落盘在 `docs/PLAN-FIG3-TRAJECTORY.md`（含数据契约、分段表、5 阶段、10 条预判坑、
4 个待拍板项），本轮**不动代码**。

要点（供实施时先看这一段）：

* **绕不过去的事实**：图2 是手工固定版面（`FIG_SIZE=(12.0,6.8)`、`AX_RECT`、`CAX_RECT`、
  题头与脚注手工锚定）。往同一画布加面板 ⇒ 主轴矩形/画布必须变 ⇒ **现有
  `fig_bg_plane_default.*` 字节必变**，图2 的字节测试与 manifest 要重基线。
  所以给了两方案（推荐 A：现有文件逐字节不动 + 新增 `fig_bg_traj_*` + 拼版预览；
  B：直接改默认图为两面板 + 重基线）。**待用户拍板**。
* **朝向口径**：内核 `heading 0=+x / 90=+z / 180=−x` ⇒ crank 段 110°、39 段 90°，
  39 段在俯视图里**平行于 z 轴**。必须 `set_aspect("equal")`，否则 110° 与 90° 看起来一样。
* **节点一律查 `rows` 的表**（`dt=1/48 s`），不自算第二套时间口径；
  "导引头开机"建议画成空心大圆 **+ 连到目标当时位置的细线**并标 `R=16.0 km`。
* **分段直接由 `PathSchedule.table()` 的 ω 表折出**（新增 `segments()`），
  不另做时间算术 —— 这也是 §8.3"腿重叠"坑的防线。
* ⚠ **"没转完"天然可见**：两条指令同时刻下达 ⇒ 后一条截断前一条 ⇒ 180° 一次弧转到 90°，
  **没有 110° 平台段**。这正是"没做成 39 干扰 ⇒ 被击落"的可视化，图例要单列这一条。
* ⚠ **震荡在俯视图里看不见**（若"上下震荡"指高度方向）—— 最容易被误解的一点，
  要么图注写明，要么加一个很扁的侧视 inset。**待用户确认方向**。
* **第一版不碰 `Scene` 契约**：只需 `maneuvers`（已全通），所以 `turn_rate_rad_s` / `samples`
  两条通道**不接**，`CACHE_SCHEMA` 也**不用动**；预跑（无 39 腿）与正式跑是两个 Scene，
  各自进缓存是正确的。
* **必须输出的两个量**：`anchor.completed`（是否转完）与 `anchor.heading_at_beam_deg`
  （开机时实际航向）。
* 数据契约：新增 `Segment` / `TrajMark` / `ScenarioRun` 三个纯数据类，
  出图、`results/bg_traj_*.json`、航迹 CSV 三方共用；图里每个节点都能在 CSV 里查到（可复核）。
* 另记一条边界（进 `docs/SOLVER-API.md` 时别忘）：**`guidance.lockDistance` 内核不读**，
  由外壳消费作为"导引头开机"的定义。
## 17. 图3 定案：独立成图（2026-09-30 补充）

用户看完计划后定案，要点（计划全文见 `docs/PLAN-FIG3-TRAJECTORY.md`）：

* **改成独立的"图3"**，不再往图2 上叠面板。用户原话："那就直接弄成独立的图3，
  细想来确实是独立更贴切。" ⇒ 直接收益：上一轮那个"加面板必然改图2 字节、要重基线"
  的纠结点**整个消失**，图2 一个字节都不用动。三张图分工：
  图1 ΔV–BC / 图2 β–γ 能力平面 / **图3 一个机动想定的轨迹**（`fig_traj_<tag>.*`）。
  CLI 的 `--figure` 扩成可组合 `plane,bg,traj`（保留 `both` = `plane,bg` 兼容，新增 `all`）。
* **主方案仍是纯俯视**，但用**副面板"高度–时间"**把看不见的那一维讲清楚
  （一物三用：高度方向震荡可见 / 节点的时间疏密可读 / 脱靶时 39 段拖多久一眼看到），
  节点在两幅图上**同一时刻**、纸面上竖直对齐；再加一个**放大 inset** 画"开机→转39"
  那 1~2 s（俯视图上那 20° 角差在 50 km 量级里看不出来）。
  → 上一轮"震荡是高度还是水平方向"这条**不再阻塞**：副面板两种情况都覆盖。
* **输入阶段给 3D 预览**（用户点名："开始解算前用户输入的时候也有 3D 动画直观展示，
  我觉得这样用户是能拿捏准的"）。⚠ 关键洞察：**目标航迹是纯运动学，不需要求解器** ——
  `PathSchedule.samples()` 只依赖（速度、起始航向、crank 时机/角度、转向过载、正侧方角、
  震荡），毫秒级。所以"改一个参数立刻看到 3D 轨迹"做得到，解算那几十秒留给正式图。
  3D 用 matplotlib 自带的 `mplot3d`（**无新依赖**）；"动画"用服务端预渲染 N 帧方位角
  + 前端 `<img>` 轮播（纯标准库，**不引外部 JS/CDN**，保住"离线分发包双击即用"的约束）。
* **可交互 3D（鼠标拖动换视角）记为备用方案**（用户："这需要交互式网页，记为备用方案"）。
  诱人是因为数据本来就是 3D 的、俯视图天然丢一维；成本在于现有 WebUI 是纯标准库离线包，
  引入 Three.js 必须单文件内联、不许 CDN。低成本中间态可先做：服务端**多角度拼图**或
  转一圈帧序列（与输入预览同一套机制）。触发条件：主方案落地后仍嫌视角不够。
* 计划里同步更新：分段表、`TrajRun` 数据契约（独立于 `BgRequest` 的 `TrajRequest`）、
  5 阶段实现步骤（P4 = 输入阶段 3D 预览）、11 条预判坑、待拍板 3 项。
* 仍未定的两项：**震荡默认振幅/频率**（等你经验数据，之前默认关闭）、
  **"导引头开机"与"开始转入39"是否同刻**（默认同刻，延迟 0）、**图3 跑哪几型弹**。
## 18. 图3 的分支策略（2026-09-30 追加）

用户："图3 同样在图2 整体完成后单独分支，这只是一个纯展示性的所以可以作为树梢。"

* **分支点**：**在 `图2` 整体完成之后，从完成后的 `图2` 分出单独分支**（建议名 `图3`）。
  好处：`图3` 天然继承 `src/missile_sim/flightpath.py`、`docs/MANEUVER-TARGETS.md` 与本计划；
  而且**图3 的图注要指回图2 上的那个点**（同一个 (β, γ)），图2 就在同一分支上，最顺。
  备选是从 `restart` 分（图3 其实不依赖 β–γ 平面），代价是 cherry-pick 两个提交、
  且图注要指回的图2 不在分支上 —— **不推荐**。
* **定位 = 纯展示性的叶节点（树梢）**：整棵树上最后一片叶子，没有别的功能依赖它，
  做不完也不影响前两张图 ⇒ **排最后、优先级最低**，可以慢慢打磨。
* **叶子约束（这条是原则，不是建议）**：叶节点**只消费、不改变上游契约** ——
  图3 **不许**改内核（`vendor/` 只读）、**不许**改 `Scene` / `scenario_dict()` / `cache_key()`
  / `CACHE_SCHEMA`。这正是"第一版不接 `turn_rate_rad_s` / `samples`，只需 `maneuvers`"
  的由来。哪天图3 非要动契约，它就不是叶子了，应当拆成独立特性分支。
* **`图2` 的收尾清单**（做完才分图3）已写进 `docs/RESTART-PLAN.md` §11 第 5 条，只有两件事：
  1. `docs/SOLVER-API.md` **§4** 补三条实测边界 —— 内核**没有"导弹开机/pitbull"事件**
     （`seeker_assumptions` 固定 `permanent_lock` + `unlimited_acquisition`，
     `rows.observed_range_channel_valid` 是**静态**列）、**`guidance.lockDistance` 内核不读**
     （grep 零命中）由外壳消费作为开机定义、`maneuvers` 是**世界系分段常值加速度**
     且**固定方向的加速度不是转弯**；
  2. `docs/SOLVER-API.md` **§1.2** 确认 `Scene.maneuvers` 有出口说明，并指向模型层
     `flightpath.py` 与 `docs/MANEUVER-TARGETS.md`。
  查证：原以为要补的 §2.1"β–γ 扫描的乘数注入契约"**早在图2 落地时就写完了**
  （含 `_patch_profile()` 只能改已存在键 ⇒ 第一版注入 `CxAoA` 是静默 no-op 这个坑）。
  然后：全量测试 + `git diff --stat` 对照，打一次收尾提交，再 `git switch -c 图3`。
* ⚠ **过程记录（本轮踩的 git 坑）**：`git mv` 已经把改名**放进索引**，之后再
  `git add <旧路径>` 会因为 pathspec 不匹配让**整条命令失败**（一个文件都没加），
  于是提交里只有"rename 100%"、**内容是旧的**，真实改动还留在工作区。
  症状：`git show <commit>:<path>` 的头一行还是旧标题。
  处置：`git add <新路径> <其他>` → `git commit --amend -F <同一个消息文件>`，
  提交 `48cc49b` → `104aba9`。**教训：改名后不要再引用旧路径去 add。**
## 19. 图3 契约收口：反应延迟 + 只跑基准弹（2026-09-30）

用户三条收口（原话）：

1. "正常来说看到 RWR 告警才转，按人的反应时间可以酌情给延迟"
2. "图3只跑被选中的那型基准弹即可"
3. "开机早于 crank则同样给与延迟，因为等于是没准备预规避直接开始39"

### 19.1 定稿的规则

```text
t_react = t_beam + react_delay_s        # 开机 + 人的反应时间；默认 1.0 s（可调）
若 t_react >= t_crank：腿 = [crank @ t_crank(70°), 39 @ t_react(90°)]   # crank 可能被截断
若 t_react <  t_crank：腿 = [39 @ t_react(90°)]                        # 丢弃 crank 腿，延迟照给
```

* **「导引头开机」与「开始由 crank 转入 39」是两个不同的节点**（延迟为 0 时才重合）
  —— 这正是用户点名要标的 5 类节点里那两个，图3 要各画一个点。
* 延迟期间目标**不是停着等**：仍在原航向上飞（crank 段 110°，或没来得及 crank 时仍 180°），
  所以第 3 段（或第 1 段）会延长 `react_delay_s` 秒。
* ⚠ **现有代码是旧规则**：`flightpath.crank_beam()` 里是 `t_beam = max(t_beam, t_crank)`、
  且**没有延迟参数** ⇒ 必须改（加 `react_delay_s` 默认 1.0、按上表分支、改
  `test_beam_before_crank_means_go_straight_to_beam`）。已列为 **`图2` 收尾项**
  （`docs/RESTART-PLAN.md` §11 第 5 条），在 `图3` 分支之前完成。
* **图3 只跑"被选中的那型基准弹"**（全局 `--standard`，默认 PL-12）⇒ `TrajRequest` **不设弹型字段**，
  `lockDistance` 与图注里的 (β, γ) 都取自该型；这样图3 与图2 上的圈标记是同一枚弹。

### 19.2 实测：延迟帮的是导弹（每 1 s 吃掉约 78 m 脱靶余量）

**远离边界时是二阶**（PL-12 / 16 km / t_crank=8 / 9G）：

| 延迟 | 0 s | 0.5 s | 1.0 s | 2.0 s | 3.0 s |
| --- | --- | --- | --- | --- | --- |
| t_hit | 69.554 | 69.363 | 69.172 | 68.794 | 68.418 |

⇒ 只早约 **0.38 s / 秒延迟**，全部仍命中。

**边界附近是一阶量** —— 脱靶量随延迟**线性变小，约 −78 m 每秒**：

| 脱靶格（开机 20 km / crank 70°） | 0 s | 0.5 s | 1.0 s | 1.5 s | 2.0 s | 斜率 |
| --- | --- | --- | --- | --- | --- | --- |
| 10 G | 229.6 m | 190.1 | 151.0 | 112.1 | 73.8 | −78.0 m/s |
| 12 G | 440.6 m | 400.5 | 360.4 | 320.5 | 280.8 | −79.9 m/s |
| 14 G | 395.2 m | 354.1 | 313.2 | 272.4 | 231.9 | −81.7 m/s |

11 型里脱靶的五型（各自 `lockDistance`、延迟 0 → 1.0 s）落在同一条线上：
R-77-1 1153.7→1074.9（−78.8）/ MICA 1522.4→1450.1（−72.3）/
R-Darter 2044.4→1963.9（−80.5）/ R-77 2224.6→2141.7（−82.9）/ Derby 2217.0→2143.0（−74.0）。

* 10 个工况落在 **−72 ~ −83 m/s**，跨越 β 2567~3078、开机 16/20 km、过载 9~14 G —— 稳定得反常。
* **机理（别写反）**：延迟期间目标在 110° 上，`cos110° = −0.342` ⇒ **仍在向导弹靠近 103 m/s**；
  "多飞 282 m 侧向"被"多逼近 103 m"抵掉一部分 ⇒ **净效应帮导弹**。
  所以"看到告警才转"对目标是个真实代价，不是模型噪声。
* 引信量级 10 m，所以"余量 73.8 m"那格（10G + 2 s 延迟）再晚约 0.9 s 就会被翻成命中。
* 五型脱靶弹在延迟 1 s 后**仍然全部脱靶** ⇒ §8.8.5 的 6/11 命中结论对延迟是**稳健的**。

### 19.3 边界规则修正的实测差

t_crank=26 s / 开机 20 km（t_beam=25.48 s，早于 crank 起始）、9G：

| 读法 | 转入 39 起于 | t_hit |
| --- | --- | --- |
| 旧规则（夹到 t_crank） | 26.00 s | 59.528 s |
| 新规则（丢弃 crank） | 25.48 s | 60.086 s |

差 0.56 s，方向是**新规则更早转 39 ⇒ 弹飞得更久**（侧方段去掉了接近分量）—— 与 19.2 机理一致。
（延迟 ≥0.52 s 时两种读法重合，因为那时 `t_react` 已经晚于 `t_crank`。）

### 19.4 落盘位置

`docs/MANEUVER-TARGETS.md` §8.8.3（边界规则修订）+ **§8.9（新增：延迟契约与全部实测表）**；
`docs/PLAN-FIG3-TRAJECTORY.md` §0（两条新拍板）/ §3.2（分段表改用 `t_react`）/
**§3.3（新增：延迟实测效应）**/ §5 P1-P2（`react_delay_s` + 边界规则修正是 P1 第一项）/
§8 第 12~14 条（新坑）/ §9（待拍板从 3 项收到 **1 项**：只剩震荡默认振幅/频率）；
`AGENTS.md` 机动目标一节；`docs/RESTART-PLAN.md` §11 第 5 条（`图2` 收尾第一项）。
本轮**仍未动代码**（探针在 `.tmp_test/`，gitignored）。

## 20. 图2 收尾：延迟契约落地 + 内核边界实测（2026-09-30）

§19 只落了**文档**（当时代码还是旧规则）；本轮把**代码、测试、内核边界文档**一起收口，
然后从"完成后的 `图2`"切出 `图3` 分支。

### 20.1 代码：`crank_beam()` 的边界规则换成定稿版

`src/missile_sim/flightpath.py`：

```python
def crank_beam(t_crank, crank_deg, t_beam, beam_deg=90.0, speed_ms=300.0,
               g_crank=5.0, g_beam=5.0, react_delay_s=1.0, weave=None): ...
    t_react = t_beam + react_delay_s
    if t_react <= t_crank:            # 告警来得太晚：丢弃 crank 腿
        legs = (TurnLeg(t_react, 180 - beam_deg, g_beam, "cw"),)
    else:                             # 两条腿，crank 可能被截断（"没转完"）
        legs = (TurnLeg(t_crank, 180 - crank_deg, g_crank, "cw"),
                TurnLeg(t_react, 180 - beam_deg, g_beam, "cw"))
```

* `react_delay_s` 默认 **1.0 s**；`t_react <= t_crank`（**含相等**）丢弃 crank 腿 ——
  两种情况轨迹完全等价，丢弃只是不会在 `table()` 里留下 `(t, t, ω, ψ)` 空段。
* `react_delay_s` 为负 / NaN / Inf ⇒ 构造期 `ValueError`。
* 全仓 grep 确认 `crank_beam()` **没有任何生产调用方**（只有测试），所以换语义是安全的；
  `flightpath` 也还没有被任何 `src/` 模块 import，因此**不影响任何已跟踪产物**（`figures/`、`results/` 字节不动）。

### 20.2 测试：`-k flightpath` 22 → 27，`-k solver_api` 15 → 17（全量 247 → 254）

* 作废 `test_beam_before_crank_means_go_straight_to_beam`（它锁的是旧的 `[26.0, 26.0]`），
  新增/改写：`test_beam_command_before_crank_drops_the_crank_leg`、
  `test_delay_applies_when_beam_command_precedes_crank`（用户最新口径的专属回归：
  `t_beam=20.0` + 延迟 1.0 ⇒ 腿表 `[21.0]`，既不是 20.0 也不是 26.0）、
  `test_beam_command_equal_to_crank_drops_the_crank_leg`（钉住 `<=` 这一侧）、
  `test_react_delay_default_is_one_second`（钉住文档默认值 1.0）、
  `test_react_delay_shifts_the_beam_command`（延迟窗口内航向仍是 110°、角速度为 0）、
  `test_bad_react_delay_is_rejected`。
* `tests/test_solver_api.py::test_kernel_rejects_non_increasing_maneuver_times`：
  乱序 / 重复时刻都必须是 `Shot(ok=False)` 且错误里含 `strictly increasing`
  （这条测试的作用是**把 20.4 的更正锁住**：谁再把"静默按错序执行"写回来就会先撞上它）。
* `tests/test_solver_api.py::test_crank_beam_scenario_end_to_end`：走**外壳 API**
  （`solver.run` + `Scene`）复现 §8.8.4/§8.8.5/§8.9 的三个数 —— 一遍法反求锚点
  **34.46 s**、延迟 0 ⇒ **69.554 s**、延迟 1.0 ⇒ **69.172 s**。**第一次跑就全中**，
  说明探针路径与外壳路径给出同一组数字（这比探针自证更有力）。
* ⚠ 顺带记一个坑：`Shot.rows` 是 `solver.trajectory()` **精简过**的轨迹，
  键名是 **`t` / `range` / `x` / `y` / `v` / `mass` / `thrust`** ——
  不是内核原始的 `time_s` / `range_m`。探针脚本用原始行，测试用 `Shot.rows`，两者别混。

### 20.3 内核边界（写进 `docs/SOLVER-API.md` §4 的三条）

1. **没有"导弹开机 / pitbull"事件**：`summary['seeker_assumptions']` 恒为
   `{'permanent_lock': True, 'unlimited_acquisition': True, 'unlimited_tracking_rate': True,
   'unlimited_off_boresight': True}`（`wt_missile.py:2750`）——
   ⚠ **是四个键**，之前笔记里只写了前两个，本轮按源码补全。
   逐采样行的 `observed_range_channel_valid` 由导引头**静态通道能力**决定
   （`:1886` = `p[P_locked] && p[P_range_valid]`），**不随时间变**：它说的是"这枚弹有没有测距通道"，
   **不是**"导引头开没开机"。
2. **`guidance.lockDistance` 内核不读**（`wt_missile.py` grep 零命中，只在 blk 资源里），
   于是正好当"开机"的物理定义：120A/120C/120D/MICA/Derby/AAM-4/R-Darter = 20000 m，
   PL-12/PL-12A/R-77/R-77-1 = 16000 m。⚠ `radarSeeker.receiver.range` 对 11 弹**全是 16000**，
   不能当区分依据。
3. **`maneuvers` 的语义与硬校验**：世界系分段常值加速度、`time_s` 是**绝对**时间、
   固定方向加速度**不是转弯**；时刻必须非负且**严格递增**。

### 20.4 更正一处被证伪的旧表述（重要）

仓库四处写着"目标运动的腿乱序会被引擎**静默按错序执行**（不报错、只是结果不对）"。
**实测证伪**：这是一次**硬拒绝**。

实测（`fast` 档，直接喂内核）：

| 输入 | 结果 |
| --- | --- |
| 乱序 5 s → 3 s | `ValueError: Maneuver times must be nonnegative and strictly increasing` |
| 重复 3 s / 3 s | 同上 |
| 同刻 3 s / 3 s / 4 s | 同上 |
| 正常 3 s / 5 s | 通过 |

源码同证：`wt_missile.py:247-248` 里 `time <= previous` 就 `raise`；外壳另有一道预检
（`targets.py:363` `maneuvers 的时间必须严格递增`），`solver.scenario_dict` 按原顺序搬运
（不排序、不丢弃）⇒ **没有任何静默路径**。

已改：`AGENTS.md`、`flightpath.py`（docstring + 报错文案）、`docs/MANEUVER-TARGETS.md` §8.3、
`docs/SOLVER-API.md` §4。**`NOTES.md` 第 959 行的历史记录不动**（日志按原样保留，更正记在本节）。
⚠ 真正**静默**的风险是另一件事：把**相对偏移**当成**绝对时刻**填 —— 那种时刻表看起来递增、
内核照样接受，结果全错。`PathSchedule` 里那道按时序的 `raise` 保留，理由改成"`table()` 的截断语义
依赖顺序，且错误要带意图在最靠外一层报出来"。

### 20.5 交付

`-k flightpath` 27 项、`-k solver_api` 17 项、全量 **254 项**全绿；`git diff --stat` 与
`git diff -w --stat` 一致；一次收尾提交后 `git switch -c 图3`（只建分支，不写代码）。
图3 的实施计划见 `docs/PLAN-FIG3-TRAJECTORY.md`（§5 P1/P2 的验收数字已被本轮测试锁住）。

### 21. 图3：机动想定的完整轨迹（v1 落地）

**21.1 用户口径（定稿，别再自行发挥）**：敌机不是"持续定 G 转弯"，而是
**直飞 → 看到 RWR 告警后（人反应延迟）转到 70° 附近做 crank 预防御 → 导弹开机后转入正 39 位（90°）**，
可选的叠加**固定频率/振幅的俯仰震荡**。三个节点都要在图上看得见：
**告警/预规避落点、导引头开机、开始转入 39**；`--traj-preview` 要在**输入阶段**就能看 3D。

**21.2 两条口径（都不许改）**：
* **"导引头开机"没有内核事件**（内核只有 `permanent_lock` + `unlimited_acquisition`），
  所以定义成 **首个 `range ≤ blk 的 guidance.lockDistance`**（PL-12/R-77 系列 16 km，
  120 系列/MICA/Derby/AAM-4/R-Darter 20 km），并且用**一遍法**在**不含 39 腿**的轨迹上反求、
  **同一枚弹**、**不插值、不迭代**（自指条件，迭代会漂移）。
* **`t_react = t_beam + react_delay_s`**（默认 1.0 s = 人的反应时间）；
  `anchor.completed`（**开机时**转没转完）看 `t_beam`，`Segment.truncated`（39 指令**截断**了 crank 转弯）
  看 `t_react` —— **两个不同的节点**，别混。
  **延迟帮的是导弹**（延迟期间目标在 110° 上仍有 `cos110° = −0.342` 的接近分量）。

**21.3 锁值（PL-12 / 50 km 迎头 / 16 km 开机 / crank 8 s 70°@9G / 39 位 90°@9G）**：
`t_beam = 34.458 s`（该行 `range = 15989.97 m`）、crank 转完 12.153 s（航向 110°）、
延迟 0 ⇒ 命中 **69.554 s**、延迟 1.0 ⇒ **69.172 s**；一遍法成本 fast 档两遍 ≈0.4~0.5 s。
边界：t_crank 26 s ⇒ `completed = False`、开机航向 125.2°；t_crank 40 s + 钉死 t_beam ⇒
**丢弃 crank 腿**，段数 **3**（直飞/转入39/39保持）、`completed = None`、开机航向 180°。

**21.4 独立对抗性验证（`fig3-verifier`，只读，证据在 `.tmp_test/verify/`，报告 `REPORT-task5.md`）**：
数值层（锁值、锚点、边界、分段、manifest、CSV 表头、CLI/JSON 入口）**全部确认**；
追加 A（图1/图2 与 `HEAD` **逐字节一致**，工作区比 + 重跑比两种比法）与追加 B（WebUI 摘要键数
preview 23 / 正式 32、`figure=all` 真跑三张、`traj_react_delay` 留空回落 1.0 与 CLI 一致）
**都已做且通过**。同时证伪出 **11 条缺陷**（D1~D11），最严重的是
**放大 inset 退化成 6.5 px × 723 px 的紫竖线**（`pad_z` 把 ylim 撑大约 21×，再被 `set_aspect("equal")`
二次收缩 200×）而图例仍在宣传它 —— **5 个哈希都没修好**。

**21.5 本轮判掉/修掉的东西**：
* **D5（脚注里的 markdown `**`）在产出侧修**：`workflow.py` 不再往脚注里写 `**`
  （出图侧再清洗是第二道防线，不替代产出侧）。同理 `⚠`(U+26A0) 在 Microsoft YaHei 缺字形，
  产出侧改用 `※`。
* **D9（39 指令落在命中之后）**：开机距离人为调小（`--traj-lock-m 100` ⇒ `t_beam = 60.583 s`、
  `t_react = 61.583 s`）时第一遍 **60.760 s 就命中**，第二遍的 39 腿**起于命中之后** ——
  以前**静默出一张看起来正常的图**，会被误读成"目标做了 39 仍被击落"。
  现在它是**输出量**：`anchor["react_after_pass1_hit"]`（布尔）+ 脚注另起一行明写，
  回归测试 `tests/test_traj.py::test_run_traj_flags_a_39_command_that_lands_after_the_first_pass_hit`。
* **D11（文档口径）**：`--traj-preview` **不解算**（`solver.run` **零调用**，但会调用一次
  `solver.profile` 读 blk 取 `lockDistance` ⇒"完全不碰 solver"是错的、"不解算"才对）；
  耗时实测 **不出图 0.074~0.095 s / 只出 png ≈0.75 s / 三格式 1.9~2.6 s，
  CLI 端到端 ≈3.5 s**（含解释器 + matplotlib 启动）。**早期那个"0.010 s"作废**。
* ⚠ **"10~15.5G 是脱靶带"只属于另一个想定**（固定 (β,γ)、30 s 起转 8 s）：
  在 crank→39 想定上把 `crank_g`/`beam_g` 从 8 扫到 18 G，**全部命中、脱靶量都是 10.0 m**，
  **没有脱靶带**。引用这条必须带想定。
* **D10（WebUI `figure=both` 静默不一致）**：WebUI 里 `both` 只跑图2、CLI 里是图1+图2，
  而且 `both` 不在下拉里（只能手工 POST 触达）。已改成**与 CLI 对齐**（下拉 5 个取值与服务端白名单
  逐字相同），`summarize_plane()` 补显式 `"figure": "plane"`（`figure=all` 的 `parts` 第一个
  不再是 `(None, True)`）。连带修 `tests/test_webui_bg.py:205` 的**隐式**旧断言
  （用"缺 `figure` 键"认图1 ⇒ 改成认显式值）。
* **D1~D8（出图缺陷）** 由队友 `figures-fig3` 接手（task-6）修完，复验由 `fig3-verifier` 接（task-7）：
  判据是**像素**与**图例一致性**，不是"命令退出 0"。它顺带挖出两个新缺陷：`_inset_slot` 返回**四角**
  却被当成 `inset_axes` 的 `(x0,y0,宽,高)`（框高系统性多出一个 `ay0`），以及 inset **自己**的 x 刻度
  互压（`44.144.244.3k` 一团糊）。修后实测：inset 137.5×361.3 / 137.1×361.3 / 148.8×200.6 /
  162.6×172.2 / 137.6×361.3 px（@300 dpi），ylim 跨度 879~1696 m（**8~22 倍真放大**，改前是
  "幅值为零的假放大"）；注记两两重叠 **0.0 px²**；`Glyph ... missing` **0 条**；SVG 里 `**` **0 处**；
  truncated 段实测 `TRAJ_TRUNC_LS=(0,(4,2))`；图1/图2 六件产物**逐字节与 HEAD 相同**（无泄漏）。
* **图2 脚注里的字面 markdown**（同族缺陷，Lead 顺手修）：`workflow.py` 给图2 写的"读法"那句带
  `**几乎不机动**`，matplotlib 不解析 ⇒ 图上就是星号。删星号后重出 `fig_bg_plane_default.*`；
  **用 Pillow 逐像素比过**：与 HEAD 的差异 bbox = `(75,2361)-(2647,2474)`、非零像素 0.5669%、
  全在底部脚注带，**绘图区零变化** —— 这是"只改了一行文案"的机器证据，不是"看起来对"。
* **输入阶段 3D 预览的版式**（Lead 修，`plot_traj_preview_3d`）：原来标题压在副标题上、图例压在轴标题
  上、水平轴刻度糊成一团（`35000 40000 45000…`）、高度轴两个刻度叠印。现在标题/副标题/图例/轴标题
  四者不重叠（间距按**字号行高**换算，不是拍脑袋），x/z 轴各限 4 个刻度，**高度跨度远小于水平跨度时
  只留一个刻度**并用 `labelpad` 避开轴标题；脚注口径也改成"不解算"。

**21.6 未做项 / 下一步**：
* **可交互 3D（鼠标拖动换视角）**仍是**备用方案**（`PLAN-FIG3-TRAJECTORY.md` §7），主方案不依赖它；
* **震荡的默认参数等用户给**（在给之前**默认关闭**，不自造经验值）；
  震荡到底是**竖向**还是**水平**摆动也要用户确认（现在按俯仰/竖向实现）；
* 多方位分格面板（`plot_traj_preview_3d` 已支持 `azimuths=`，外壳未暴露）；
* 出图侧的物化判据**已落地** `tests/test_traj_plot.py`（23 项：inset 像素宽高/在框内、注记两两重叠、
  `Glyph ... missing`、truncated 线型（要用 `_unscaled_dash_pattern`，`get_linestyle()` 有损）、
  图例↔artist、三格式字节复现）；`test_traj.py` + `test_webui_traj.py` + 它 = `-k traj` 71 项。

**21.7 交付**：见本轮收尾提交（`图3` 分支）。测试：`-k flightpath` 37、`-k traj` 71
（30 + 18 + 23）、`-k traj_plot` 23、`-k webui` 33、**全量 335 项**（`AGENTS.md` 已写实测值）。

产物（都进 `figures/` / `results/`，连跑两次逐字节一致）：
`fig_traj_default.{png,pdf,svg}`（sha256 `6A754C1B…` / `6ACB3DD6…` / `7102A7AC…`）、
`fig_traj_preview_default.{png,pdf,svg}`（`658135E9…` / `96B17764…` / `BEC9684E…`）、
`traj_default.json` + `traj_default_{missile,segments,target}.csv`。
⚠ **图2 也用本轮一起刷新了**（删脚注星号），所以 `fig_bg_plane_default.*` 相对 HEAD 有改动 ——
如果你之后要拿"图1/图2 与 HEAD 逐字节相同"当无泄漏证据，记得这一条已经**不再成立**（图1 仍然成立）。

**21.8 复验收口：缺陷 A（图例多挂一格实线）**

* `fig3-verifier` 在 task-7 复验了修复后的出图（结论针对 `figures.py = 8FEB7849…`）：inset 四工况
  137.45×361.28 / 137.15×361.28 / 148.82×200.64 / 146.33×97.73 px（@300 dpi）全 ≥20 且落在主轴框内、
  inset 与主轴 y 刻度的**墨迹**交集 0 px²、注记两两重叠 0 对、`Glyph ... missing` 0 条、
  SVG 里 `**` 与 `⚠` 均 0 处、数值断言与 task-5 锁值逐位相同、6 个产物两跑一致；
  并且它的测试断言被证明**真会红**（阈值变异 2 红 + 产品侧变异 1 红，红的正是线型那条）。
  唯一没过的一条：**trunc 工况图例 12/13**。
* 缺陷 A 的现象：`t_crank=28`（crank 没转完）时图例里同时有「转入crank」的**实线**把手与
  「crank 没转完（被下一条指令截断）」的虚线段，而图上唯一的 crank 段是**橙虚线** ——
  多出来的那格广告了图上不存在的图元。修法：`add_traj_header()` 给分段挂图例代理时，
  `s.truncated` 为真就 `continue`（与 `plot_traj_segments()` 按"label 首次出现"选线型保持一致）；
  截断那层意思仍由 `LEGEND_TRAJ_TRUNC` 那格（同色 + `TRAJ_TRUNC_LS`）解释。
* 这条为什么漏过原有测试：`test_every_legend_entry_has_a_visible_artist` 只比 **label**，
  而图例把手是画在**另一张画布**上的代理线 ⇒「实线 转入crank」格配上「虚线 转入crank」段照样通过。
  现在 `_snapshot` 抓 `legend_dash`（把手的真实线型，走 `_unscaled_dash_pattern`，不能用有损的
  `get_linestyle()`），该测试对分段类条目**同时比 label 与线型**。
* **变异检验**（脚本 `.tmp_test/mutate_legend_gap.py`）：把那行就地改成 `if False:` ⇒ 退出码 1、
  报错原文 `trunc：图例「转入crank」的线型是 ()，图上同名图元却是 [(4, 2)]`；
  按字节还原后 sha256 一致、复跑通过 ⇒ 新断言不是"永远为真"。
* 收口后的状态：`figures.py = 349f12a1…`（task-7 的结论针对 `8FEB7849…`，这处改动**在复验之后**，
  由上面的变异检验 + 交付队友的一次窄复验兜底）；**6 个成品图哈希一个字节未变**（默认是命中工况，
  图例本来就有实线那格），全量仍 **335 项**。

**22. 早期图归档到垃圾站（2026-10-01）**

* 用户要求"早期图打包到单独的垃圾站避免干扰"：把 `figures/` 里 **23 个重建前（最后一个提交都在
  2026-09-25）的图**整体 `git mv` 到 `archive/figures-legacy/`。`figures/` 现在只剩 **12 个**成品：
  图1 `fig_isotime_plane_default.*`、图2 `fig_bg_plane_default.*`、图3 `fig_traj_default.*` 与
  `fig_traj_preview_default.*`（各 png/pdf/svg）。
* 动手**之前**先查了两件事：① 这些图出自**已删除**的 `pro`/`flash` 引擎与已删脚本
  （`scripts/pipeline.py`、`workflow.py`、`workflow_web.py`、`make_missile_bc_overlay.py`），
  **没有任何脚本能把它们重出来**；② `tests/` 里**零引用**这些文件名，也没有"`figures/` 目录里
  应当有哪些文件"的断言（只有 `figures` **模块**的用法）—— 所以移动不会让任何测试变红（全量 335 仍全绿）。
* 归档目录里有 `README.md`：分组清单、为什么重不出来、`git mv` 恢复与 `git rm -r` 彻底删除的命令。
  用 `git mv` 而不是删除，历史可追溯（`git log --follow`、`git show 28f7c7c:figures/…`）。
* **没动**的东西：`results/missile_shot_crossplot.json`、`results/workflow_clitest.json`、
  `results/workflow_demo.json` 这些旧 manifest 里仍写着**移动前**的 `figures/...` 路径
  （例如 crossplot 12 处、clitest/demo 各 8 处）—— 它们同样是重建前的历史记录，用户本轮只要求收拾早期图。
* 文档同步：`AGENTS.md` 的仓库结构段现在写明 `figures/` 只剩三张图的成品、早期图在
  `archive/figures-legacy/`（非交付物）。
### 23. 图1/图2 出图口径：点径统一 + 基准弹涂绿（2026-10-01）

用户四句原话（按序）：① "图2红点大小和文字大小不一致的问题修一下"；② "然后用红色的反色绿色给选中的基准弹"；
③ "图1也应用绿色"；④ "绿色标记之后就不需要外面的环了,去掉"。

#### 23.1 先量再改：不一致的根在图2 按 ΔV 缩放气泡
| | 图1 | 图2（改前） |
| --- | --- | --- |
| 点直径 | **统一 9.44 pt**（`POINT_SIZE = 70`） | **9.44~24.46 pt**（面积 70~470 ∝ 理想 ΔV，`BG_BUBBLE`） |
| 标签字号 | 9.5 pt（`LBL_FONTSIZE`） | 9.5 pt（**两图本来就相同**） |
| 基准弹标记 | 空心环面积 `POINT_SIZE*4.2` ⇒ 直径 19.34 pt（恒为点的 2.05 倍） | 环**固定** 681.5 pt² ⇒ 直径 29.46 pt，罩在 PL-12 自己 17.14 pt 的气泡上（比例 1.72，且每型不同） |

⇒ 图1 的"点 9.44 pt / 字高 9.5 pt"是协调的；图2 最大点到 24.46 pt 而字不动，就是用户看到的"不一致"。
口径由用户三选一拍了"**统一成图1 的点大小**"（三选一里的推荐项；另两项是"只收窄跨度"与"字号跟着点缩放"）。

#### 23.2 落地的改动
* `figures.BASE_COLOR = "#388E3C"`（Material Green 700，与 `POINT_COLOR = "#D32F2F"` Red 700 同明度同族）
  = "红的反色绿"。图1 `plot_points(highlight=<key>)` 与图2 `_bg_bubbles()` **共用**这一个常量。
* 图1：`plot_points()` 新增 `highlight` 参数（按 `p.key` 命中即涂绿，其余红）；`plot_plane()` 传
  `str(getattr(highlight, "key", "") or "")`。
* 图2：`_bg_bubbles()` 的 `s=sizes` 改成 `s=POINT_SIZE`（不再按 ΔV 缩放），颜色按 key 逐点给。
* **空心环整体删除**：删 `figures.mark_highlight()` 函数（图1 的调用点一并删）；删图2 那段
  `s=BG_BUBBLE[1]*1.45` 的环。图例里的"基准弹"条目从空心环改成**绿色实心点**（与图上一致）。
* 删 `BG_BUBBLE` / `LEGEND_BG_BUBBLE`，新增 `LEGEND_BG_POINTS = "弹池 {n} 型"`；
  `add_bg_header()` 新增 `n_points` 参数（图例报真实池规模，不再写死 11）。
* **点与标签同色**（用户 2026-10-01 追加"标签也绿"，见 §23.6）：选中态的点、它自己的标签文字、
  以及图例里那一条的文字都涂 `BASE_COLOR`；其余弹名仍是 `LBL_COLOR`（红字），字号一个都没动。
  颜色规则收敛成一条 `_pick_color(key, highlight, normal)`，图1/图2 共用。

#### 23.3 顺带堵掉一个"点径统一之后才露头"的不可复现（重要）
点径一统一，matplotlib 的 SVG 后端就把散点标记折叠成**一条共享 `<defs>` 路径**，id 是 `_make_id()`
造的 `C0_0_<hash>`；而 `_make_id()` 的盐是 `rcParams['svg.hashsalt']`，**默认 `uuid4()`**
（`backend_svg.py:495-502`）—— 实测**同一个进程里连跑两次 id 也不同**。`normalize_svg_ids()` 的旧正则
（"字母 + ≥5 位十六进制"）匹配不到中间的 `_`，于是 `tests/test_figures_bg.py` 的字节复现用例红字
`.svg 不可复现`。图1 一直没暴露，是因为它没有共享标记路径。

修法两层：① `figures.SVG_HASH_SALT = "missile-sim"`，在 `setup_style()` 里钉给 `svg.hashsalt`；
② `normalize_svg_ids()` 的正则加上"可选 `_十六进制` 段"。
影响面实测（在一份**未归一化**的 SVG 上对比新旧正则）：图2 **只多命中 1 个**（`C0_0_…`），
`figure_1` / `DejaVuSans-*` / `MicrosoftYaHei-*` 等 335 种稳定 id 一律不碰。

#### 23.4 产物、测试与自检
* 重出：`figures/fig_bg_plane_default.{png,pdf,svg}` + `figures/fig_isotime_plane_default.{png,pdf,svg}`
  （图1 的绿点与图例、图2 的点径/颜色/图例）。**图3 三格式一个字节都没动**（`git status --porcelain` 为证），
  说明钉盐值 + 新正则对没受影响的图是零影响。
* 图1 PNG 像素对比（Pillow）：差异 5862 px（0.0710%），全部落在坐标区（红点抗锯齿）+ 图例；
  尺寸不变 3542×2332。SVG 差异 +36/−30 行，其中 `#388e3c` 出现 2 处（图上的点 + 图例条目），
  `C0_0_` 残留 0（已被归一化）。
* 新增 2 项测试，判据都落在 **artist** 上（不看像素）：
  `test_figure_labels.py::test_baseline_point_is_green_and_the_hollow_ring_is_gone`
  （`len(ax.collections) == 1` ⇒ 环确实没了；`to_rgba` 逐点比色；不给 `highlight` 时全红）、
  `test_figures_bg.py::test_bg_points_are_uniform_and_the_baseline_is_green`
  （尺寸集合 `== {POINT_SIZE}`、恰好一处绿、`ax.collections` 只有 1 个）。
  `test_figures_bg.py` 里原断言 `"气泡大小" in svg` 改成 `"弹池 11 型" in svg` + `"气泡大小" not in svg`。
* 全量自检 **337 / 0 / 337**（261.5 s；比上一轮多这 2 项）。

#### 23.5 遗留
* 图1 manifest 仍缺 `figure` 键（图2/图3 有）—— 不影响复现，纯粹键不齐。
* `-k traj_plot` 的"crank 没转完"条目只比线型不比颜色（非阻塞）。
* 副标题里那句"基准弹 PL-12"仍是整行深灰文本（没拆成多色）—— 它是题头，不是弹的标签。
#### 23.6 追改：标签也绿（2026-10-01，用户追加）

用户第五句："标签也绿"。落地：

* 新增 `figures._pick_color(key, highlight, normal)` —— **颜色规则只有一条**：命中基准弹的 key 就
  `BASE_COLOR`，否则用常规色。四处调用：图1 的点/标签、图2 的点/标签。
* 新增 `figures._green_legend_text(leg, highlight)` —— 图例里"基准弹"那一条的**文字**也涂绿
  （`add_header()` / `add_bg_header()` 各调一次，按 `t.get_text() == highlight` 命中）。
* 产物：图1/图2 的 SVGs 里 `#388e3c` 各出现 **4 次** = 图上的点 + 它的标签文字 + 图例的点 + 图例的文字；
  **图3 三格式仍然一个字节都没动**（`git status --porcelain` 为证）。
* 测试：新增 2 项（`test_figure_labels.py::test_legend_text_of_the_baseline_is_green_too`、
  `test_figures_bg.py::test_legend_text_of_the_baseline_is_green_too`），并把原有两项扩展成"点与标签
  逐点比色"（基准弹那一个必须绿，其余必须是 `POINT_COLOR` / `LBL_COLOR`；不给 highlight 时全不算绿）。
  全量自检 **339 / 0 / 339**。
* 一处 nudge：改 `add_header()` 图例那段时手滑删掉过一个换行（`if extra:` 与下一行粘在一起），
  `python -c "import missile_sim.figures"` 当场报错、已修回 —— 这也说明**改完立刻 import 一次**值得。

## 24. 开源化准备与合规审计（2026-10-01，分支 `opensource`，worktree `E:\导弹包线图-oss`）

**用户拍板**：公开代码，但**排除 `vendor/` 与游戏数据**（README 说明需自备内核）。
完整交付见 **`docs/OPENSOURCE-READINESS.md`**（结论先行 / 审计表 / 实测证据 / 12 条决策清单）。

### 24.1 合规审计（逐项实测，全部 `try/finally` 复原，未提交任何删除）
* **最高风险 = `vendor/wt-missile/` 的**游戏数据**：`wt_missile.py` 已于 2026-10-01 **归本项目作者**（随仓公开、由本仓库 LICENSE 覆盖），要排除的只有下面这一项
  + `inputs/resources/2.59.0.28/` 的 **168 份 War Thunder `.blk`**（Gaijin）。
  **移出即全局崩**：`-k pool_mapping` 17→8、`-k solver_api` 17→4、`-k figures_repro` 7→**0**；
  只留源码、只删 `inputs/` 一样崩（17→8 / 17→5 / 7→0）—— 内核**逐文件 SHA-256 校验**游戏数据。
* 全量自检在内核缺席时：**189 通过 / 150 失败 / 339**（3.1 s）。
* **完全不需要内核的 50 项**（可进托管 CI）：`-k flightpath` 37、`-k form_dirty` 12、`-k printed_text` 1。
* **移出后 0 项变红**的四项：`results/reference_fig.png`（用户提供的第三方参考图，权利不明）、
  `archive/figures-legacy/**`（23 图 + README，不可复现）、`results/runs/full_pro/**`（2.6 MB，旧 `pro` 架构）、
  `results/pro_cache.json`（1.1 MB，同族）、`scripts/**`（13 个 `E:\WT` 工具）。
  `git grep` 取证：`src/` 与 `tests/` 对它们**零引用**（唯一命中 `test_figures_bg.py:69` 是函数名里的
  "reference figure"，假命中）。
* **密钥扫描 0 命中**；真正要清的是**绝对路径**：`results/runs/full_pro/cases.json` 里 1824 行
  `E:\WT\wt-missile-backend-runtime-1.0.1`、3 个 `native_compare*.json` 里的 `C:\Users\MK\AppData\...`、
  `VENDOR.md:7` 的 `D:\Download\...`（只留文件名）。

### 24.2 历史取证（`.gitignore` 管不住历史）
* vendor 只在 **1 个提交**（`dc960b8`），但那 1 个提交在**全部 11 个分支的共同祖先链**上。
* 历史 1213 个对象 / **28.19 MB**；路径含 `vendor/` 的 **103 个对象 / 0.38 MB（未压缩 1.75 MB）**，
  其 `.blk` 唯一 blob **93 个**（168 个文件里 75 份逐字节重复）→ **体积小 ≠ 不侵权**。
* ⚠ **本仓库是三个 worktree 共享同一个对象库**（`E:\导弹包线图` + `-3d` + `-oss`，
  `git-common-dir` = `E:/导弹包线图/.git`）⇒ **绝不能在这里重写历史**，会打断 Lead 与 3d 队友；
  路线 B 必须**先 clone 再重写**。

### 24.3 两条落地路线（都本机真跑过）
* **路线 A（推荐）：干净导出 + 单次初始提交。** `git archive HEAD` → 解压 → 删排除集 → `git init` →
  一次提交。实测：提交数 **1**、跟踪文件 **144**、工作树 **6.54 MB**、`.git` **3.79 MiB**、
  `vendor` 只剩 `VENDOR.md`、`.blk` **0 条**、CI 子集 37/12/1 全绿。
* **路线 B：clone 后 `filter-branch` 重写。** ⚠ **第一版失败**：只做
  `reflog expire + gc --prune=now` 而**没删 `refs/original/*`** —— 历史里仍有 **104 个 vendor 对象 /
  93 个 `.blk`**、`.git` 只从 28.45 → 22.14 MB，**看着像重写了，其实一个对象都没删**。
  **补上 `git update-ref -d refs/original/refs/heads/opensource` 后**：`.git` 28.45 → **21.49 MB**、
  历史 `.blk` **0 条**、vendor 只剩 2 条（树 + `VENDOR.md`）、提交数仍 **79**（哈希全变）。
* 另一条实测口径：`git clone <worktree>` **只带当前分支**（`refs/heads/opensource`），
  其余 10 个分支只在 `refs/remotes/origin/*` 里 —— 所以**别用 `--mirror` 推送**，
  否则另外 10 个分支的 vendor 历史照样出去。

### 24.4 本次落库的文件
`docs/OPENSOURCE-READINESS.md`（主交付）、`CONTRIBUTING.md`、`pyproject.toml`
（`>=3.12,<3.15` / `numpy>=2.5.2,<3` / `matplotlib>=3.11,<4`；**刻意不写 license 字段**）、
`vendor/README.md`（**公开**：自备内核的落位与 SHA-256 校验）、`.github/workflows/ci.yml`（草稿）、
`.gitignore`（删掉 `!results/runs/full_pro/` 白名单 + 加"开源排除集"段）、`LICENSE`（**占位，不是许可证**）、
`README.md`（标题后加"本仓库不含内核"提示 + 文末新增 §9 免责声明 / 数据来源 / 不含哪些东西）。
**未提交任何删除** —— 所有"建议移出"只在文档里给方案。

### 24.5 待用户拍板（阻塞公开）
许可类型（**推荐 MIT**：本项目价值在文档与可复现产物，且 MIT 覆盖整仓（外壳 + 随仓内核）最干净；
不推荐 GPL-3.0）／ 历史走 A 还是 B ／ 是否先私有 ／ `reference_fig.png` 与旧架构遗留是否移出。


## 2026-10-01 · 三张图 3D 化可行性（分支 `3d-viz` / worktree `E:\导弹包线图-3d`，基线 `73eb2bc`）

**用户拍板**：图3 **真 3D** + WebUI 里**可交互旋转（离线 WebGL）**；图1/图2 **不 3D 化**。
完整报告见 `docs/FIG3D-FEASIBILITY.md`，可重跑证据见 `spikes/fig3d/`，smoke 用
`python tests\run_tests.py -k fig3d`（11 项，约 1 s，**不跑求解器**）。

### 结论（哪张图值得 3D）

* **图3 值得，而且是唯一值得的**：它的第三维是**真实空间高度**（本工况弹从 10000 m 爬到
  12847 m），俯视图把这一维**完全压掉**；`v03`（三维+地面投影）比 2D 对照只多 **0.5 s / +141 kB PNG**。
* **图1 / 图2 不值得**：第三维是 `t_hit`，**等时线 + 颜色条已经完整表达**它。实测图1 3D 曲面
  527 kB vs 2D 209 kB（+152%），信息量没变；图2 更差 —— β≈2500~3100 与 γ≈0~180 **差 1~2 个量级**，
  真实跨度做 `box_aspect` 后 γ 被压成一条线，不做就几何失真。
* **plotly 否决**：能装（有网），但包 **56.12 MB**、`plotly.min.js` **4 815 814 B（4.8 MB）**，
  且 7.1.0 的 `graph_objects` 顶层 `import narwhals.stable.v1` ⇒ `--no-deps` 装完当场 ImportError。
  与"免安装分发（134.4 MB 解压 / 54.8 MB zip）+ 尽量不引新依赖"两条约束同时冲突。

### 实测（本机 Python 3.14.7 / matplotlib 3.11.1 / numpy 2.5.2 / Node 24 / Edge）

* **mplot3d 三格式字节可复现：13/13 变体全绿** —— 同进程连出两次、**跨进程各出一次**
  （`PYTHONHASHSEED` 一个随机一个 `1`、间隔 1.2 s、输出目录不同）逐字节一致。
  ⚠ 这条**推翻了"mplot3d 的 z 排序容易不稳"的先验担忧**：画家算法的 `zsort` 深度是**纯浮点函数**，
  真正随机的只有 matplotlib 的 SVG id 盐 `svg.hashsalt`，而它**已被 `figures.setup_style()` 钉死**。
  但要有条件地引用：只在"图元不交叠/不相切"的场景成立。
* **最坏变体是"逐点着色"**：`scatter` 按时间着色 3300 点 ⇒ PDF **783 kB** / SVG **690 kB**，
  是 2D 对照的 **22 倍**。**要做 3D 就用分段线，别用逐点 scatter。**
* **现有 `plot_traj_preview_3d` 已具备可复现性**：`v13` 两方位角 160 dpi ⇒ 272.7 kB PNG /
  2.80 s，与仓库里已交付的 `figures/fig_traj_preview_default.png`（245 810 B）同量级。
* **手写 WebGL2 交互查看器（零第三方 JS）**：模板 **17 662 B**（JS 346 行）、单文件离线版
  **44 418 B**、`slim` 数据 **30 421 B**（320 点；`full` 319 906 B）；顶点装配 **1.055 ms/场**、
  每帧矩阵 **1.280 µs**、GPU 缓冲 47.9 kB。**无头 Edge + SwiftShader 实测渲染出正确画面**
  （`spikes/fig3d/out/c/shot.png`）。`file://` 单文件版**零请求**、零 CDN。
* ⚠ **帧率没量到**：无头 `--virtual-time-budget` 下 `requestAnimationFrame` 走虚拟时钟，
  量出来是假数字 —— 所以文档里**不给帧率**，只给"渲染成功"+CPU 量测。

### 落地口径（真做要改什么）

* **静态 3D**：`figures.py` 新增 `plot_traj_3d()`（复用 `_box_aspect`/`TRAJ_COLORS`/`save_formats`）+
  `workflow.TrajRequest.view` + `cli --traj-view` + `webui_static` 表单开关 + **新文件**
  `tests/test_fig3d_plot.py`（3D 专用物化判据），≈ **2~3 人日**。
* **交互视图**：`webui_static/viewer3d.{html,js}`（把 spike 的查看器拆开）+ `GET /api/traj/<tag>.json`
  （形状见文档 §3.3）+ 唯一的坐标口径出口 `traj_to_viewer_payload()` + 新
  `tests/test_webui_viewer3d.py`（含"JS 里不许出现 `http(s)://`"这条离线判据），≈ **2.5~3 人日**。
* 现有 8 项物化判据 / `-k figures_repro` / `-k printed_text` / `make_dist.py` **都不需要改**；
  3D 的注记可读性要**新增**一组 3D 判据（现有 23 项全是 2D 像素几何，管不到 3D 遮挡）。

### 本阶段的边界

只新增 `docs/FIG3D-FEASIBILITY.md`、`spikes/fig3d/**`、`tests/test_fig3d_spike.py`；
**没有**改动 `src/**`、`figures/**`、`results/**`、`tests/test_traj*.py`、`tests/test_webui*.py`。
入库产物 **0.52 MB**（其余 117 个可重建文件由 `spikes/fig3d/clean_out.py` 清掉）。

## 3D 可行性补遗：拖动"跟手" + 亮色 chrome（2026-10-01，`3d-viz` 分支）

用户在侦察阶段追加了**两条硬要求**（"优先级高于好看"），已并入同一份
`docs/FIG3D-FEASIBILITY.md`（**没有**为此另开分支或提交）：

1. **水平拖动必须跟手**（抓住物体转），点名的反例是 jari-aerospace 那种"拖右而对象左走"的镜像手感。
2. **视图 chrome 走亮色**（WebUI 已是近白底 `#fff`/`#f7f8f9`、深灰字 `#1f2933`、1 px 描边 `#d8dce1`）；
   viewer 不许自带深色外壳，嵌入态背景透明交给宿主。

### 结论与实测（本机 Node 24 复算 + 无头 Edge 交叉印证）

* 跟手的号是 **`cam.az += dx·AZ_PER_PX`**（`AZ_PER_PX = EL_PER_PX = 0.008 rad/px`，
  `EL_LIMIT = 1.45 rad` 夹极点）。拖 `Δx = +200 px` 时**物体正对观察者的近侧表面**同向走
  **+105.3 px**；把符号写反（旧实现）就是 **−105.3 px** —— 那就是镜像。
  真浏览器口径（`?dragtest=200`，canvas 1254×707）给 +93.1 px，同向同结论。
* **判据只能落在"近侧表面"上**（`center + dir·0.2R`，投影恰在视野中心）。第一版拿
  "发射点/命中点/最高点"当见证，得到 `horizontal_ok=1/3`，差点把正确的实现改坏 ——
  原因是环绕相机绕 `center` 的**竖直轴**转，离轴远的特征位移方向会反向
  （相机在 39 km 外，轨道中心**后方**的点仍在相机前方、仍能投出来，只是 `u/w` 换了号）。
  实测：发射点 `dx@+20px = −57.2`、命中点 `−26.0`，而近侧表面 `+19.1`。
  → 这条已写进 `tests/test_fig3d_spike.py`（`test_drag_follows_the_cursor` /
  `test_drag_sign_is_not_mirrored`），**符号被改反就变红**。
* "要反向就改一个符号"是**真的**：方位角只有 3 处赋值（拖动/自动旋转/复位），
  拖动那处就是 `applyDrag()` 里的一行，用例会数出正好 3 处。
* 亮色化只动 chrome，**不动数据配色**（`figures.TRAJ_COLORS` 原色保留，浅色在近白底上不可辨）。
  命中点必须从白改成近黑 `[0.09,0.11,0.14]`，否则白底上直接消失。

### 顺手修掉的两个真 bug（"不报错、只是难看"那一类）

1. `[THEME.x]` 把颜色**多包了一层数组** → `Float32Array` 收到数组变 `NaN` → 所有节点渲染成**黑球**。
2. 点精灵尺寸多乘了一个 `radius` → **每个点都被 clamp 到 32 px**，亮底上糊成一排黑圆。
   正确口径 `px = d_m·(H/2)/(depth·tan(fovy/2))`，uniform 只给 `(H/2)/tan(fovy/2)`，
   点尺寸参数单位=**米**。

这两条都只靠"真浏览器截图"才看得出来（Node 复算与 Python 测试全绿）——再次印证 AGENTS.md
"前端的**行为/观感**在这套测试里跑不起来"那条缺口。另外顺手修了 `坐标轴` 按钮
（之前是死开关，且三轴 origin 画在相机背后、屏幕上根本看不见）。

### ⚠ 操作事故与教训（本会话真中过，已清理）

用 `[System.IO.File]::WriteAllText("docs\...")` 这种**相对路径**的 .NET 调用时，
pwsh 的 `cd` **不会**同步 .NET 的 `CurrentDirectory`，结果在
`E:\导弹包线图\docs\FIG3D-FEASIBILITY.md` 建了一个 3 字节垃圾文件（主工作树 `webui` 分支）。
确认它 `git status` 是 `??`、且全历史无此路径后**已删除**，主工作树现已干净。
→ 教训：脚本里访问文件**一律用绝对路径**；`[System.IO.File]` / `[math]::` 这类 .NET 调用尤其。

### 落地工作量（已把这两条算进去）

* 方案 A（图3 静态 mplot3d）：**≈ 2~3 人日**（不变 —— 拖动与配色不属于静态图）。
* 方案 B（WebUI 内嵌手写 WebGL）：**≈ 3.3~3.9 人日**（原 2.5~3，新增
  拖动方向+默认视角 0.3 d、自检一并搬运 0.3 d、亮色 CSS+透明底 0.4 d）。
* `spikes/fig3d/` 入库产物 ≈ **1.3 MB**（查看器模板 28 629 B / 单文件版 55 385 B /
  亮色截图 47 700 B）；`-k fig3d` **16 项 0.9 s** 全绿。


### 24. WebUI 拆分：内嵌 PAGE → 静态资源（2026-10-01，`webui` 分支）

**用户拍板（本轮开头定案）**：三条线并行 —— (1) `webui` 分支**专注 WebUI**（主线）；(2) `3d-viz` 分支
探究图3 真 3D + 交互（允许子代理/团队）；(3) `opensource` 分支做开源前准备。
范围决策：**3D = 只做图3 的真 3D + WebUI 里离线 WebGL 交互**（图1/图2 不 3D 化）；
**开源 = 公开代码但排除 `vendor/` 与游戏数据**；WebUI 优先级 = **先拆静态资源 → 输入体验 → 结果展示**。

**分支拓扑**：`图3`(HEAD `73eb2bc`) → 新出 `webui`（`E:\导弹包线图`）、`3d-viz`（`E:\导弹包线图-3d`）、
`opensource`（`E:\导弹包线图-oss`），三个工作树各自独立，互不影响；**没有合并且没有推远端**。

**做的事**：`webui.py` 里那个 440 行的 `PAGE` raw string 拆成
`src/missile_sim/webui_static/{index.html,app.css,app.js}`：
* `index.html` 保留服务端占位符（`__SOLVER__` / `__FIELDROWS__` …）**并内联 boot 数据**
  （`var DEFAULTS = …, PRESETS = …, META = …;`）⇒ 前端不用多打一次请求，首屏即完整；
  `app.css` / `app.js` 是**纯静态**的（`app.js` 里一个占位符都没有）；
* 新增路由 `GET /static/<name>`，白名单 `WEB_STATIC_ASSETS = {app.css, app.js}`（fail-closed）；
  `read_page_file()` 只负责"按名字读"（basename 化挡穿越 + 只认 `.html/.css/.js`），
  **"读得到"与"发得出去"分两层判** —— `index.html` 故意不在白名单里（它带着没渲染的占位符）。
* `render_page()` 末尾加 `TOKEN_RE` 兜底：渲染完还剩 `__XXX__` 就**当场 500**，不让页面静默残缺。

**证据（这一轮唯一的强判据）**：拆前先把 `render_page()` 的产物存成基准，拆后按"两处替换"重建期望页面，
**逐字节一致 ✓**。数字：响应体 **36350 → 15507 字节**；`webui.py` **2203 → 1780 行**；
`app.css` 2626 B、`app.js` 15678 B、`index.html` 3162 B；全量自检 **345 / 0 / 345**（175.3 s，339 → +6）。

**顺带抓到的真 bug**：`index.html` 里有一行**手写**的用户可见提示写着 `**不解算**` ——
浏览器上原样显示星号（D5 那一族的漏网：`-k printed_text` 只扫 Python 侧的字符串
（`Field.hint` / CLI help），页面里手写的提示没人兜）。已修，并补页面侧判据
`test_webui_page_shows_no_markdown_stars`（渲染出的 HTML 里 `**` 必须为 0；`app.js` 的 `//` 注释豁免）。

**两个必须记住的连带**：
1. **测试契约换了新的"更强判据"**：`test_form_dirty.py::test_front_end_reports_dirty_fields` 原来是
   `inspect.getsource(webui)` 找 `DIRTY.add`，现在扫 `webui.read_page_file("app.js")` ——
   也就是**浏览器真正收到的那份 JS**（改错文件、放错目录都会被抓住）。
   `test_webui_index_200` 里"前端轮询 `/progress/`"、`test_webui_traj.py` 里
   `r.figure === "both"` 那两条同理（JS 搬走了，就得扫 app.js）。
2. **`read_page_file` 的白名单一开始把 `render_page` 自己也挡了**（它要读 `index.html`）——
   这正是"能读 ≠ 能发"的教训：白名单要判在**路由那一层**，不要判在读取函数里。

**小坑两枚**（都已修）：测试运行器的 `pytest.raises` **不吃异常元组**（`(ValueError, FileNotFoundError)`
会 `AttributeError: 'tuple' object has no attribute '__name__'`）；boot 数据行里只有 `DEFAULTS` 带 `var`
（`var DEFAULTS = X, PRESETS = Y, META = Z;`），断言别写成 `var PRESETS`。

**下一步**：WebUI 主线还剩用户点的两项 —— **输入体验**（字段分组/校验反馈/预置想定的可用性）与
**结果展示增强**；两条并行线（`3d-viz` / `opensource`）的结论回来后再合并决策。

### 25. WebUI 第 2 刀：输入体验 + 亮色主题 + 3D 拖动方向（2026-10-01，`webui` 分支）

**用户这一轮的三条要求**（原话）：
1. 在 `webui` 分支专注 WebUI 修改；
2. **背景改成亮色**，参考 https://jari-aerospace.top/ ；
3. 那家"3D 视图的左右拖动旋转方向反直觉了，我们改一下"（= 我们的要做成跟手的）。

#### 25.1 失败响应按字段归位（`field_errors`）

- 现状问题：`/api/single` / `/api/submit` 的 400 只给 `errors: ["…"]`（纯字符串），前端只知道"有个错"，
  不知道该给哪个输入框标红。用户看到的是"消息条里一句话"，得自己对号入座。
- 做法：**新增**（不改旧键）`field_errors: {字段名: [消息, …]}`，`errors` 原样保留。
  `webui.field_errors()` 做归位：**先认 label**（长 label 优先），认不出**再认字段名**且必须**词边界**；
  7 处失败响应统一走 `fail_payload()`，`_fail()` 也改用它。
- 规则放在**服务端**：只写一份、Python 侧可测；前端只按返回的键上色（`markFieldErrors`：
  红框 + 框下红字 + 滚到第一个出错的框并 `focus()`）。

**⚠ 两个坑（都踩了，第二个是真教训）**：
1. **`re.S` 事故**：我用 `\{"ok": False, "errors": (\[.*?\])\}, 400` + `re.S` 批量改那批返回值，
   `.` 跨行 ⇒ 惰性匹配从更早的一条 `, 500` 响应一路吞到后面的 `, 400`，**把两个 500 分支连根删掉**
   （当场 `SyntaxError`，好在是编译期就炸）。改成 `\[^\]*\]`（不可能跨过内部列表的 `]`）+ 命中数断言，
   `git checkout --` 回滚重打。**教训：多行正则替换要么禁 `re.S`，要么先把候选匹配打印出来看。**
2. **别拿自己编的样例消息写规则**：我编的消息是 `载机初始高度 必须是数字…`（名字在**开头**），
   于是规则写成"label 命中 **或** `text.startswith(name)`"。Python 侧测试**全绿**（用的就是我编的样例）。
   真浏览器一跑：消息条有字、**红框不出现** —— 真消息是
   `想定解析失败：range_m 需要数字，收到 'abc'`（字段名在**句子中间**，走的是 `Scene` 解析那条路，
   不是表单层的 `_num_of` 那条路）。修成"label 优先 → 否则名字**词边界**出现在任意位置"。
   顺带发现同族坑：`alt_m` 是 `target_alt_m` 的后缀 ⇒ 必须 `(?<![0-9A-Za-z_])name(?![0-9A-Za-z_])`，
   否则敌机高度的错会算到载机高度头上（**归错字段比不归更糟**：会让人去改一个没问题的框）。
   两条都写进了判据（真消息 + 词边界），见 `tests/test_webui.py`。

#### 25.2 记住上次手改的输入

- `localStorage` 键 `missile-sim:form`，存 `collect()` 的整份表单（含 `_dirty` = 手改字段清单）。
  加载时 `restoreLocal()` **只回填手改过的字段**，并照存下来的 `_dirty` 重新标 dirty
  （程序性赋值不算手改 ⇒ 必须补标，否则恢复出来的值会被后端当成预置）；全是默认值就不打扰。
  按钮「忘记上次输入」（`#forget`）清掉记忆。语义与后端一致：手改 = 覆盖预置。

#### 25.3 亮色主题

- 用户定的产品要求，实现就是 `app.css` 顶部那 6+4 个变量：`--bg:#f5f6f8` / `--card:#ffffff` /
  `--field:#ffffff` / `--line:#d8dce1` / `--fg:#1f2933` / `--dim:#5b6672` / `--accent:#1f6feb` …
- ⚠ **`color-scheme:light` 不能漏**：它决定**表单控件与滚动条**的配色。只刷背景的话，
  `<select>` 下拉和滚动条还是深色（难看又难查）。判据 `test_webui_theme_is_light` 钉住它，
  并且明确断言旧深色底 `#0f1419` **不该还在** CSS 里（主题是产品决定，不能被悄悄改回去）。
- 参考站（`jari-aerospace.top`）实测是**近白底 + 深灰字 + 1px 浅灰描边**的工程工具风，
  几乎没有强调色；我们保留了一个蓝色 accent 给主按钮/焦点，其余照白底走。
  （该站 `web_fetch` 被拦 —— 域名解析到非公网地址；改用浏览器打开看的。）

#### 25.4 3D 拖动方向（用户点名要改的）

- 参考站那家的 3D 视图"左右拖动旋转方向反直觉" ⇒ 我们的**必须跟手**：光标下的点跟着光标走
  （水平拖右 ⇒ 物体右转；垂直拖下 ⇒ 上缘向观察者倾倒）。已作为**硬需求**发给 3D 线
  （`fig3d-scout`，`3d-viz` 分支）：要求在 spike 里给可复现自检（拖动 Δx=+200 px ⇒
  某个可识别特征在**屏幕坐标**里也向 +x 移动），把数值写进 `docs/FIG3D-FEASIBILITY.md`，
  并写清"要反向就改哪一个符号"。另外 3D 的 chrome 也要跟亮色（背景浅色/透明，轨迹沿用现有配色）。

#### 25.5 实测与证据（2026-10-01）

- `-k webui` **42 / 0 / 42**（39 → +3）。全量自检见本轮提交信息。
- **真浏览器实测**（`browser-skill` + 本机 Edge，`python -m missile_sim.webui --port 8799`）：
  1. 填入非法值 `abc` 点「单工况试算」→ `/api/single` 返回 **400**（console 无 JS 异常），
     截图里**发射距离那个框是红框**，框下红字 `想定解析失败：range_m 需要数字，收到 'abc'` ✓；
  2. **新开一个标签页**（无该页表单状态、同源共享 localStorage）打开首页 ⇒ 发射距离仍是 `abc`
     ⇒ 证明是 `localStorage` 生效，不是浏览器自带的表单恢复 ✓；
  3. 亮色主题在同一张截图里验到（白底卡片 + 蓝主按钮 + 白输入框）✓。
- ⚠ `browser-skill` 的操作坑：`bsk fill --value -1000` 会被底层 CLI 当成参数
  （`unexpected argument '-1'`）⇒ 用不以 `-` 开头的非法值（`abc`）绕开；`browser_inspect html`
  的 `target` 选择器不生效（返回整个文档），**DOM 级证据要靠 `observe` 的可访问性树或用 `ref`**。
- ⚠ `bsk` 守护进程在本机**不能由客户端自动拉起**（Job Object 限制）—— 先用后台任务跑
  `bsk daemon start --foreground`，再用 `browser_session` 开会话（并显式给 `browser` 实例 id）。

#### 25.6 下一步

- WebUI 第 3 项「结果展示增强」（用户排的优先级第 3）：等图、结果表、多任务面板还没动。
- 3D 线在 `3d-viz` 分支跑（静态 mplot3d 字节可复现 + 离线 WebGL 查看器 + 跟手拖动）；
  开源线在 `opensource` 分支已备好文档与必备文件，**等用户拍板**：vendor 处置 / 历史走 A(干净单提交) 还是 B(重写) /
  是否先私有 / 许可类型（推荐 MIT）。

### 26. 参考站 StatShark 实测 + 3D 线交付复核（2026-10-01）

#### 26.1 StatShark（用户推荐的第二个参考站）

用户原话："前端还可以参考 statshark，这是一个优良示范"。**没靠印象，实地拆了**：

* **`web_fetch` 拿不到它**（"resolves to a non-public IP"，与 `jari-aerospace.top` 同病），
  但**本机 pwsh 直连可以**：`Invoke-WebRequest https://statshark.net/` → 200 / 72 520 B，
  样式表 `styles-2SGSLABJ.css` **213 174 B**。抓到的 CSS 存在 `.tmp_test/statshark.css`（已 gitignore）。
* **技术指纹**：Angular Material（`:root` 里 `--mat-*` 变量 **2769** 条）、Roboto + Material Icons +
  Font Awesome、**Plotly** 画图（DOM 里 `plotly-logomark`）、Cloudflare、Vite 风格 `chunk-*.js` 分包、
  自建 API（`/api/missiles/versions` ⇒ 它也把数据层 API 化了，和 `docs/SOLVER-API.md` 同思路）。
* **主色 = Angular Material 默认主题**：`#3f51b5`（indigo）+ `#ff4081`（pink A200）。
  高频色里 `#f44336` / `#6ab0de` / `#007bff` 是图表与库色，`#fafafa` / `#303030` 是亮/暗面。
  ⇒ **这个"优良示范"自己并没有花哨配色**，克制才是它好看的原因（印证我们亮色定案的方向）。
* **圆角主要 4~5 px**、阴影走 Material elevation、字号由 Material token 给（label 16/24、tooltip 12）。
* **它的"导弹计算器"页和我们是同一领域**：左窄**可折叠**参数栏（`chevron_left`）+ 右宽 Plotly 图；
  表单 label 在上、值大一号、浅填充 + 底边线；**预置工况是按钮网格**（短程红外 / 远程主雷达 /
  机动性 / 自定义预设 —— 实测点"短程（红外）"会把 `发射高度` 3000 → 200）；
  `图表设置` 面板给 `过滤 Y 轴元素` / `动画速度` / `显示飞行标签` / `标签元素`；
  整站 i18n（实测中文）；页脚 服务条款/隐私声明/常见问题/更新日志/法律声明/Discord；404 也是卡片。
* **结论（写进 `docs/WEBUI.md` §7）**：**抄信息组织与交互，不抄技术栈与体积**。
  照抄 6 条（两栏布局 / 预置按钮网格 / 图表设置 / 图3 回放动画 / 页脚 IA / 错误页卡片）；
  想清楚 2 条（i18n 先做"文案集中"、密集表格先量宽度）；**坚决不抄** 3 条
  （前端框架、Plotly、外部字体图标）—— 我们是"纯标准库 + 离线免安装"，引框架等于送掉优势
  （3D 线已实测：手写 WebGL 只要 28 KB，而它一个 CSS 就 213 KB）。
* 版权口径：只做**阅读参考**，不抄它的代码/文案/色值；**它的截图不进仓库**（讨论截图只留本机）。

#### 26.2 3D 线（`fig3d-scout` / task-9）交付复核 —— Lead 独立验过，不是听汇报

* 提交 `d05ad72`（分支 `3d-viz`，基线 `73eb2bc`）：23 files / **+7364 / −0**；
  `git show --stat` 与用户台账一致。
* **范围核对**：`git diff --name-only HEAD~1 HEAD -- src figures results` → **空** ⇒
  它确实没碰求解器、出图代码与正式产物（只加 `docs/`、`spikes/`、新增测试与 `NOTES.md` 追加）。
* **独立跑它的判据**：`python tests\run_tests.py -k fig3d` → **16 / 0 / 16，1.3 s** ✓（与我之前 349 项全量是两条独立路径）。
* **事故核对**：它自报用 `[System.IO.File]::WriteAllText` 相对路径时，pwsh 的 `cd` 不同步 .NET 的
  `CurrentDirectory`，在**主工作区**建过一个 3 字节垃圾文件。我查了 `git status --porcelain` = 空、
  `docs\` 下 9 个文件无异常 ⇒ 已清干净 ✓。**教训（值得全队记）**：脚本里一律**绝对路径**。
* 交付结论（摘要）：只有**图3 值得 3D**（第三维是真空间高度）；静态走 mplot3d（零新依赖、
  13 变体 × 3 格式同进程/跨进程 sha256 全一致）；交互走**手写 WebGL2**（模板 28 629 B、JS 512 行）；
  图1/图2 不做（第三维已被等时线+色条表达完，3D 只增遮挡：图1 PNG 209 → 527 kB）；plotly 否决。
* 两条硬要求已并入（我发的那两条）：拖动**跟手**（`Δx=+200px` ⇒ 见证点同向 +105.3 px；镜像写法 −105.3 px；
  真浏览器 `?dragtest=200` 复算 +93.1 px；符号唯一位置在 `applyDrag()` 的 `cam.az += dx * AZ_PER_PX`，
  测试数"方位角赋值恰好 3 处"）；chrome **亮色**（`#f7f8f9`/`#1f2933`/`#d8dce1` + `?bg=transparent`），
  数据配色不动、命中点白改近黑。
* ⚠ 它的两条诚实限制：**帧率没有可信数字**（无头下 rAF 走虚拟时钟），字节复现只在**本机**验过。
* ⚠ 一条差点改坏正确实现的坑（记档）：第一版拖动自检拿"发射点/命中点/最高点"当见证，
  得到 `horizontal_ok=1/3`，差点把正确实现改成镜像。原因：环绕相机绕 `center` 竖直轴转，
  **离轴很远的特征本来就可能反向**（发射点 `dx@+20px = −57.2`）。认"物体正对观察者的近侧表面"才对。

#### 26.3 本轮踩到的操作坑（工具层）

* **PowerShell 没有 heredoc**：`git commit -F - <<'EOF'` 直接 `ParserError`，而且**整段脚本在解析期就失败**，
  `git add` 都不会执行（我因此白跑一次）。提交消息一律写文件 + `git commit -F <file>`。
* PowerShell 里提交中文消息要 `git -c i18n.commitEncoding=utf-8 commit -F <file>`；
  更稳的做法是**用 Python 写消息文件**（`Path.write_text(..., encoding="utf-8")`），
  免得 pwsh 的重定向把编码写坏。
* `browser_inspect network` 的 `url` 子串过滤对列表不总生效（我用 `.css` 过滤仍返回尾部同一批），
  **想拿样式表就用 pwsh 直连下载**（更快更全）；`bsk fill --value -1000` 会被 CLI 当参数，
  填非法值用不以 `-` 开头的（如 `abc`）。

#### 26.4 下一步

* WebUI 第 3 阶段（结果展示增强）已按 StatShark 实测拆成 6 条具体项（见 `docs/WEBUI.md` §7.3）。
* 3D 线待用户拍板 3 条（并存还是替换 / 入口形态 / 抽稀档位），其余 5 条在 `docs/FIG3D-FEASIBILITY.md` §7。
* 开源线：`opensource` 分支已提交许可对比页与三项拍板记录（`84a7dbb`）；⚠ 该分支**尚缺** WebUI 两笔提交
  与 3D 线，公开前必须先合并。

### 27. 图3 静态图的判据陷阱：inset 与文字在 SVG 里长什么样（2026-10-01）

背景：用户拍板"图3 静态图改 3D 替换俯视图 + 去掉左下角放大图"，我（Lead）先写**独立验收器**
（`.tmp_test/verify_task11_static3d.py`、`.tmp_test/verify_task12_viewer.py`，都在 gitignore 里），
并且**先拿"改造前"的旧图验验收器本身** —— 否则很容易做出一个恒 PASS/恒 FAIL 的橡皮图章。

#### 27.1 两个陷阱（第一版验收器全中）

1. **别用 `clipPath` 找 inset**：我按 `<clipPath id="p…"><rect …>` 匹配，命中 **0** 个。
   原因是 `figures.normalize_svg_ids()` 把 id 重编过，实际形如 `<clipPath id="id_00010">`。
   判据于是**静默失效**（"没找到小坐标区"被我当成"没有 inset"）。
   **正确的物证是每个 axes 自带的白色底板**：每个 axes 都以
   `<g id="patch_K"><path d="M x1 y1 L x2 y1 L x2 y2 L x1 y2 z" style="fill: #ffffff"/>` 开头，
   那个矩形就是它的绘图区。解析它 ⇒ 旧图实测：
   `axes_1` 67.4~814.5 x 140.5~395.6 pt（满宽主图）、
   **`axes_2` 33.0 x 86.7 pt（只占画布宽 4.0%，落在左上/左下之间）⇒ 就是那个"放大"图**、
   `axes_3` 67.4~814.5 x 438.6~574.4 pt（下面还有一个满宽面板）。
   判据：宽度 < 45% 画布的 axes = 疑似 inset。
2. **文字不是 `<text>`**：这份 SVG 里 `<text>` **0 次**、`<!--` 76 次、`<use>` 1571 次
   —— matplotlib 把字形落成路径，**原文只留在 `<!-- … -->` 注释里**。
   所以"图里有没有写『开机前/开机后』"可以查注释判定（判据有效），但
   **"注释会不会压字/出界"注释里看不出来 —— 视觉必须目视 PNG**。验收器里已写明这一点。

#### 27.2 验收器的正确用法（验"它的声明"，不是验"我的想象"）

* 参数按**被验者的自报**填：`--expect-text 开机前 --expect-text 开机后 --forbid-text 放大 --min-colors N`，
  它把每条判据的**命中次数**都打出来，对不上就 FAIL 并给退出码 1。
* 反向自检过一次：把判据放宽（`--max-small-rects 99 --min-colors 1`）必须 PASS ——
  这样才能排除"恒 FAIL 的假验收器"。
* ⚠ 这条经验适用于**所有**"用产物结构反推行为"的判据（SVG/PDF/CSV/manifest）：
  先证明**判据在旧产物上会失败**，再相信它在新产物上的通过。

#### 27.3 当前状态（等两条线回报）

* task-11（`fig3d-scout` / `3d-viz`）：图3 改 3D + 去 inset + 过开机距离换色。
* task-12（`webui-fig3` / `3d-viewer` / 工作树 `E:\导弹包线图-viewer`）：WebUI 内嵌可拖拽 3D + 800 点。
* 两条线落地后：Lead 跑这两个验收器 + 真浏览器拖一次（跟手）+ 独立跑测试，再统一改 `AGENTS.md`。

## 28. 三条线收口、内核归属转移、本轮真缺陷清单（2026-10-01 深夜）

### 28.1 五条分支的落点（**未合并、未推送**；本仓库没有远端）
| 分支 | 工作树 | HEAD | 一句话 |
| --- | --- | --- | --- |
| `webui` | `E:\导弹包线图` | `7e105ea` → `a614f3b` | 首页拆静态资源 / 亮色主题 / 输入体验 / StatShark 实测；之后是 Lead 的 §13.5–§13.9 决策与合并方案 |
| `3d-viewer` | `E:\导弹包线图-viewer` | `1e2005b` | 内嵌可拖拽 3D 查看器（`traj3d.py` + `webui_static/viewer3d.*`），见 `docs/WEBUI.md` §8 |
| `3d-viz` | `E:\导弹包线图-3d` | `eec4ccc` | 图3 静态图主视图改 3D 斜视、删左下角 inset、导弹过 `t_beam` 换色 |
| `bg3d` | `E:\导弹包线图-bg3d` | `705b529` → `b8a874e` | β–γ–ΔV 三维图 + 等时面 spike；结论"先不做图4"，见 `docs/FIG-BG3D-FEASIBILITY.md` |
| `opensource` | `E:\导弹包线图-oss` | `84a7dbb` → `190f815` | 内核归属转移后改口径 + 游戏数据取消跟踪 + 测试降级 |

合并顺序与冲突预判见 `docs/RESTART-PLAN.md` §13.7；图4 的结论与四条待拍板见 §13.8；内核归属的影响见 §13.9。

### 28.2 Lead 外部验收的数字（判据一律**自己重跑**，不信作者自报）
* `3d-viz`：`-k traj_plot` **18/18**、`-k traj` **67/67**、`-k figures_repro` **7/7**、全量 **350/350**（252.6 s）。
  物化验器 `.tmp_test/verify_task11_static3d.py`：**0 个小尺寸 axes**（inset 真的删了，不是"看不见"）、
  `#8e44ad` 在、文字"开机前/开机后/发射/命中/参考方向"都在、三格式字节与自报**逐个相同**。
* `3d-viewer`：`-k viewer3d` 12/12、`-k webui` 55/55、全量 **361/361**；真指针拖拽 + 像素 + 白名单 + 入口形态。
* `bg3d`：`-k bg3d_spike` **26/26**（1.5 s）、全量 **381/381**（196.1 s）。
* `opensource`：数据在位 **339/0/339**（221.6 s）；游戏数据缺席 **190 通过 / 149 跳过 / 0 失败**（退出码 0，3.8 s）；
  同状态 `--strict` 那 149 项记失败（退出码 1）。`git ls-files` 里 `inputs/` 与 `.blk` 命中 **0**、`wt_missile.py` **1**。

### 28.3 本轮抓到的真缺陷（两类：**合并后才炸** 与 **静默通过**）
1. **交互查看器与静态图配色会不一致（合并后）**：`traj3d.palette()` 只认 `TRAJ_MISSILE_COLOR`，
   **没有** task-11 新加的 `TRAJ_MISSILE2_COLOR`，而 `tests/test_viewer3d.py:158` 钉的正是前者
   ⇒ 合并后静态图是「深灰 → 紫」、查看器还是「浅灰 → 深灰」，**那条测试照样绿**。合并时必改（§13.7）。
2. **"第三根轴只有一个斜率"偏强**：补二次项后残差 RMS **0.5519 → 0.0582 s**，曲率端点抬升中位
   **1.5449 s = 该列 ΔV 效应的 9.16%**，**459/459 列同号**。准确口径是"一阶近乎线性 + 可测曲率"。
3. **作者自己的 RMS 写法错**：`rms_resid_lin_s` 第一版写成 `mean|resid|`（0.474 vs 真值 0.5519），
   被"必须与 `dv_linearity` 一致到 1e-12"的断言照出来 —— **对账断言比自证断言值钱**。
4. **入库的 `crossSame.json` 一度是过期证据**（加色条之前算的 sha256），重生成后三份记录才自洽。
5. **`iso_report.json` 的 `n_run/n_cached` 恒为 0**，与同块 `stats{runs:4699, cache:350}`、`n_cases=5049`
   矛盾；根因 `bg3d.scan_from_record()` 不带新计数，而判据只读 `scan_fine.json` ⇒ 抓不到（task-17 在修）。
6. **文档数字错**：三角形 21820 → **22820**；柱面散布 16.36~17.99 → **16.7822/17.5925 s = 75.52/79.16%**；
   "22 项约 9 s" → **26 项 / 1.6 s**；"160 dpi" → 实为 **300 dpi**（3 处）。
7. **`scan_quick.json` 记的 0.0247 s 是热缓存**（冷跑 4.31 s）⇒ 记录里补 `n_run`/`n_cached`，
   三档 126/0、840/84、4699/350 且 `n_run + n_cached == n_cases`。
8. **墙钟有两套测量**：并发时 120.9 s vs 清缓存冷跑 81.85 s（17.9/16.2 ms 每工况）
   ⇒ **跨负载比墙钟没有意义**，要比就比"耗时倍数 ≈ 工况数倍数"，它在两次测量里都成立。

### 28.4 内核归属转移（用户 2026-10-01 明确："内核现在是我的了"）
* 原话链条：「内核没声明许可证我就没打包只开了一套 API」→ 对方回「无所谓」→ 用户「内核现在是我的了」。
* **"内核无许可、不能公开"整条失效** ⇒ 内核随仓分发、由本仓 `LICENSE` 覆盖；公开仓 13 处
  "无许可的第三方内核"口径已改正（`opensource` `190f815`，先加 §0「归属转移」再改正文，历史分析不抹掉）。
* **但 War Thunder 游戏数据仍排除**：168 份 `.blk` + `presets.json`/`manifest.json` 共 170 个文件
  `git rm -r --cached`（工作树保留）+ `.gitignore` 只忽略 `inputs/`（**不要**再忽略内核本身，
  否则 `git add -A` 反而漏掉内核源码）；测试/CI 数据缺席时**降级**：横幅 + 逐条 SKIP + 三个计数分开报 +
  按模块汇总，`--strict` 关掉降级让那 149 项记失败（self-hosted 全量 job 用它，免得"跳过"被读成"全绿"）。
* **`LICENSE` 候选排序的论据作废**："MIT 与无许可内核兼容性最好 / GPL 会逼出整体分发合规问题"不再成立
  （整仓只有一个权利人）—— 三个候选回到"要不要防闭源 + 专利条款"的纯取舍；用户**仍未拍板**。
* **Lead 自查漏项**（记一笔）：上一轮开源审计只查了"必需文件在不在 + 密钥/绝对路径"，
  **没查"该排除的排没排"** ⇒ 公开仓里实际躺着内核本体与 168 份游戏数据，而文档写着"不公开、自备"。
  以后凡文档写了排除集，就要**逐条到 `git ls-files` 里核**。

### 28.5 教训（可复用的判据与纪律）
* **脚本改文本文件一律 `read_bytes`/`write_bytes` 或显式 `newline=""`**：Python 文本模式在 Windows 会把
  整份文件翻成 CRLF。本轮真中：把 `tests/test_traj_plot.py`（585 行）写成全 CRLF，靠提交前
  `--stat` vs `-w --stat`（1255 vs 411）才发现。`edit` 工具不动行尾。
* **降级探针要串行**：降级验证的做法是"把 `inputs/` 改名让开"，若与别人的全量取证并发，那次全量会
  得到 190/149 而不是 339/0（本轮真踩到，探针是我的，已即时还原）。
* **`-w --stat` 的差值要能解释**：纯重构/重排缩进会跨 hunk 匹配掉（`figures.py` 1064 vs 1040 = 24 行），
  而行尾被整体重写会给出更大的差值（1255 vs 411）—— 两者的数量级不同，可据此分诊。
* **对抗验证的价值**：task-14 对 11 条声明逐条独立复算**全部成立**（还自跑 36 工况真解算），
  却仍挖出 7 条问题，其中一条是**结论口径过强** —— 没有对抗验证，"只有一个斜率"就写进文档了。
* **验证者的写范围要说死**：`results/cache/fast.json` 被验证方越界重写过一次（gitignored、tracked 无改动），
  此后它的报告首节都自报边界；共享工作区里"只读"必须显式写成"不许写 `results/`"。
* **色条"同色"只在 α 混合前成立**：面是 `α=0.45` 的混合色，色条标的是**层级次序**，不是像素级配色。
* **"能不能画"与"值不值得画"是两个问题**：后者要用"第三根轴的独立信息量"回答（这里是一个斜率 + 9% 曲率）。
* **图3 竖直轴放大约 7.2 倍**（`TRAJ_VIEW_ALT_GAIN=0.45`）已写进图内脚注；绝对高度读右侧面板。

### 28.6 追加：task-17 收尾（`bg3d` `cda568e`）与两条新教训（2026-10-02 凌晨）

* task-16 补验挖到的真缺陷已修：`bg3d.scan_from_record()` 漏带 `n_run`/`n_cached`，导致入库的
  `iso_report.json` 里 `scan.n_run = n_cached = 0` 与同块 `stats{runs:4699, cache:350}`、
  `n_cases=5049` 矛盾。修法：从 `rec["summary"]` 读回，**dataclass 默认值从 `0` 改成 `None`**
  （"没记"不许伪装成"真跑了 0 个"）；判据 26 → **30**：三档往返 `n_run + n_cached == n_cases`、
  故意 `pop` 字段必须是 `None` 且 `None + None` 要抛异常、入库 `scan` 块自洽、
  `in_repo` 与 `git ls-files` 双向对齐（5/17）。修后实测 `4699 + 350 = 5049` ✓。
* **"判据有牙"要做变异实验才算数**：作者把 `bg3d.py` **逐字节**换回缺陷版（并先断言替身里确有
  那个函数、默认值确为 0），两条往返判据当场 FAIL 并打出矛盾本体 —— 然后逐字节还原、核对 sha256。
  ⚠ 它第一次的替身是用 `git show | Set-Content -NoNewline` 造的，**文件被写坏**（函数整个消失），
  那时判据是 `AttributeError` 失败 —— **那种失败什么都没证明**。造变异体要用 `write_bytes` 逐字节
  替换，并**先断言变异体具备预期特征**，否则你在验的是一条坏掉的实验装置。
* **耗时类数字不锁死**：同机同代码，提面耗时在不同负载下读到 101 / 111.5 / 143.2 ms（12 次实测
  103.2~215.1，中位 121.8）⇒ 文档只承诺"量级 0.10~0.22 s + 分布 + **别跨机器比**"，不写"当前值"
  —— 写死某一组，下次重跑文档就过期。墙钟同理（§28.3 第 8 条）。
* **"160 dpi" 的根因值得记**：`figures.setup_style()` 里 `rcParams["savefig.dpi"] = 160` 是**画布默认**，
  而 `save_formats` 对 PNG 显式传 `SAVE_DPI = 300` 把它覆盖了 —— 只读 rcParam 会得出错数
  （实测 9 张 PNG 的 pHYs 块都是 299.9994 dpi）。
* 最终态：`bg3d` `cda568e`，`-k bg3d_spike` **30/30**、全量 **385/385**（241.4 s，Lead 独立重跑）。
## 29. 五分支合并（1–3/5 已完成）+ 查看器配色静默不一致 + 参考站求解器逆向解析（2026-10-02）

### 29.1 合并序列进展（`webui` 为集成分支；**全部本地，未推送、无远端**）

| 步骤 | 提交 | 并入分支 | 规模 | 冲突 |
| --- | --- | --- | --- | --- |
| 1/5 | `64367f7` | `3d-viewer` | 11 文件 +1868/−8 | 零 |
| 2/5 | `b51c485` | `3d-viz` | 30 文件 +15697/−7429 | **只有 `NOTES.md`** |
| 3/5 | `b40cda7` | `bg3d` | 20 文件 +3520/−0 | 零 |
| 4/5 | 本文 | `AGENTS.md` 计数 + 本节 | — | — |
| 5/5 | 待做 | `webui` → `opensource` | — | 待定 |

* 步骤 2 的 `NOTES.md` 冲突按**三方字节并集**解（时间序 `base + theirs + ours`）：
  base 122,968 + theirs（`3d-viz`）8,404 + ours 29,248 = **160,620 B**；
  验过"原文件是结果的前缀"+ 无冲突标记 + `git diff --cached --numstat` = `107 0`（纯追加）。
  ⚠ 这个文件是**每次合并的固定碰撞点**（两边都在尾部追加），`spikes/fig3d/append_notes.py` 就是配套工具。
* 步骤 3 那 12 个 `in_repo: false` 的大件（SVG/PDF/几何 JSON）**不在 git 里**，所以合到 `webui` 的 worktree
  只会有 5 张入库 PNG —— 这正是 `test_in_repo_flags_match_git_and_cover_five_of_seventeen` 断言的 5/17。
* 合并后判据（**402 项全绿**，162.9 s）：`-k viewer3d` 12、`-k webui` 55、`-k traj_plot` 18、
  `-k traj` 68（比合并前多 1 项，来自 `test_fig3d_spike.py` 里名字含 `traj` 的用例）、
  `-k figures_repro` 7、`-k bg3d_spike` 30。`AGENTS.md` 的计数与命令清单已同步（349→402、42→55、
  23→18、71→68，并补 `-k viewer3d` / `-k bg3d_spike` 两行）。

### 29.2 抓到一个"静默通过的不一致"（已修：提交 `0d430a6`）

task-11 让**静态图**的导弹变成两个色相（开机前 `TRAJ_MISSILE_COLOR` `#4d4d4d`、
开机后 `TRAJ_MISSILE2_COLOR` `#8e44ad`），但**交互查看器** `traj3d.palette()` 里写的是
`"missile_after": figures.TRAJ_MISSILE_COLOR`，而 `tests/test_viewer3d.py` 钉的**也正是这个旧值**。
⇒ 两条线各自自洽、各自全绿，**合并后静态图是「深灰→紫」而查看器还是「浅灰→深灰」，
判据却照样通过**。修法三件：`traj3d.palette()` 改用 `TRAJ_MISSILE2_COLOR`（`source` 串同步）、
`tests/test_viewer3d.py` 改断言**并补关系判据**（`TRAJ_MISSILE2_COLOR != TRAJ_MISSILE_COLOR`
且 `after != before`）、`docs/WEBUI.md` §8.2 那段"同色相派生、静态图本来一个颜色"的**过时口径**改写。
实测：`palette()` → before `#9a9a9a` / after `#8e44ad`。

⚠ **教训（可迁移）**：判据只钉"等于某个常量"是不够的 —— 常量一起被改错/被旧值钉住时判据会**静默通过**；
凡是"两边各存一份公共量、只在合并时才相遇"的地方（`figures.py` 的颜色表、`webui.WEB_STATIC_ASSETS`
白名单、`docs/SOLVER-API.md` 的契约名）都要有一条第**关系**判据。
另外：本项的修复**只能排在步骤 2 之后**（`TRAJ_MISSILE2_COLOR` 是 `3d-viz` 带进来的），
`docs/RESTART-PLAN.md` §13.7 原先把它写成步骤 1 的事项，已更正。

### 29.3 参考站 `neothunderism.pages.dev` 的求解器 = 服务端 Python（详见 `docs/REFERENCE-NEOTHUNDERISM.md`）

* 它**不是** JS/WASM：前端只发界面，计算在一台 Oracle VM 上跑服务端 Python
  （站点 `config.js` 的 `apiBase` 指过去）；算核是 War Thunder `2.59.0.34` 客户端原生 6DOF 弹道的
  **逐指令 float32 位序复原**，源码公开在 GitHub `Leo-TY-H/wt-em-calc`（线上 commit 与读到的主干树 SHA 一致）。
* 与我们**同方法**（float32 6DOF 复原），且它的**步长调度可逐帧对齐**（主步 1/48 s、刚体子步 1/96 s、
  轨迹 16 Hz 落盘，线上响应 `model.step_s` 与之一致）；大气常数与本仓 `AGENTS.md` 记录的 DagorEngine
  那组**同源**（独立重算相对差 ≤ 4e-7）⇒ 可以做**逐帧**对拍，不是只能比终值。
* 新增两条**逐弹**事实（可交叉核对我方 blk）：`propNavMult` ≡ 它的 `omega_gain` —— **PL-12 = 6.0、AIM-9L = 4.0**，
  **不是**社区口径的全局 4.0；近炸半径也逐弹不同（PL-12 = 10 m、AIM-9L = 5 m）。
* 它的**自认边界**：整场次未对实机验证；`.34` 核心混用 `.38` 共享算术；只支持匀速直飞目标
  ⇒ 我们图3 的机动想定**对不上**，只能对拍直飞。
* ⚠ **许可**：该仓 `/license` 404、无 LICENSE 文件 ⇒ **默认保留全部权利**。
  可以引用**事实与数值并给 URL**、可以当黑箱调 API；**不可**搬代码/公式文本、不可做代码级翻译、
  不可打包它的 profile JSON 或游戏资产。游戏数据（`launch-profiles/*.json` 等）权属归 Gaijin，
  与我方已在用 `E:\WT` 派生数据同类，**不必再多引一层**。
* 完整取证（60 KB 报告 + 65 个原始文件）在 `.tmp_test/neo-solver/`（gitignored，不进公开仓）。

### 29.4 下一步

1. **步骤 5/5**：`opensource` ← `webui`，然后在有/无游戏数据两种条件下各跑一遍全量，
   重做密钥/绝对路径扫描，并同步 `README.md` / `CONTRIBUTING.md` / `docs/OPENSOURCE-READINESS.md`
   / `.github/workflows/ci.yml` 里那些**合并后会过期**的降级数字。
2. 仍待用户拍板：图4 是否建（Lead 建议不建）、`LICENSE` 选择、OSS 待办 #5–#12、`requires-python` 区间。
## 30. 合并 5/5 完成：`webui` → `opensource` + 降级数字重测（2026-10-02）

### 30.1 合并本身

* 提交 **`ac3198d`**（父 `190f815` + `5536bfb`）：把 `webui` 并进 `opensource`。
  `opensource` 是从 `73eb2bc` 切出的，**天生不含** WebUI 与 3D 两条线，这一步才把它们补回来。
* **唯一冲突 `NOTES.md`**（追加型文件的老毛病）：ours = `opensource` 的 §24 合规审计（54 行），
  theirs = `webui` 的「三张图 3D 化可行性」+ §28 + §29（493 行）。按时间序 ours→theirs 拼接、只删 3 行标记（38 B）。
  并集恒等式核对：`127,789 + 166,139 − 122,968 = 170,960` ✓；合并后 `--numstat` = `493 0`（纯追加），
  `--stat` == `-w --stat`。⚠ `README.md` 两侧都改过却**自动合并**成功（无冲突）。
* **删除面保持**（这是这次合最需要盯的）：`vendor/wt-missile/inputs` 跟踪命中 **0**、`*.blk` **0**、
  `wt_missile.py` **1** —— 即 `opensource` 侧取消跟踪的那 168 份游戏数据**没有**被并回来；
  合并后跟踪文件 **236** 个，`traj3d.py` / `bg3d.py` / `viewer3d.*` / `test_viewer3d.py` /
  `test_bg3d_spike.py` / `docs/FIG3D-FEASIBILITY.md` / `docs/FIG-BG3D-FEASIBILITY.md` /
  `docs/REFERENCE-NEOTHUNDERISM.md` / `tests/_vendor_data.py` / `ci.yml` / `LICENSE` **逐个在位**。

### 30.2 三遍重测（Lead 亲自跑，权威数字）

| 条件 | 命令 | 结果 | 用时 | 退出码 |
| --- | --- | --- | --- | --- |
| 游戏数据在位 | `python tests\run_tests.py` | **402 通过 / 0 失败 / 402** | 156.5 s | 0 |
| 数据缺席（默认降级） | `python tests\run_tests.py` | **254 通过 / 148 跳过 / 0 失败 / 402** | 8.1 s | **0** |
| 数据缺席 + `--strict` | `python tests\run_tests.py --strict` | **254 通过 / 148 失败 / 402** | 9.0 s | **1** |

* 全量基线 **339 → 402**（合并带进 3d-viewer 12、3d-viz、bg3d 30、WebUI 55 等新判据）。
* 无数据时的跳过明细（按模块）：`test_bg` 32、`test_traj_plot` 14、`test_report` 12、`test_solver_api` 12、
  `test_webui_traj` 11、`test_bg_scan` 10、`test_pool_mapping` 9、`test_figures_bg` 8、`test_figures_repro` 7、
  `test_traj` 7、`test_grid_axis` 6、`test_figure_labels` 5、`test_webui_bg` 5、`test_bg_pipeline` 4、
  `test_bg3d_spike` 2、`test_targets` 2、`test_webui` 2（合计 148）。
  ⚠ 注意 `test_webui*` 三组也进了跳过名单 —— **WebUI 测试大多也需要内核数据**，
  所以"WebUI 是纯前端、不碰内核"这个印象是错的。
* 降级纪律（本轮照做）：先**清 `results/cache/*.json`** 再移动数据目录，否则旧缓存会让"数据缺席"也照常通过；
  探针**串行**做、`try/finally` 立刻还原；还原后复查 `vendor/wt-missile/inputs` **168 份 `.blk`** 在位、
  `solver.profile('cn_pl12')` 返回 `lockDistance = 16000.0`、弹池 11 型、`-k pool_mapping` 17/17。
  ⚠ 复核这类探针时**别用外部弹名**（`PL-12`）：内核要的是原生名（`cn_pl12`），写错会得到
  `Unsupported missile` 而看起来像"数据没还原"。用 `python -m missile_sim --list-missiles` 更稳。

### 30.3 顺带修掉的一处可误读文案

降级横幅原文 `…；放回：vendor/README.md（把游戏数据放回 …）` 会被读成"把数据放回到 `vendor/README.md`"，
实意是"放回**方法见** `vendor/README.md`"。已在 `tests/run_tests.py` 改成 `放回方法见 vendor/README.md`，
并同步所有出现处（含断言与 `ci.yml`）。

### 30.4 密钥 / 绝对路径重扫（合并后，2026-10-02）

工具 `.tmp_test/scan_oss_after_merge.py`（只读 git 跟踪集：`git ls-files -z` 逐文件按字节扫，跳过 39 个二进制）。
**必须为 0 的项全部为 0**：`vendor/wt-missile/inputs/**` 0、`*.blk` 0、`.env` 0、`.pem/.key/.p12/.pfx` 0、
文件名含 `credential`/`secret` 0。

| 模式 | 命中 | 判定 |
| --- | --- | --- |
| `sk-` / `ghp_` / `github_pat_` / `AKIA` | **0** | ✅ 无真密钥 |
| `Bearer` / `Authorization:` | **0** | ✅ |
| `password` / `passwd` / `api_key` / `private_key` 等字面词 | 4（全在 `docs/OPENSOURCE-READINESS.md`） | ✅ 那是审计文档在**描述**搜了哪些模式，不是凭据 |
| 长 base64/hex（≥40） | 2172 | ✅ SVG 内嵌的 PNG（`iVBORw0KGgo…`）+ `results/*.json` 里的内核文件 SHA-256 |
| `C:\Users\MK` | 7 | ⚠ **真实残留 3 处**：`results/native_compare{,_PL-12,_all}.json` 第 2 行（已登记为 OSS 待办 #7）；另 4 处是审计文档与历史记录里的**文字提及** |
| `E:\WT` | 1897 | ✅ 外部游戏数据目录的引用（文档 / `scripts/**`），已登记为待办 #9（doc-only） |
| `E:\导弹包线图*` | 38 | ✅ 全在文档与 `spikes/fig3d/README.md` —— **没有**跑进 `src/**` 或 `tests/**` |

✅ **合并本身没有带进新的泄漏面**：本轮新增的 `traj3d.py` / `bg3d.py` / `webui_static/viewer3d.*` /
`spikes/{fig3d,bg3d}/**` / `docs/REFERENCE-NEOTHUNDERISM.md` / `tests/test_viewer3d.py` /
`tests/test_bg3d_spike.py` 里**都没有** `C:\Users\…` 或本仓绝对路径。

### 30.5 ⚠ 工具教训：`NOTES.md` **只能**用字节脚本改，别用 `edit`/`write` 工具

本轮真踩到：用 `edit` 工具在 `NOTES.md` 里插入一段（本想只加 20 行），结果**整个文件被归一成 CRLF** ——
`CR=LF=2100`，原有的 **389 个孤立 CR + 1087 个孤立 LF 全被抹平**，`git diff --stat` 立刻显示
**3022 行变动（1546/1476）**，而 `git diff -w --stat` 只有 `70 +`（内容其实没坏）。
修法：`git checkout -- NOTES.md` 回到 HEAD，再用 `open('rb')`→拼接→`open('wb')` 重做，
复原后 `lone-CR=389` 保住、`--stat` == `-w --stat`（`50 +` 纯追加）。

**规则**：`NOTES.md` 是**混行尾**文件（既有 CRLF 也有孤立 CR/LF），任何"读成文本再写回"的工具都会
统一行尾 ⇒ 只能用字节脚本改；`git diff --stat` 与 `git diff -w --stat` 必须**逐次比对**，
不一致就是行尾被改写了（唯一合法例外是纯缩进调整）。
✅ 反过来，仓库里其余常改文件是**纯行尾**的（`README.md` 纯 CRLF；`CONTRIBUTING.md` /
`vendor/README.md` / `docs/**` / `.github/workflows/ci.yml` / `tests/**` 纯 LF，0 个孤立 CR），
对它们用 `edit` 工具是安全的 —— 危险只集中在 `NOTES.md` 这一个文件上。

### 30.6 交付状态

* 五条分支的合并（§13.7 的 1–5 步）**已完成**，集成分支 = `opensource`（合并后 HEAD `ac3198d`）。
* **仍未推送**（仓库无远端）；`premerge-*` 五个安全标签是回滚路径，不要删。
* 降级数字在 `README.md` / `CONTRIBUTING.md` / `vendor/README.md` / `docs/OPENSOURCE-READINESS.md` /
  `ci.yml` 里已按 §30.2 同步（`NOTES.md` 与 `docs/RESTART-PLAN.md` 的历史数字**不抹**，本节就是新基准）。
* 仍待用户拍板：图4 是否建（Lead 建议不建）、`LICENSE` 选择、OSS 待办 #5–#12、`requires-python` 区间。
## 31. 许可拍板 = MIT（2026-10-02）+ 图4 立项 + 字体许可灰色地带

### 31.1 MIT 落地（用户拍板，Lead 执行并实测）

拍板结果：**MIT**（三选一的对比与推荐理由保留在 `docs/OSS-LICENSE.md` 与
`docs/OPENSOURCE-READINESS.md` §5，作为决策依据）。改了三处代码/元数据 + 两份文档状态：

| 位置 | 改动 | 验证 |
| --- | --- | --- |
| `LICENSE` | 换成 MIT **完整标准英文正文**（`Copyright (c) 2026 MK`） | 文件 1,070 B；不再是占位 |
| `pyproject.toml` | `license = "MIT"` + `license-files = ["LICENSE"]`（PEP 639 写法） | `pip wheel . --no-deps` **退出码 0**；METADATA 实测 `License-Expression: MIT`、`License-File: LICENSE`，且 `LICENSE` 进 `dist-info/licenses/` |
| `README.md` §9.5 | 从"尚未拍板/占位"改成 MIT + 覆盖范围 + **覆盖不到的三类东西** | 见下 |
| `CONTRIBUTING.md` §7 | 改成"按 MIT 分发 + 只提交你自己有权再许可的内容" | — |
| `docs/OSS-LICENSE.md` / `docs/OPENSOURCE-READINESS.md` | 状态类表述改为"已拍板 MIT"（对比表保留为决策依据） | 由并行子代理同步 |

⚠ 本机**没装 setuptools**：`pip wheel` 之所以能成功，是因为走了**构建隔离**（临时装最新 setuptools）。
所以 `license = "MIT"` 这种 PEP 639 写法在本仓库的真实构建路径上是安全的；若有人用
`--no-build-isolation` 且本地 setuptools < 77，才会失败（与本次改动无关的老问题）。

### 31.2 新发现：许可覆盖不到的第三方项（已写进 README §9.5）

1. **War Thunder 游戏数据**（`vendor/wt-missile/inputs/`，168 份 `.blk`）：权利归 Gaijin，不随仓库分发
   —— 与选哪个许可无关（老口径）。
2. **分发包里的中文字体** `NotoSansSC-subset.ttf`：Noto Sans SC 是 **OFL**，分发时要一并带上它的许可；
   注意仓库跟踪集里**没有**字体文件（`make_dist.py` 是从 `C:\Windows\Fonts\NotoSansSC-VF.ttf` 生成子集）。
3. **`results/reference_fig.png`**：外部参考图，授权待确认 —— 公开前要么移出公开集、要么向原作者取得授权。
4. ⚠ **字形轮廓灰色地带（本轮新查到的）**：`figures.py` 的字体链是
   `["Microsoft YaHei", "SimHei", "SimSun", "Noto Sans CJK SC", "DejaVu Sans"]`，而 matplotlib
   **默认把文字转成路径**（`svg.fonttype` 默认 `path`）⇒ 已入库的 `figures/*.svg|pdf` 里内嵌了
   系统字体（本机实际命中 **Microsoft YaHei**）的**字形轮廓**（SVG 里有 `MicrosoftYaHei-98` 这类
   `<path id>`）。多数商业字体的 EULA 允许"嵌入文档供查看/打印"，但**公开仓库长期分发**含其字形轮廓的
   矢量产物属**灰色地带**。干净做法：改用 **OFL 字体（Noto Sans CJK SC，本机 `C:\Windows\Fonts\NotoSansSC-VF.ttf`
   已存在）重出这 8 份矢量产物**（实测 4 张图的 SVG+PDF 全部内嵌 MicrosoftYaHei 子集：SVG 是字形路径 id、PDF 是 XXXXXX+MicrosoftYaHei 子集前缀；PNG 不内嵌），并同步更新字节复现基线（会动 `figures/*` 与 `-k figures_repro`
   和图2/图3 的字节复现用例）。**待用户拍板是否做**。

### 31.3 图4 立项（用户拍板：**要做**，交互式三维散点图）

* 用户原话理由："在一些**诱导阻力主导**的场合就不再是近似于一个平面无变化了" —— 与
  `docs/FIG-BG3D-FEASIBILITY.md` 里已测到的**曲率**（二次项把残差 RMS 从 0.5519 s 压到 0.0582 s、
  端点上抬中位数 9.16%、459/459 同号）方向一致；γ ∝ `cx_aoa` ⇒ 直觉上对应**大 γ 角落**，
  正由并行子代理用已有数据量化（`E:\导弹包线图-fig4\.tmp_test\fig4\EVIDENCE.md`）。
* 拍板规格：**轴 = β / γ / ΔV，颜色 = t_hit**；**11 枚弹可切换**（每弹一朵点云，共享同一网格与色标）；
  **证据层当主角**（每个 (β,γ) 列的一次/二次拟合 + 拟合面可开关 + 残差/曲率着色 + β–γ 平面上的曲率热力图）。
* 新分支/工作树：**`fig4` = `E:\导弹包线图-fig4`**，基线 = 集成分支 `opensource` @ `bb8709c`。
* 默认网格：β、γ 各 7 点（取图2 域）× ΔV 5 点（0.6×~1.4× `dv_pin_ms`）⇒ 每弹 245 工况、11 弹 2695 工况
  （fast 档，命中缓存更快）；若 `EVIDENCE.md` 给出更合适的范围则以它为准。
* 交付形态沿用图3 查看器的范式：WebUI 内嵌页 + 新标签页入口、手写 WebGL（**前端零第三方**）、
  数据层单独模块且**不解算**、`WEB_STATIC_ASSETS` fail-closed 白名单、新判据 `tests/test_fig4.py`
  （含"合成数据能把'只有平移'与'强曲率'分开"的**有牙**判据）。
## 33. 常驻原则：有内核完整源码时**先查内核有没有，别造轮子**（2026-10-02）

用户原话："**这是个要点，值得记下来，在有内核、求解器完整源码时不要造轮子先找内核有无实现**"。
起因是用户让我查"内核有算但没直接接原始数据出来、反而我们在外壳造轮子"的地方 —— 一查就有四类，
于是把它升级成**仓库第一原则**（已写进 `AGENTS.md` 的「⚠ 第一原则」一节）＋ 一次系统审计（task-22）。

### 33.1 原则的次序（写进 AGENTS.md 的版本）

1. **先查内核输出**：`_CF_COLUMNS`（内核逐采样列清单）里有没有 ⇒ 有就**接出来**，不要自己算。
2. **再查内核内部**：没输出但内部在算（`_atmosphere()` 的 `rho`/`sound`、`_mach_function()`、
   `forces()` 里的 `dynamic_pressure`/`nose`/`flow`、导引头观测模型、近炸/碰撞逻辑）⇒ 优先**给内核加输出列**
   （按 `vendor/wt-missile/VENDOR.md` 协议：同步 `SOLVER_SHA256` + 重建 fast 缓存）。
3. **只有内核确实没有**才在外壳实现；若是**重写内核已有公式**，**必须配一条与内核对拍的判据** ——
   否则内核一升级就**静默偏差**，图上完全看不出来。
4. 一句话：**别急着造轮子 —— 先 `grep` 内核。**

### 33.2 触发这次原则的四处实例（Lead 初查，`fig3-verifier` 正在核实）

| # | 量 | 内核侧 | 我们现状 | 性质 |
| --- | --- | --- | --- | --- |
| 1 | 最小弹目距离 | 近炸/碰撞逻辑内部跟踪最近接近 | `solver.py:394 miss_m=min_sep`、`workflow.py:577 near=min(rows["range"])` **两处各扫一遍** | 造轮子（还可能与内核触发条件不同口径） |
| 2 | 动态压 / Mach 修正 / 过载上限 | `dynamic_pressure`（792 行）、`_mach_function()`（89 行）、`fins_*/cy_peak/req_cap/control_limit` | `bg.py:172 n_star_of(q_pa,…)`、`bg.py:217` 的 `f_mach`/`cap_f` 外壳自算 | **最危险**：外壳重写了内核公式 |
| 3 | 导引头开机时刻 | 列里有 `observation_mode`/`locked`/`observation_time_s`/`observed_*` ⇒ **内核有观测模型** | 外壳用 blk `lockDistance` + **一遍法反求** | 若 `observation=locked` 能直接给，反求该退场 |
| 4 | 已行驶距离 | `distance_flown_m` 列 | 没接（沙盒正打算自己累积弧长） | 丢原始数据 |

### 33.3 已经按这条原则做出的动作

* **Mach / 攻角**：内核内部本来就在算（`speed/sound`、`nose @ flow`）却没输出 ⇒ 用户拍板**扩内核输出列**
  （task-21：加 `mach`/`aoa_deg`/`aoa_eff_deg`，60 → 63 列，含 `VENDOR.md`+`SOLVER_SHA256`+fast 缓存重建协议）。
* **G 载荷**：内核**早就输出了** `specific_force_g`/`trajectory_normal_g`/`requested_g` ⇒ 不用改内核，只需接出来。
* **系统审计**：task-22 交 `fig3-verifier`，按 **(A) 丢数据 / (B) 造轮子 / (C) 正常归约** 三类逐条判定，
  每条要求"内核 `file:line` + 外壳 `file:line` + 能对拍就给数字"，产出优先级排序表。

### 33.4 审计的连带效应（等 AUDIT.md 出来再定）

* (A) 类会变成"给产物加列"的小活（`record.py` / `traj3d.py` 的出口列）；
* (B) 类要分两种处置：**能接内核就接**；**故意的解析模型**（β–γ 那一套）则补"与内核公式对拍"的判据，
  把它从"隐形重写"变成"有判据的独立实现"；
* (C) 类要明确列出来豁免，免得以后又被当成漏接项重复审一遍。
## 34. 接线审计结论（task-22，`fig3-verifier`）：1 个真错误 + 5+5 条接线缺口（2026-10-02）

审计对象 `E:\导弹包线图-fig4` @ `951dac3`，内核 sha256 `1bfa0fa2…`（**65 列**），读数 15:06；
数字来自 24 个工况（全 `fast`/`compiled-c`，engine 缓存命中 0）。产出 `.tmp_test/audit/AUDIT.md` + `raw/`。
分类：(A) 丢数据 **5** 条（+`speed_kmh` 极小）／(B) 造轮子 **5** 条／(C) 正常归约 **11 类**（含 5 条假阳性澄清）。

### 34.1 ⚠ A5（最高优先级，**交付物里的真错误**）：命中时把引信半径当"脱靶量"

核心里 `summary["minimum_separation_until_event_m"]`（`:2690-2695`）在**命中**时恒等于**引信半径**，
而外壳把它当"脱靶量"一路传下去：`solver.py:374,394` → `record.py:18,50,169`（列名 `miss_distance_m`）
→ `report.py:49`（表头**"脱靶量 [m]"**）→ `fig4scan.py:221`、`traj.py:105`、`traj3d.py:304`。
**只有 `webui.py:1488` 做对了**（仅在未命中时才给这个数）。

实测（交付想定 R3）：内核值 **10.000000 m**（`fuse_radius_m=10.0`）；同想定 `proximity_fuse=False`
⇒ 真 CPA **0.003824 m**，**差 9.996 m**。`results/traj_default.json` 的 `run.miss_m` 就是这个常数 10.0。
⇒ **命中工况的"脱靶量"是一个常数，不是几何量**，读者会当成"差 10 m 打中"。

**处置**（task-23）：① 把语义拆成两个字段：`min_separation_m`（事件前最近距离，**命中时 = 引信半径**）
与 `cpa_m`（真最近接近距离，命中时用 `proximity_fuse=False` 复跑一次得到 —— 实测可行、成本 = 1 次解算）；
② 报告表头与 CSV 列名按真实语义改写，**命中行不显示"脱靶量"**（显示"命中（引信 10.0 m）"或 `—`）；
③ 重出 `results/traj_default.json`；④ 加判据：命中工况 `cpa_m < fuse_radius`、未命中 `cpa_m == min_separation_m`。

### 34.2 B1 潜伏静默偏差（第二优先）：外壳抄了内核诱导阻力因子却丢掉开关

内核 `induced = cx_aoa·(3.247·(0.308+0.75·(fm−0.308)) if useCxiMach)`（`:796-798` python、`:1295` compiled、
C 源 `:1742`）；外壳 `bg.py:161` 抄成常量式、**不看 `useCxiMach`**，喂 `Q/n*/R/β_eff`（`figures.py:536` 注解）
与图4 落盘（`fig4scan.py:298`）。
**数字**：`cap_f=1.166263`（M=2.660396、f=0.376242）⇒ PL-12 `Q=734.873910`、`n*=18.360613 G`；
注入 `useCxiMach=False` 后内核 `t_end` **45.186109→45.094219 s（Δ0.0919）**，而外壳 Q/n* **纹丝不动**。
168 份 blk 里该键 **0 命中** ⇒ **今天数值仍对，属潜伏偏差**（内核一改就静默偏）。

### 34.3 (A) 类 5 条：逐行 54 列 + 摘要 26 键全丢

* **A1**：`solver.trajectory()`（`solver.py:333-353`）**只留 11 键并改名**，产物 CSV 只有 8 列 ⇒ **丢 54 列**。
  沙盒悬停框那 9 个 `PENDING` 字段**内核今天全都有**：`flown_m→distance_flown_m`、`accel_ms2→accel_*`、
  `n_g→trajectory_normal_g`、`sf_g→specific_force_g`、`req_g→requested_g`、目标 `speed→target_speed_m_s`，
  以及 `closing_speed_m_s`、`linear_time_to_go_s`、`speed_kmh`。
* **A2**：摘要 31 键只读 5 个；未读且有数：`closest_time_s=45.186109`、`distance_flown_m=36966.4347`、
  `peak_requested_g_before_native_limit=41.0674`、`peak_specific_force_g=21.656`、
  `peak_trajectory_normal_g=9.3405`、`fuse_radius_m`、`fuse_arm_time_s=1.7`、`steps=2169`、
  `motor_start_times_s`、`seeker_assumptions`。
* **A3**：内核 `observation.{latency_s 0..30, position_bias_m, velocity_bias_m_s}`（`:185-198`、`:425-460`）
  而我们 `Scene` 只发 `{"mode":…}` ⇒ 通道活着但**发不出去**（实测 `locked+latency 2.0` ⇒
  `source_observation_age_s` 最大 2.0208 s；`ideal+latency` 会被内核 `ValueError`）。
* **A4**：内核接受 `launch.{quaternion_xyzw, angular_rate_rad_s, ejection_velocity_body_m_s, age_s,
  feedback_acceleration_m_s2, motor_start_times_s}` 与 `target.{samples, turn_rate_rad_s, interpolation}`，
  我们只发 position/velocity/collision_radius/maneuvers。

### 34.4 (B) 类其余四条

* **B2**：`bg.py:126-127` 自算 `lift_area/drag_area`，而内核 `Body.lift_area/drag_area`（`:757-758`）已暴露；
  今天 5 型 **Δ=0.000e+00**（PL-12 SD 0.0323654729 / SL 0.4312450800）⇒ 潜伏。⚠ 文档 `figures.py:532-533`
  声称"SD/SL 直接取内核、没有另造面积口径"**与代码相反**（文档要改）。
* **B3**：`solver.effective_cx_aoa()`（`solver.py:172-188`）是内核 `:780-782`（`:1269`）的**逐行复刻**，
  而同文件 `body_aero()` 已经能问内核 ⇒ 改 `wt.Body(params).cx_aoa` 即可；今天 5 型同值、有对拍判据，**风险最低**。
* **B4**：沙盒自算弧长/加速度/目标速度，内核逐行已有 `distance_flown_m`:2630、`accel_*`:2646、`target_speed_m_s`:2623。
  实测：全采样折线弧长 Δ=+0.0000 m、抽稀 800 点 Δ=−0.0134 m（R3）⇒ **精度不是理由，重复实现与口径漂移才是**。
* **B5**：`workflow.py:577`（HEAD:574）报错分支再扫 `min(r["range"])`，而同 run 的 `shot1.miss_m` 就是内核值；
  事件终止时一致（Δ=5.68e-14 m），**生命期终止时差几米**（R2 2.2e-06 vs 5.29997 m）。

### 34.5 ✅ 被推翻的 Lead 判断（记下来，免得下次又猜）

* **我的线索 1**"两处扫行取最小弹目距离" —— 只有 `workflow.py:577` 那个报错文案重复；
  `solver.py:394` 用的**就是内核值** ✓。
* **我的线索 2** 里的"过载上限" —— 外壳 `req_cap|limitAoa|finsLatAccel|control_limit|cy_peak` **0 命中**，
  属 **(A) 丢数据** 而非造轮子；`bg.n_star` 是本项目自己的分析量，别混。
* **我的线索 3**"开机时刻反求可能是造轮子" —— **错**。内核 `:2638` 把 `locked` **硬写 True**、`:2756` 自述
  `initial_track='pre-acquired at time zero'`、`:2750` `permanent_lock/unlimited_acquisition=True`，
  `lockDistance` 在内核与 blk **0 命中** ⇒ **内核没有"开机事件"可接**，我们用 `lockDistance` 反求是**正确且必要**的
  （三种观测模式下 `locked` 取值集合都是 `{True}`；`observation_time_s` 只是滤波更新时刻）。
* 另外两条主动澄清：β/γ/BC 的燃尽质量 vs 内核 `min(mass_kg)` **11 型最大差 1.34e-6 kg** ✓；
  `bg.py:162 q=½ρv²` 是定义式且 ρ 取内核 `_atmosphere()` ⇒ 不算造轮子 ✓。

### 34.6 下一步（按优先级）

1. **task-23（A5）**：语义拆分 + 真 CPA（命中时 fuse-off 复跑）+ 报告/CSV 列名改写 + 重出产物 + 判据。
2. **A1/A2 接线**：扩 `trajectory()` 与 CSV 列、摘要峰值进 `Shot`（沙盒 9 个 PENDING 一次解决）；
   其中 `mach/aoa*` 三列要等 **task-21（kernel-out）** 落地后升级内核并同步 `SOLVER_SHA256`/`VENDOR.md`。
3. **B1/B2/B3/B5 收口**：能问内核就问内核（`Body` 已暴露），并补"外壳值 vs 内核值"对拍判据。
4. `figures.py:532-533` 那段"没有另造面积口径"的文档**改成与代码一致**。
## 35. kernel-out 落地（task-21：内核输出列 **65 → 68**）（2026-10-02）

commit **`fae340d`**（父 `91601e3`），5 files +286/−8；`git diff --cached --stat` == `-w --stat`。

* **列数 = 68**：前 65 列的名字/顺序用指纹 `sha256(" ".join(cols[:65])) = 00ea06f4…` 钉死（插在中间/改名/换序都会红），
  末三列 = `mach` / `aoa_deg` / `aoa_eff_deg`，列名唯一。
  ⚠ 我（Lead）早先在派单里写的 60/63 是**按可见行数估的，错了**；实测一直是 **65**（`docs/SHELL-REBUILD-FEASIBILITY.md:69`
  也记着"实测 len == 65"）⇒ 加 3 列 = **68**。oss-prep 全程按实测办事，判据硬编码 68。
* **fast 编译缓存已重建**（在 VS 开发者环境里；`cl.exe 14.44.35207`）：`_CF_HASH` `8fbed960…` → **`386ac698…`**，
  DLL `%LOCALAPPDATA%\wt-missile\compiled-fast\386ac698…dll`（166912 B，2026-10-02 15:01:50）。
* **普通终端实测**（没有编译器在 PATH）：`standard` → `python-standard`、`fast` → **`compiled-c`**，
  两者 `t_hit` 都是 **45.186109475831095（逐位相同）** ⇒ **加列没动物理**。
  另一条带机动的 2881 行场景同样是 `compiled-c`。
* `vendor/wt-missile/VENDOR.md`（新增「本地改动记录（2026-10-02）」节 + "输出列 68 列" 一行）与
  `src/missile_sim/solver.py` 的 `SOLVER_SHA256 = dad09cae…` **两项都已改**，实测文件哈希 == 常量。
* 全量自检 **408 / 0 / 408**（218.3 s；402 + 新增 6 项）。
* **独立复算**：外壳自己写的四元数+速度复算 vs 内核新列 —— `standard` 差 **0.0**（逐位相同）、
  `fast` 差 **6.7e-12**；真实产物 CSV 表头已含三列（crank 想定 2881 行；
  `t≈12 s` 行：`mach 3.431107` / `aoa_deg 1.707684` / `aoa_eff_deg 1.708242`）。

### 35.1 ⚠ 合并时待办（Lead）

1. **产物陈旧（"绿着但陈旧"）**：3 个 `figures/fig_{isotime_plane,bg_plane,traj}_default.svg` 的图注、
   以及 3 个 `results/{plane,bg,traj}_default.json` 的 provenance 里仍是**旧内核 sha `1bfa0fa2…`**
   ⇒ 按"产物的身份不许撒谎"要重出图与产物（`--formats png,pdf,svg` / `--figure bg|traj --tag default`）。
   测试不比对仓库里的 `figures/`，所以全绿**掩盖**了这一点 —— 这类"绿着但陈旧"正是要主动重出的。
2. **`docs/SOLVER-API.md` §3.1 出现两份**：我在 `fig4` 树写过一份（口径写"mach/aoa 由本仓**派生**"），
   oss-prep 在 `kernel-out` 树按 68 列实现又写了一份（口径"**必须由内核给出，外壳不派生**"）
   ⇒ **以 `kernel-out` 版为准**（它才符合用户拍板），合并时覆盖 `fig4` 那份。
   （教训：**契约文档要在同一棵树上写**，各分支各写一份必冲突；以后契约类修改统一由 Lead 在集成分支做。）
3. `record.write_traj_track_csv` 的列是**写死**的 ⇒ 新三列不会自动进 traj CSV（属 §34 的 A1 接线任务）。
## 36. 五分支合并（2026-10-02）：4/5 已并入，附 Lead 验收抓到的四处缺陷

集成分支 = `opensource`。合并顺序按"先内核与契约、后表现层"：
**kernel-out → sep-fix → fig4 → sandbox → layout**（每合一步重跑全量 + `-k figures_repro` + `git diff -- figures`）。

| 步 | 分支 | 合并提交 | 并进来的东西 | 冲突 | 合完的全量 |
| --- | --- | --- | --- | --- | --- |
| 1 | `kernel-out` | `c8c7f85` | 内核输出列 65 → **68**（`mach`/`aoa_deg`/`aoa_eff_deg`）+ SHA + VENDOR + 缓存重建 | 无 | **408/408** |
| 1b | （Lead） | `241303c` | 全仓内核口径对齐（6 个文件）+ `AGENTS.md` 新增「环境与指令纪律」（worktree junction / 指令前先核仓库） | — | 408/408 |
| 2 | `sep-fix` | `a2b5589` | **修 A5**：`min_separation_m`/`cpa_m`/`fuse_radius_m` 三语义拆分（`miss_m` 删除） | 无（`solver.py` 自动合并） | **417/417** |
| 3 | `fig4` | `9bf38a1` | 图4 v4（散点 + 单层等时面 + 13 档层契约 + 共享环境预设层） | 无 | 464/466（两红，见 §36.1） |
| 3b | （Lead） | `9834e49` | 修集成冲突 + `identity()` 加输出 schema 身份 + 重出图4 产物 | — | **466/466** |
| 4 | `sandbox` | `fcd3988` | 空战沙盒 P1–P6（`/sandbox` + `/api/sandbox/<key>`，产物 22/5 列） | `webui.py` 7 块（见 §36.2） | 见 §36.3 |

### 36.1 Lead 验收抓到：fig4 的 `-k fig4` 在 HEAD 上就是红的（作者自报 40/40 不可复现）

`fig4.js` 的 no-hit 分支写了兜底色 `"|| \"#52606d\""`（= `figures.FIG4_MUTED_COLOR`），
而它自己的判据要求"`fig4.js` 零颜色字面量" ⇒ 实测 **39/40**。
修法（`becd289`）：配色必须来自响应 `d.colors.muted`，**缺了当场抛**（契约破损），不写兜底色 ——
否则"配色全部来自 figures"就成了一句空话。

**合并后另有两红**（跨分支语义冲突，不是谁写错）：A5 删了 `Shot.miss_m`，而图4 的算核与产物列还在用
`miss_m` / `miss_distance_m`。修法（`9834e49`）：`fig4scan.case_rows()` 改 `min_separation_m` +
补 `cpa_m`（网格不量 ⇒ 空）与 `fuse_radius_m`；`record.write_fig4_cases_csv()` 的行值跟着改
（⚠ `FIG4_CASES` 是从 `CSV_CASES[4:]` 拼的，A5 一改它就自动换名 —— **只有行值那一处漏了**，
正是"列名都对、值全空"的静默坑）；判据升级成 A5 语义（命中行 `min_separation_m == fuse_radius_m`）。

### 36.2 `webui.py` 的合并：机械拼接是错的，锚点插入才对

fig4 与沙盒**在同一个文件、同一批位置各自追加**（路由表、`do_GET` 分支、`_*_page`/`_*_data` 方法、
payload 函数、`WEB_STATIC_ASSETS`、页面常量），git 报 7 个冲突块。踩到的三条：
1. **`git merge` 的冲突块会把函数从中间切开**（`ours` 以 `def f():` 结尾、`theirs` 以另一函数体内行开头）
   ⇒ "ours + theirs 拼接"产生 **IndentationError**（我第一版就是这么干的，被 `py_compile` 拦下）；
2. `git apply --3way` 会停在同一批位置（两边插入点相同），**没有更聪明**；
3. 严格整-hunk 补丁应用也失败 —— 因为 fig4 往同一段里插过自己的行，**旧侧不再连续**。
   可行做法：**以 HEAD 版为底，按 9 条唯一锚点逐条并入沙盒改动**，每条断言"锚点恰好 1 次"
   （脚本 `.tmp_test/merge_sandbox_webui.py`），再用两条 diff 反向验证：
   `git diff HEAD -- webui.py` 的删除行**只有 2 行**（就是被"两接口并列"版本有意替换掉的文档句），
   两侧符号计数全为 2（定义 + 调用点）。

### 36.3 沙盒判据与"集成后现实"脱节（已派回作者修）

重出 `results/traj_default_*`（新 22/5 列）后 `-k sandbox` 从 16/20 变 13/20 —— **不是新列的问题**，
而是 7 条判据钉的是集成前的现实：`miss_m`（A5 已删）、命中行文案（A5 改成"最近接近"）、
series/pending 期望（P6 接完内核列后 `pending_keys == []`、`new` 列必须出现）。
处置：让 `webui-fig3` 把自己的分支并到 `fcd3988`、用 `git checkout fcd3988 -- results/...` 取新产物，
并把"老产物降级"那条判据改成用 `.tmp_test/` 里自造的 8 列小产物（否则它以后还会被"产物重出"弄红）。

### 36.4 另外两处"文档与代码不一致"（同类隐患，都当场修了）

* `docs/FIG4.md` §3.3 的重出命令写着 `--fig4-dv-factors 0.5,0.7` —— **该开关在 v4 换轴时已删除**
  （ΔV 从"基准弹倍数"改成绝对区间）。照抄会 `error: unrecognized arguments`；
  更糟的是我第一次误用 `--tag miss`（不带场景参数）**把默认网格写进了 miss 档**（`-k fig4` 掉到 32/40）。
  正确命令：`--missiles R-77 --range 80000 --fig4-beta-n 2 --fig4-gamma-n 2 --fig4-dv-lim 700,800 --fig4-dv-n 2`
  ⇒ 8 工况 / 0 命中 / ΔV = {700,800} ✓。文档已更正并加了一行"老开关已删除"。
* `identity()` 之前没有输出 schema 身份 —— 现在加了 `output_columns`(68) + `output_columns_sha256`
  （实测 `f097c34e…`）+ `output_columns_tail`，**不 bump `MODEL`**（物理逐位未变，变的是 schema）。

### 36.5 待办（收尾清单）

1. `layout`（5/5）合并：已让 `webui-author` 先把自己的分支并到 `fcd3988`、在它自己分支里解冲突；
2. `sandbox` 判据对齐（已派 `webui-fig3`）；
3. **全仓产物重出**：`figures/`（3 张图三格式，图注里的旧内核 sha）+ `results/{plane,bg,traj,fig4}_*`
   （旧 sha + 旧列名）—— 一次做完，再跑全量；
4. 文档誊写（Lead）：`docs/WEBUI.md`（`/fig4`、`/sandbox` 路由 + 静态资源 + §9 统一布局）、
   `docs/RESTART-PLAN.md`（沙盒段落）；`docs/SOLVER-API.md` §3.1 补第 4 条（缓存判据）。
5. 真浏览器最终验收：沙盒**真鼠标拖拽**、图4 滑块零往返、四页统一布局（截图）；
6. 向用户交总账。
## 37. 五分支合并**全部完成** + 最终验收（2026-10-02，集成分支 `opensource`）

### 37.1 合并结果（5/5）

| 步 | 分支 | 合并提交 | 合完的全量 |
| --- | --- | --- | --- |
| 1 | `kernel-out` | `c8c7f85` | 408/408 |
| 2 | `sep-fix` | `a2b5589` | 417/417 |
| 3 | `fig4` | `9bf38a1`（+ Lead 修复 `9834e49`） | 466/466 |
| 4 | `sandbox` | `fcd3988`（+ P7 收尾 `42e1b3b`） | 488/488 |
| 5 | `layout` | **`5dca33b`** | **498/498** ✓ |

**终局验收（Lead 亲跑）**：全量 **498 通过 / 0 失败 / 共 498**（201.5 s）、`-k figures_repro` **7/7**、
`git diff HEAD^ -- figures results` **零变化**（layout 只换皮）、工作区干净。

### 37.2 真浏览器验收（Lead，集成树 `E:\导弹包线图-oss`，端口 8795）

**接口层**（Python `urllib` 探，22 条路由里抽 11 条）：

| 路由 | 结果 |
| --- | --- |
| `/healthz` `/` `/sandbox` `/fig4` `/viewer3d` | 200（首页 **19 595 B**，在 20 KB 判据内） |
| `/static/sandbox.js` | 200（35 551 B） |
| `/static/sandbox.html` | **404** ✓（整页不进白名单，边界正确） |
| `/api/sandbox/default?points=200` | 200（58.5 KB）：`events=8`、`hover.fields=13`、**`pending_keys=[]`**、`derived=['accel_ms2','horizontal_m']`、`na_keys=8` |
| `/api/fig4/default` | 200（203 KB） |
| `/api/fig4/default/layers?missile=120A` | 200（**308 342 B**，0.23 s） |
| `/api/viewer3d/nope` | 404 ✓ |

**页面层**（真 Edge/Chromium，截图存 `.tmp_test/final/`）：
* `/sandbox`：左栏「想定」区直接显示 **`最近接近 / 引信 = 0.003824 m / 10.0 m`** ——
  **A5 修复的可见面**（改前这里是把引信半径当脱靶量的错值）；顶部回放条 `2.9s / 69.2s`；右上角**线型**图例
  （目标虚线五段 / PL-12 实线两段）；8 个事件标点（含 `命中: 69.17 秒（最近接近 0.003824 m，引信半径 10.0 m）`）；
  `k` 刻度轴；悬停框（`PL-12 · t=2.9s · v=773m/s · R=47.6km`）。
* `/fig4` 默认：**纯散点**、三轴标题**自带好坏方向**（`BC（≡β）直飞保能 →（越大越好）`、
  `ΔV 理想（真空等效）总增速`、`γ 转向损失 →（越小越省）`）；空心圈 = 脱靶；右栏色标 "11 枚弹共享范围"。
* `/fig4` 点「生成等时面」后：**`等时面 420 三角形（46 s）`**，滑块启用、半透明网面横跨点云。
* **零往返（Lead 用 network 独立验证）**：整个会话里 `/api/fig4` 只有 **1 个请求**
  （`layers?missile=120A` → 200、308 KB、193 ms，initiator `requestLayers fig4.js:747`）；
  此后在滑块上按两次方向键，**请求数仍为 1** ⇒ 拖动纯前端 ✓

### 37.3 仍然没做到的（诚实清单）

* **真鼠标拖拽**没验成：`browser-skill` 只有 click/hover/wheel/press/scroll，**没有 press-move-release**。
  相机可变性用 `?az=&el=` 钩子、滚轮（缩放）与页内自检/节点数值判据间接证明；**建议你亲手左键拖一下**。
* 沙盒轨迹线宽固定 1 px（WebGL `lineWidth` 多数实现忽略）；参考站那种粗线要改成屏幕空间四边形，未做。
* 沙盒 debug 钩子（`?t/?paused/?follow/?az/?el/?hover/?debug`）**保留**，已在 `docs/SANDBOX.md` 标注为调试入口。

### 37.4 本轮"Lead 验收"抓到的缺陷（这就是为什么作者自测不算数）

1. `fig4.js` 兜底颜色字面量 `#52606d` ⇒ 它自己那条"零颜色字面量"判据在 HEAD 上**就是红的**（作者自报 40/40 不可复现）；
2. A5 改名与图4 算核的**跨分支语义冲突**（`miss_m` 已删，`fig4scan`/产物列还在用）⇒ 合并后 2 红；
3. `docs/FIG4.md` 的**过期命令**（`--fig4-dv-factors` 已删除）⇒ 照抄即报错；我误用 `--tag miss` 还**把默认网格写进了 miss 档**；
4. 沙盒 7 条判据钉着"集成前的现实"（`miss_m`、旧文案、旧 series/pending 期望）⇒ 已让作者改成**由产物表头推**的解耦写法；
5. `-m` 参数里的中文引号会被 PowerShell 当**字符串定界符**（连续栽两次）⇒ 一律改用 `git commit -F <消息文件>`。
## 38. 图4 v5：点云换成"每弹一个标称三参数点"（2026-10-02，用户拍板）

**用户原话**："我看了，**命中点不用，只出各弹三参数点即可**"；追问后两条拍板：
① **11 个点 + 常显弹名标签 + 颜色 = 该弹 t_hit**；② **等时面保留**（按需扫单弹、默认不出面）。

* 分支 `fig4-lite`（从集成分支 `95bb167` 切）→ 合并提交 **`0313d63`**，15 文件 +16178/−61443
  （大删除 = 格点云产物与只对格点有意义的判据）。
* **标称三参数的唯一权威口径**（作者查清后写进文档）：`ΔV = pool.metrics_of().dv`、
  `β ≡ BC = bg.point_of().beta`、`γ = bg.point_of().gamma`。
  ⚠ `BlkMetrics` 里**没有** γ、`BgPoint` 里**没有** ΔV —— 所以只能这么取；`metrics().bc` 与 `point_of().beta`
  实测逐位一致到 **9.1e-13**。这也正是图2/图3 用的出口。
* **默认产物只解 11 个工况**：打桩实测 `solver.run` 调用 = **11**（关缓存跑，否则会命中缓存变 0），
  构建 `elapsed_s = 3.5 s`、CLI 端到端 6.7 s —— 旧版是 5929 工况 / 218 s。
* **实测 7 实心 / 4 空心**（Lead 独立复算过 `/api/fig4/default`）：
  命中 = 120A 70.00 · 120C 62.89 · 120D 63.13 · AAM-4 71.59 · PL-12 69.47 · PL-12A 60.83 · R-77-1 62.46 s；
  空心 = MICA / R-77 / Derby / R-Darter（事件 `lifetime`）。⇒ "默认全命中 ⇒ 看不见脱靶标记"那个老别扭消失。
* **等时面改按需**（对外契约不变：13 层一次给全、滑块零请求）：
  * 缓存键指纹覆盖**五样**：`scene`（含 maneuvers）/ `tier` / `grid` / `弹名` / **`solver.sha256`**；
    文件里存同一份 key、读时重算比对（对不上就当没有）⇒ 堵住"改了工况却命中旧立方体、t 值撒谎"。
  * 不在缓存 ⇒ **202** `{scanning, job, message, poll, expected, cache}` + `/progress/<id>` 轮询；连点复用同一 job；
    900 s 上限；job 失败把错误**显式写到页面**；弹名不认识**先 404**。
  * 单弹立方体 539 工况实测：**冷扫 jobs=8 → 21.7 s**、`jobs=1` → 141.7 s、**缓存命中 → 0.48 s**。
  * 入库一份预扫缓存 `results/fig4_cube_PL-12_1989434c.json`（133 KB）⇒ 默认工况点"生成等时面"秒开。
* **"标称点脱靶 ≠ 这枚弹没有等时面"**（同弹在高 ΔV 侧仍可能命中，S0 实测 ΔV ≥ 1100 全命中）⇒ 按钮一律可用，
  扫完 0 层可出面才提示降级 —— 已写进 `docs/FIG4.md`（解释性口径，防以后被当 bug）。
* Lead 验收：`-k fig4` **41/41**、全量 **499/499**（独立复跑 204.8 s）、
  接口级全链路实测（11 点 → 7/4 → PL-12 缓存 200/10 层 → MICA 202 + job done + 再取 200/10 层 → 未知弹 404）。

### 38.1 验收中发现的小缺陷（已派回作者）

**"读缓存"会回写缓存文件**：我只读了一次 `/api/fig4/.../layers?missile=PL-12`，`results/fig4_cube_PL-12_1989434c.json`
就被打成 `M` —— diff 只有一处：`"elapsed_s": 1.539` → `1.545`（同文件里 `n_run: 0, n_cached: 539` ⇒ 确实全命中、没重算）。
后果：**每看一次页面就把仓库弄脏**（对"工作区干净"与可复现性都是噪音）。
处置：先 `git checkout --` 恢复该文件，并把"读路径不得写文件（或只在真的扫描过时才写 `elapsed_s`）"派回作者修。

### 38.2 作者如实上报、我接受的两点

* 6 个文件的 `git diff --stat` 与 `-w --stat` **不一致** —— 原因是他把整段重写进新缩进层级（**只改缩进**），
  并已用"10 个改动文件的 CRLF 计数与 HEAD 逐一为 0"证明**行尾没被动过**。这属 AGENTS.md 里"唯一合法例外"。
* 删掉了 `results/fig4_miss.{json,cases.csv}`（那是"扫全脱靶档"的格点产物）：v5 默认视图自带 4 个空心点，
  0 层降级由合成数据判据钉住，且旧 `docs/FIG4.md` 的重出命令里那句 `--tag miss` 正是害人之处 —— **同意删除**
  （需要留档用 `git show 95bb167:results/fig4_miss.json`）。
* `record.FIG4_CASES` / `write_fig4_cases_csv()`：作者说"没人用了"，但我查见 `tests/test_fig4.py` 仍有两条用例
  与 `docs/FIG4.md` 的列序说明在引用它 ⇒ **先不删**（删了会连坐判据与文档）。

> 归档说明（2026-10-02，Lead）：本节写于 ig4 分支的工作树里、一直未提交；五分支合并后
> 集成分支的 NOTES 从 §31 直接跳到 §33 —— 这节差一点在「清理工作树」时丢掉（我第一次的归档脚本
> 因公共前缀切在标题行中间而正确中止，但同一条命令里的 git checkout -- 仍然执行了）。
> 内容从当时的源文件 .tmp_test/notes32.md 按原字节补录，未改一字；编号落在 §38 之后。

## 32. 图1–4 的统一架构拍板 + 图4 轴口径纠正（β ≡ BC）+ 图3 拆沙盒（2026-10-02）

### 32.1 用户拍板（原话要点）

1. **图1–图4 共用一套「环境预设 + 基准弹」**，由**前端接收**、四张图都用；
   Lead 追问后用户选：**落到后端也统一**（不是只统一前端 UI）。
2. **图3 独立出来做「空战沙盒」**，展示**导弹与敌机**的飞行过程。
   参照站 = **`statshark.net/missilecalculator`**；用户明确"**从功能上我们做的可拖动的交互式沙盒
   已经实现了这一功能了**" ⇒ 已有 `webui_static/viewer3d.*` 就是它的功能底座，本轮范围 = **回放型**
   （时间轴 / 倍速 / 跟随镜头 / 事件标点），**不是**实时改参重算型。
3. **图4 = 图1 + 图2 的三维统合**："图4 其实是造1、2的轮子"，所以**基准弹、等时面逻辑应与图1/图2 同源**
   （t 层怎么取、参考工况是什么，只能有一套定义；2D 出等时线、3D 出等值面可以算法不同）。
4. 用户原话："3维再放叠加等时面观感会极差，**所以改成单层滑动**" ⇒ 单层等时面 + 滑动条改 t。

### 32.2 ⚠ 轴口径纠正：用户先说 (ΔV, BC, β)，实测**β ≡ BC** ⇒ 改为 (ΔV, BC, γ)

* 用户选的是 `(ΔV, BC, β)`。但本仓库里 **β 与 BC 是同一个量**：
  * `src/missile_sim/bg.py` 注释逐字："**β 与 BC 恒等，见 `docs/BETA-GAMMA.md` §2.1**"；
  * 定义都是 `m_dry / (SD · CxK)`，单位都是 kg/m²；
  * **实测（`results/fig4_default.json` 的 11 枚弹 β vs `AGENTS.md` 的 BC 表，逐位一致）**：
    3609.04 / 3623.95 / 3653.78 / 2636.00 / 3683.89 / 3078.05 / 3245.95 / 2568.82 / 2705.63 / 2567.02 / 2631.19。
* ⇒ 把 BC 与 β 当两根轴，三维网格会**退化成平面**（两轴共线、参数化不可逆）。
* ⇒ 正确写法 **(ΔV, BC, γ)**：正是"图1 的 (ΔV, BC) 平面 + 图2 的诱导阻力维 γ"，
  与既有 (ΔV, β, γ) **是同一个空间**（`bg3d.py` 顶部已推导：`thrust_scale↔ΔV`、`cx_scale↔β`、
  `cx_scale·cxaoa_scale↔γ` 一一对应）⇒ **数据层不用改，只需把第二根轴标签从 β 改成 BC（并注明 BC ≡ β）**。
* 教训同 §13.7 那条：**用户给的量名要先在仓库里对一遍定义**，否则会把退化参数化当成三维空间去扫。

### 32.3 任务板（三张，均待派单）

| 任务 | 内容 | 关键约束 |
| --- | --- | --- |
| **task-18** | 图4：散点 + **单层等时面 + 层滑块** + 用户自定义工况（v4 规格，轴改 (ΔV, BC, γ)） | 数据层不解算；等时面用 `bg3d.marching_tetrahedra`；未命中弹**不许用 `lifetime` 冒充 `t_hit`** |
| **task-19** | 图3 独立成**空战沙盒**（回放型；导弹 + 敌机实体、时间轴/倍速/镜头/事件标点） | 复用 `traj3d.py` 与 `viewer3d.js`；前端行为须**真浏览器取证** |
| **task-20** | 抽共享「**环境预设 + 基准弹**」层，四图统一消费 | ⚠ **不许改数值行为**：改造前后同工况数值逐位一致 + 全量仍 402/402；发现默认值互相矛盾**先报告** |

### 32.4 图4 前端现状（Lead 真浏览器实测，2026-10-02 14:27）

* `fig4.js` 43,878 字符，**手写 WebGL2、零第三方 JS**；`GET /fig4` 200、`fig4.js|css` 200、
  未登记的 `/static/fig4.html` **404**（白名单 fail-closed 有效）。
* **实测可用**：切弹种（120A → MICA：标称 β 2636 γ 64.43 ΔV 947.0、三角形 444→582、热点跟着动），
  且**色标保持 11 弹共享范围 34.69~68.62 不跳**（正是 v4 要的口径）。
* **要删**：全局最小二乘拟合平面（`plane` 25 处）、逐 (β,γ) 列二次拟合曲线（`fit` 49 处）、
  β–γ 曲率小面板与"只看诱导阻力主导"筛选（`heatmap`/`curv`）。
* **要加**：`marching`/`iso`/`layer`/`slider` 四个词在 `fig4.js` 里**零命中** ⇒ 等时面与 13 档层滑块还没做；
  工况输入表单（复用 `TRAJ_FIELDS`，默认 crank→39、39 时刻可输入）也还没做。
* 截图存档：`.tmp_test/fig4/frontend_v2_{120A,MICA}.png`。

### 32.5 并发状态

`E:\导弹包线图-fig4` 里前一个写者（子代理）**仍在迭代**（14:29 还在改 `webui.py`/`index.html`，尚未提交）；
`fig3d-scout`（teammate）已按 v4 待命，**不会动文件**；等前一个写者停手并提交后由 Lead 发"可以开始"。


## 39. 产品形态 v6（用户 2026-10-03 拍板）+ 五个真 bug 与两条方法论

### 39.1 口径：`docs/UX-TARGET.md` 是唯一来源
用户原话即规格：一次计算出全部图；**图1 = ΔV–β、图2 = β–γ、图3 = 原图4 的三维版、图4 = 原沙盒**；
**无输入时图1/2/3 直出 11 弹标称散点（不解算）**，**给了输入后沙盒置顶 + 三张图加等时线/面**；
**沙盒严格随输入**。用户追问后定三条：旧静态轨迹成品图**删掉**；布局 = **单页四块**；沙盒**没给工况就不显示**。
落地口径（路由 `/fig3`=三维页、`/fig4`=沙盒页、旧 `/fig4` 不留别名；`fig4*.py`→`fig3*.py`；产物 `results/fig3_*`）
与全部警示都写在 `docs/UX-TARGET.md`。该文件**原稿有一处自相矛盾**（`/fig4` 被同时要求当三维页旧名与沙盒页新名），
由作者 `webui-author` 发现并要求裁决后才修正 —— 记一笔：**规格也会错，作者有权停下来问，这比照着矛盾干完再返工便宜得多。**

### 39.2 这一轮抓到的五个真 bug（全部由"真跑"而非"读代码"暴露）
1. `summarize_all()` 只服务 `both/all`，收 `four` 当场 `ValueError`；
2. 表单 `figure` 白名单不认 `four` —— **提交被自己的门禁 400 拒收**；
3. `cli._request()` 尾部无条件 `rest["formats"]=…`，而 `Fig3Request` 无该字段 ⇒ **`--figure fig3 --formats png` 必炸**（既有 bug）；
4. webui 读**幽灵字段** `req.dv_factors`（`Fig3Request` 的 ΔV 轴是 `dv_lim`+`n_dv`）⇒ **任何走 webui 的图3 任务必挂**（既有 latent bug，被四块分支抬到主路径）；
5. 四块提交里图3 块**默认整块立方体**（600 s 未完成），期间 `/progress` **十几次全超时**（服务进程里跑纯 Python 扫描抢 GIL）⇒ **沙盒迟迟不显形**，直接违反"沙盒置顶"。

### 39.3 方法论（比 bug 更值钱）
* **假 runner 走不到"构造请求"那一步**：`-k four` 全绿而真实 `--figure four` 必炸。⇒ 凡"一次提交/一条命令"的判据，
  **必须有一条真的从命令行/HTTP 构造请求**。
* **写判据本身也会踩坑**：幽灵字段判据第一版正则 `(?!\s*\()` 被回溯咬掉一个字符（把 `req.check()` 读成 `req.chec`），
  **把真代码判成幽灵字段**。⇒ 判据要有**正面样例**（拿真实字段断言"不被误报"）。
* **验收先怀疑自己的测量工具**：我用 `git show … | Out-String` 数 CRLF，`Out-String` **会把行重新用 CRLF 拼起来** ⇒ 差点
  冤枉作者"把 app.js 从 CRLF 重写成 LF"。改用 `git cat-file blob` 原始字节 + `--ignore-cr-at-eol` 交叉验证才定性。
  （同类前科：`curl.exe` 返回 `000`、Python 探针读错字段名。）

### 39.4 阶段与状态（`ux4` 分支）
A 编号搬家（503/503）→ B 单页四块 / D 静态形态（独立 tag `static`，9 个新产物、零重出）/ F 沙盒严格化（删 `default`/空 与 `?tag=` 两条**回放仓库产物**的后门，只留真实 job id）→ C 一次提交出四块 + `/progress` 汇总 + 失败不装成功（512/512）→ E 删渲染成品轨迹图（**`run_traj` 解算与 `results/traj_default_*` 一字节未动**，508/508）。
**待办**：C2（图3 块改单弹等时面 + 沙盒先显形 + 长扫描别占 GIL）、G（`AGENTS.md`/`WEBUI.md`/`README.md`/`DISTRIBUTION.md`/包内文案按新编号与"无静态轨迹图"改口；`make_dist.py` 必带件加 6 个 `*_static.*`、去 `fig_traj_default*`）、真浏览器两态截图、以及 **Lead 自己的收尾验收**（独立 worktree 真跑 `--figure four` 冷/热、全量、四块真浏览器）。

### 39.5 沙盒的两条配套（防"看到别人的结果"）
① 沙盒块**必须显示它在展示哪个工况**（用**任务自己的摘要**，不是左栏输入回显）；② **失效 job id**（服务重启后任务表清空）
必须给明确提示、**不许白屏**。二者都有判据。

### 39.6 更正 §39.2 第 5 条（作者自我撤回，2026-10-03）—— 并撤回 Lead 的"裁决 3"

**先更正**：上面 39.2 的第 5 条（"四块提交里图3 块默认整块立方体 ⇒ 600 s 未完成 + `/progress` 全超时 +
沙盒不显形"）**是错的**。真因是 **`run_fig3_job()` 的进度文案在撒谎** —— 它写着"扫描 (β,γ,ΔV) 立方体：
7×7×11 × 弹池"，而 `workflow.run_fig3()` 只解 **11 枚弹各自的标称三参数点**（`fig3.py` 模块契约原话：
"默认产物里没有立方体"）。**作者把进度文案当成了证据**，据此报了"600 s 卡死"。

**实测（`ux4`、fast、45 km 冷工况，2026-10-03）**：
单块 `figure=fig3` 任务 **0.74 s**；四块提交（全命中缓存）**7.1 s**，期间 `/progress` **0.003~0.028 s**；
四块**冷跑**端到端 **61.6 s**（fig4 1.1 → fig1 26.6 → fig2 43.0 → fig3 61.6；其中面 = PL-12 **539 工况 15.2 s**、命中 468 面）；
全程 61 次轮询：`/progress` 最慢 **0.122 s**、`/` 最慢 **0.089 s**；
**按需**冷扫另一枚弹（R-77）539 工况 **16.5 s**（13 层 / 8862 三角形），期间 layers 最慢 **0.187 s**、`/` 最慢 **0.020 s**。

**两条结论**：
1. **Lead 的裁决 3（"把长扫描挪进 worker 进程池"）撤回** —— 扫面本就在**后台任务线程**里、求解走
   `Engine(jobs=8)` **进程池**，HTTP 循环没有被饿死，**不需要改架构**。（Lead 的裁决被数据推翻时也要撤回。）
2. 那次 **622 s 的观测不可复现**（当时机器上还跑着别的 agent 的测试），**不再归因于立方体**。

**新增第四条方法论**：**进度文案/标签不是证据**。要测的是**真实工况数**（`summary.n_cases` / 网格维度之积 /
产物里的计数），不是它**自称**在扫什么；"进程在扫什么"必须由**数据**说，不能由**文案**说。
本轮顺带把撒谎的文案改成了实话。同族前科：Lead 用 `Out-String` 数 CRLF（工具会伪造行尾）、`curl.exe` 返回 `000`、
Python 探针读错字段名（`t_hit` vs `t_hit_s`）—— **先怀疑测量对象，再怀疑被测对象。**

**同时更正形态口径**（§39.4 的 C2 落地）：四块提交里的**图3 块 = 11 标称点 + 当前基准弹的单弹等时面**
（539 工况，新增 `run_fig3_four_job()`）；**11 弹整块立方体只走显式按需**（CLI `--fig3-cube`、页面「生成等时面」按钮、
`GET /api/fig3/<id>/layers?missile=` —— **命中缓存直接给、没有才起后台任务**）。**逐块渲染**：每块跑完即渲染，
**沙盒块落地即置顶**（并设 `/fig4?job=`），不等其它块；同块只渲染一次，整任务 done 时仍出四块汇总表。

**判据（`-k four` 8 → 11）**：(a) 图3 块只扫**一枚**弹、就是基准弹、工况数 = 网格三维之积且有上限（≤600）、摘要带 `face`；
(b) 假 runner 拖慢图1 ⇒ 图4 块在别块仍 `running` 时已 `done` **且带 result**；
(c) 真起 `ThreadingHTTPServer` + 真跑一段 CPU 重的出图 ⇒ 长块期间 `/progress` 最慢 < 1.5 s **且终态必须是 `done`**
（作者自报：第一版只要求"不是 running"，那样**一开跑就 error 也能变绿** —— 属于"绿着但错"，自己抓出来并改强了）；
(d) 幽灵字段扫描加**正面样例**（`tag`/`tier`/`scene`/`n_dv` 必须在抓到的集合里）。

### 39.7 Lead 独立验收 v6（2026-10-03，新编号形态）

**冻结点**：tag `ux4-freeze-2026-10-03` = `20630ce`。**验收方式**：在**我自己的 worktree**
（`E:\导弹包线图-acc-v6`，从 tag 新建，不碰作者的树）上真跑。作者自报一律不作为证据。

**结论（全部我自己量到）**：
* `--figure four`（真命令行）：**冷 53.8 s / 热 12.0 s**，退出码 0，四块全出；解算口径未坏
  —— `t_beam = 34.46 s`、**命中 69.172 s**（与仓库金标一致）。
* 全量自检 **514 / 514**（178 s；作者报 124 s）。
* 产物：跟踪的 `figures/` = **15 件**（含 6 个 `*_static.*`），`fig_traj_default.*` **已删**
  （`git diff --numstat` 里那一笔就是它：**−17646 行** SVG），`fig_traj_preview_default.*` 仍在，
  `results/traj_default*` **一字节未动**。
* 行尾：`plain == --ignore-cr-at-eol`（**无行尾重写**）；`-w` 只差 3 行 = 纯缩进差异，合规。
* 路由：`/fig3`、`/fig4`、`/viewer3d`、`/` 均 200；**旧 `/sandbox` → 302 `Location=/fig4`**；
  **后门已关**：`/api/sandbox/default` → **400**（消息写明"只显示你自己提交的那一次工况"）、`?tag=` → 400；
  **老兼容路径 `/api/fig4/<id>` 与 `/api/fig3/<id>` 逐字节一致**（53 341 B，`相同=True`）。
* **裁决 1 实证**：提交后 **1.0 s**（`blocks={fig1: running}` 的同时）`/api/sandbox/<job>` 就返回
  **200 / 203 089 B** 真回放 —— "闸门 + 取数两半"确实都通了。
* **裁决 2 实证**：`/api/fig3/<job>/layers?missile=PL-12` → 200、**10 层**（无需任何点击）。
* 进度契约：服务端返回 `poll: "/progress/<id>"` 就是进度路由（不是 `?job=`）；整轮轮询最慢 **0.091 s**。
* `POST /api/submit figure=four` → 200，`blocks=[fig4,fig1,fig2,fig3]`、`with_iso=true`、`tag=web`。

**我在验收里自己踩的 5 个坑（都会伪装成"产品缺陷"）** —— 与 §39.3/§39.6 同族，累计第 5~9 例：
1. 新建 worktree 里**没有 `vendor/wt-missile/inputs/`**（游戏数据不入库）⇒ 求解器报
   `SolverUnavailable … presets.json` 缺文件；**是环境缺件，不是产品坏**（报错本身很干净，值得表扬）。
2. **`urllib` 默认跟随 302** ⇒ 我把"`/sandbox` 是 302 别名"误判成 200。测重定向必须用**不跟随**的 opener。
3. 行尾对比的 base 我**硬编码**了一个不是祖先的提交 ⇒ 比了个无关的 diff。应当 `git merge-base`。
4. **猜路由**：`POST /api/submit` 的响应里明明给了 `poll: "/progress/<id>"`，我却去试 `/progress?job=`。
5. **`Popen(stdout=PIPE)` 不排空** ⇒ 服务端写日志写满管道后**阻塞**，表现为"`/progress` 超时 30 s"，
   看起来像服务端卡死；改 `DEVNULL` 后最慢 **0.091 s**。（下一次若有人报"服务端卡死"，先查这个。）
6. 另外两处是一次性误判：`/api/fig4/<id>` 我拿"图3 块还没就绪"的时刻去测（**409 是正确的**）；
   以及把"17646 行删除"当成异常（其实就是那张被删的图）。

**验收脚本**（不随仓库提交）：`.tmp_test/accept_v6.py`、`accept_v6b.py`、`accept_v6c.py`。
**真浏览器口径**：`bsk browsers` 为 `[]`（用户当前没有带扩展的浏览器实例可连），截图走
**独立 headless Edge + CDP**（真填表单、真点按钮）；**不是**用户浏览器插件路径。

## 40. 图4 静态预览下线 + 沙盒双方实时位置点（task-27，2026-10-03）

用户原话：**「图4的静态3D图不出了只保留可交互沙盒即可，另外沙盒中导弹实时位置虽说有标签跟着
但是没有小点标记，敌机则完全没有实时位置」**。

### 40.1 删掉"输入阶段静态 3D 预览"整条路（**没有造替代品**）

* 删：`figures.plot_traj_preview_3d()`（及其 `_box_aspect`/`_style_view3d`/`_preview_subtitle`）、
  `workflow.TrajRequest.preview` 与那条 `if req.preview:` 捷径、CLI `--traj-preview`（含 `preview` 别名）、
  WebUI 表单字段 `traj_preview` 与提交响应里的 `preview`、`make_dist.py` 成品清单里的 3 个文件、
  产物 `figures/fig_traj_preview_default.{png,pdf,svg}`（`figures/` **15 → 12 个成品**）。
* **为什么不换成"沙盒预演"**：输入阶段的 3D 预览在现有功能里**没有等价物** —— 沙盒要一个真 job
  （`/api/sandbox/default` 是 2026-10-02 就关掉的 400 后门），`/viewer3d` 只读跑完的 `results/traj_*`。
  按用户"只保留可交互沙盒"的口径，删掉而不是偷偷换一个别的东西；`docs/UX-TARGET.md` §1 的旧裁决
  （"预览保留"）当场改正。
* 删完顺手撞出一个**真 bug**：`run_traj()` 的 ⑤ 段里 `res_dir` / `backend` / `prov` 原来是跟着被删的
  ⑥ 段声明的 ⇒ 9 条 `-k traj` 用例 `NameError: name 'res_dir' is not defined`。已放回 ⑤ 段。
* 判据净变化：全量 **518 → 507 项**（`-k traj_plot` 18 → 4：只留四条纯函数口径；预览相关的 11 条
  随产品一起删）。`-k traj_preview` 现在**收不到任何用例**（0 项，符合预期，不是"跳过"）。

### 40.2 沙盒：双方实时位置点（**DOM 点，不是 GL 点**）

* 先修一个**静默缺陷**：`frame()` 的顺序是 `… entities(M); marks(); flown(); …`，而 `flown()` 第一件事是
  `bLine.clear()` ⇒ 刚 add 进去的两条实体线框**当场被清掉**；DOM 读数还在跟着走（`readout()` 用的是
  返回值），所以表现为"只有标签、没有实体"。现在 `flown(); var e = entities(M); marks();
  entityDots(e); bLine.draw(M);`（判据 ⑯ 钉顺序）。
* **取舍：点用 DOM 画，不用 GL `POINTS`。** 第一版用 GL（每点自带 `a_size`）画，真浏览器实测被
  `#sbEvents` 的白底事件标签洗掉：同一位置"有/无该点"的像素差只有 **44 px**，残影色 `(244,236,247)`
  —— 正好是数据色 `#8e44ad` 的 **10%** 加 90% 白（那层 `background: rgba(255,255,255,.9)`）。
  **WebGL 画布永远画在 HTML 之下**，GL 点关掉深度测试也救不回来。改 `.sbdot`（`z-index: 1`，
  压事件标签之上、仍低于两个文字标签）后同一位置差 **118 px**（敌机）/ **80 px**（弹），
  核色逐像素等于数据色。
* 取证（独立 headless Edge：`--dump-dom` + `--screenshot`，每个 tag 一个新 `--user-data-dir` 防缓存）：
  **同一帧 DOM** 里 `#sbDotMissile` 与 `#sbReadout` 都是 `left:355px; top:362px`、
  `#sbDotTarget` 与 `#sbTargetLabel` 都是 `left:193px; top:405px`（逐像素相同）；
  敌机点 `t=8` 与 `t=44` 的像素差质心分别 `(437.1,594.4)` / `(466.5,500.5)` ⇒ 移动 **98.4 px**
  （点确实跟着回放时间走）。敌机名字只取响应 `entities.target.name`（`目标`），前端不编。
* 反例演练两条，都留了证据：① 判据侧 —— 注释掉 `dotAt(el("sbDotTarget")…)` ⇒ `-k sandbox` 红在
  `AssertionError: 没画点：dotAt(el("sbDotTarget"), …)`（`.tmp_test/ce_criteria.log`），恢复后 31/31；
  ② 像素侧 —— 见上（44 px vs 118 px，那条同时也是"为什么不能用 GL 点"的证据）。
* 点径是 **CSS 像素写死**（弹 9 / 敌机 12）+ `translate(-50%,-50%)`（`left/top` 就是投影点本身，
  与标签同源），不随视距缩 ⇒ "远看也看得见"；两个标签偏移**一上一下**（`translate(10px,-26px)` /
  `translate(12px,12px)`），命中瞬间也不会互相压住。前端**零颜色字面量**（颜色来自 `d.colors.*`
  与 `d.segments[].color`）。

### 40.3 遗留（不在本任务写范围内，交回 Lead）

1. `src/missile_sim/webui_static/app.js` 里 `r.preview` 的 6 处分支（约 318/392/395/409/436/440 行）
   现在**不可达**（服务端不再返回 `preview`）；该文件属 task-27 写范围之外，**没动**。
2. `tests/test_viewer3d.py` 末尾那条 `assert "preview" in js and "没有可交互的 3D" in js` 仍绿，
   但它钉的是同一个不可达分支 —— 去留交回 Lead（已在文件里加注释说明）。
3. `figures.plot_traj_segments` / `_mark_label` / `_mark_text` / `_plain` / `_span` / `_compact_m` /
   `add_traj_header` / `_traj_footnotes` 等**既有无用代码**照旧保留（不是本轮删的，别误算进本轮的账）。
## 41. 图2/图3 纵轴口径：γ → ginv = 1/γ（task-28，2026-10-04）

### 41.1 用户原话与口径
「将γ和β一样取倒数(β物理意义上是零升阻力减速度的倒数)，以此使二者单调性一致」
⇒ 纵轴量取自 `ginv = 1/γ [m²/kg]`，**越大越好**；γ 的定义、内核注入（`CxAoA`）、
`Q` / `a_loss` / `R` / `β_eff` / `t_hit` **一个字节都没改**，取倒数只是"读法"。

### 41.2 落地位置
* **唯一换算处**：`src/missile_sim/bg.py` 的 `ginv_of()` / `gamma_of()`（非正/非有穷 `ValueError`）。
  其它模块（`record` / `workflow` / `fig3` / `fig3scan` / `traj3d` / `webui`）**不许**自己写 `1/x`。
* `CACHE_SCHEMA 5 → 6`（`engine.py`）：网格量纲变了，旧缓存必须整体失效 —— 否则新工况会命中
  语义完全不同的旧结果，**而且看起来一切正常**。
* 派生后果：等 `n*` 线 `γ = C/β`（双曲线）→ `ginv = m·β`（**过原点的直线**）。
* `ginv_step` 默认 `0.0004 m²/kg`（≈ 旧 γ 步长 2.0 在 γ≈70 处的等价量 0.000408）；
  **ginv 等步长 ⇒ γ 不等步长**，产物里两个口径都记。
* 轴与刻度：线性 SI、不用对数轴、不做 10⁻³ 缩放；4 位小数标签；实测弹池
  `ginv ∈ [0.010966, 0.018694]`，轴范围 `[0.010066, 0.019594]`（`y_major = 0.0025`，次刻度 5 等分）。
* 产物重出：`figures/fig_bg_plane_default.*`、`results/bg_default*`、`results/fig3_default*`
  （`fig3_default.json` 的 `ginv` 在小数位从 3 位改 6 位 —— 3 位会把 0.017668 压成 0.018，1.7% 误差）。
* 图4（沙盒）：`TrajRun` / `traj_*.json` 保留物理 `gamma`，**另加** `ginv`；显示走 ginv。

### 41.3 本轮"真跑"才暴露的两个坑（都是换轴**副作用**，不是笔误）
1. **`bg_axis` 的刻度常量不能在覆盖范围前算好**：`bg_axis(rows)` 先按弹池跨度算出
   `y_major = 0.0025`，调用方再用 `dataclasses.replace(ylim=…)` 换成 `3000~3300`（WebUI 的
   "纵轴覆盖（BC）"字段被 `figure=both` 一起喂给图2）⇒ matplotlib `Locator` 要去生成
   12 万主刻度位 / 60 万次刻度位 ⇒ `MemoryError: Unable to allocate 536 GiB`。
   γ 口径下同样的误用只是"画了张空图"（步长 2.0 ⇒ 150 点），换轴把它升级成了崩溃。
   修法两条：① `figures.bg_axis(rows, *, xlim=None, ylim=None)` 覆盖范围**进函数**、刻度按
   最终范围现算（范围反了当场 `ValueError`）；② `webui.form_to_bg_request(..., axis_overrides=False)`，
   `both` / `four` 多图任务不再把图1 的 ΔV/BC 限值灌进图2（单选 `figure=bg` 仍然有效）。
   实测副作用：`-k webui` 由 362 s 降到 53 s（不再建 75 万点的网格）。
2. **脚注文案会被"产物级判据"扫到**：新写的 ginv 脚注里带了"双优区"三个字，
   `test_no_quadrant_shading_anymore` 直接在 SVG 文字里找"双优/双差" ⇒ 当场红。
   （那条判据是用户否掉四象限底色时立的，**它对所有打上图的文字生效**，不只是图例。）

### 41.4 遗留 / 未做（交回 Lead）
* `spikes/bg3d/out/iso/*` 里的 `iso_report.json` 记的还是 `limits.gamma = [44, 96]` 与两个 γ 坐标：
  本分支的 `figures.py` **没有** `_box_aspect()`（它在更新的 `ux4` 分支上），所以 iso spike
  在本 worktree 跑不起来 ⇒ 这几个面**没有重出**（PNG 与报告保持原样，未手改任何数字）。
  `scan_quick/coarse/fine.json` 已按 ginv 网格重出（点数不变：7/14/27）。
* 参考图曲线的矢量入库（`scripts/extract_bg_reference_curves.py` → `results/bg_ref_curves.json`）
  见单独提交；判据只读仓库内那份 JSON，不依赖 `E:\War Thunder\` 下的外部文件。
* `figures/fig_bg_plane_default.svg` 的行尾是 LF（SVG 由 matplotlib 直出），`results/*.json|csv`
  是 CRLF —— 重出产物后仍各自保持，未做统一。

### 41.5 换轴口径的**中心差分 + 反向钻取**（判据 `tests/test_bg_axis_monotonicity.py`）

符号约定先说清楚（否则判据会被读反）：图上两轴「向上＝更好」，在这个迎头工况里"更好"
表现为**命中更早** ⇒ **t_hit 沿两条轴都在下降**：

| 量 | 实测值（PL-12 / `fast` / β=3000±100 / γ=65±5 / 50 km 迎头 10 km） | 与 β 同号？ |
| --- | --- | --- |
| ∂t_hit/∂β | **−3.8280e-03** s / 单位β | — |
| ∂t_hit/∂ginv | **−2.8808e+01** s / (m²/kg) | ✅ 同号（用户要的"单调性一致"） |
| ∂t_hit/∂γ（旧纵轴） | **+6.8590e-03** s / 单位γ | ❌ 反号（这就是被消掉的那件事） |

* 链式法则自洽：`∂t_hit/∂γ = ∂t_hit/∂ginv · dginv/dγ`。用**割线**因子换算到浮点精度一致
  （0.006859033936730441 vs 0.006859033936730441）；用 γ 中心点的导数 −1/γ² 换算差 **0.59%**，
  那是 `(Δγ/γ)²` 的二阶项（割线/切线 = 1.00594），**不是误差**，所以容差给 2%。
* **反向钻取**（同一条判据喂不同轴量，必须转红才算判据非空）：
  `ginv 轴：slope_beta=−3.828e-03 / slope_axis=−2.881e+01 ⇒ same_sign=True ⇒ ok`；
  `γ 轴：slope_beta=−3.828e-03 / slope_axis=+6.859e-03 ⇒ same_sign=False ⇒ 红`。
* 全局旁证：默认 1032 格点的真网格上，`grid.monotonic_report()` 对 β 与 ginv **两轴**都给出
  `n_non_monotonic = 0`（`expect="decrease"` 原样进产物，读图的人不用猜方向）。

### 41.6 参考图曲线矢量入库：等 `n*` 线**就是过原点的直线**（`results/bg_ref_curves.json`）

`scripts/extract_bg_reference_curves.py` 把 `_recon/fig2_turn_energy.svg`（sha256 `bdcdf2fd…`，
21937 字节）里的 7 条虚线 `<polyline>` 解析成 (β, γ, ginv) 点，**判据只读入库快照**，
不碰 `E:\War Thunder\`（`tests/test_bg_reference_curves.py` 里还有一条扫 `tests/` 代码的守卫）。

| 层 n* | 标签来源 | 点数 | 过原点拟合 m | 相对残差 |
| --- | --- | --- | --- | --- |
| 14 | geometry | 96 | 3.337266e-06 | 3.84e-04 |
| 15 | geometry | 142 | 3.831033e-06 | 2.75e-04 |
| 16 | svg_text | 161 | 4.358886e-06 | 2.49e-04 |
| 17 | svg_text | 161 | 4.920758e-06 | 2.27e-04 |
| 18 | svg_text | 161 | 5.516693e-06 | 3.29e-04 |
| 19 | svg_text | 139 | 6.146692e-06 | 3.84e-04 |
| 20 | svg_text | 97 | 6.810712e-06 | 4.56e-04 |

* 共 **957** 个点；`m/n*²` 在 7 层上是**同一个常数 1.7027e-08**（5 位有效数字一致）⇒ 这一族线
  就是 `ginv = (n*²·1.7027e-08)·β`，**过原点、笔直**。
* 该常数与本项目自己的解析式 `m = (n*·G0/q)²·(F/f)` 在 10 km/800 m/s 上算出的
  `(9.81/132363.7)²·(1.16626/0.37624) = 1.7027e-08` **一致**（判据容差 1%）。
  这条同时校验了两件事：**标定没歪**、以及 `bg.nstar_slope()` 就是参考图那一族线的解析式。
* 标定不是我手抄的：从 SVG 的两条 `#333` 轴线（绘图区 x 100→770、y 600→70）+ 生成脚本写明的
  量程 β∈[2450,3800]、γ∈[45,100] 现推，再与记录在案的老标定式对差（斜率 3.8e-4、锚点 ≤1.2e-4）。
* 踩过一次坑（留在脚本注释里）：14/15 两条线没有文字标签，按"斜率大的 ⇒ n* 大"补次序时
  `free.pop(0)` 把方向搞反了 ⇒ `m/n*²` 立刻从 1.7027e-08 变成 1.95e-08/1.48e-08。
  **这个不变式就是自检器**：不改判据、只改次序，数字自己会喊。

## 42. 收尾三件（Lead 2026-10-04 独立复核后提出，同一分支 `gamma-inv` 新提交）

### 42.1 把「换算只在 `bg.py` 一处」在**代码**上做实

Lead 指出 `record.py:256-257` 自己写了倒数（数值是对的，但让那条约束名存实亡）。已改：

* `record.py` 的 `gamma_range` 改成 `bg.gamma_of(g)`（走唯一换算点），并加注释说明。
* 上游工具 `scripts/extract_bg_reference_curves.py` 也改用它（原先自己写倒数）。
* 现在全仓倒数写法的**精确命中只有 2 处**：
  `src/missile_sim/bg.py:84`（`ginv_of` 的 `1.0 / g`）与 `tests/test_bg.py:177`
  （判据里**故意**独立复算定义来验证 `ginv_of()`，全仓唯一允许的一处）——
  `git grep -n -E '1\.0 / g|1 / g' -- '*.py'` 的原始输出就是这个；
  更宽的 `-E '1\.0 / [a-zA-Z_]'` 会多出 `bg.py:92`（`gamma_of` 的 `1.0 / v`，另一个方向）
  与 3 处测试里的定义断言。
* ⚠ 教训：注释里**提到**那个字符串也会进 grep（第一版改完还剩 4 处"假命中"）。提法改成描述
  （「倒数写法」），别把被禁的字符串原样写进注释。

### 42.2 `PlaneGrid` 的命名陷阱：`dv ≡ β`、`bc ≡ ginv`

`dv`/`bc` 是图1（ΔV–BC 平面）的老名字，图2 里装的却是 β 与 ginv —— 这是全仓最容易把两轴读反的
地方（`make_grid(xlim, ylim, dv_step=req.beta_step, bc_step=req.ginv_step)`）。处理：

* `spec.PlaneGrid` 类 docstring 里加了**对照表**（图1 语义 / 图2 语义两列）+ 语义说明；
* 给只读别名 `PlaneGrid.beta`（= `dv`）与 `PlaneGrid.ginv`（= `bc`），新代码读 `grid.ginv`
  一眼就知道是轴量；
* 判据 `tests/test_grid_axis.py::test_plane_grid_axis_aliases_match_the_legacy_field_names`
  把别名**同一个元组对象**、字段名、`cells` 行主序一起钉住。
* `bg3d.Bg3Grid` 本来就是真名（`beta`/`ginv`/`dv`），不用改。

### 42.3 `results/fig3_cube_<弹名>_<指纹>.json` 的定性：**入库**

Lead 问它算脏文件还是交付物。定性证据（都可复核）：

| 问题 | 实测 |
| --- | --- |
| 谁写它 | `cli._fig3_cubes()` → `workflow.scan_fig3_cube()` → `fig3scan.cube_payload()`（图3 页 `/api/fig3/<tag>/layers` 的**按需缓存**） |
| 名字怎么来的 | `fig3.cube_key()`（含求解器 sha）⇒ 文件名带**指纹** `e0f46009`；payload 里的 `cube_key` 与文件名一致 |
| 内容口径 | `grid` 键 = `beta` / `ginv` / `dv`（7×7×11 = 539 工况），文件里 `gamma` 出现 **0** 次 |
| 能否重算 | 能，`python -m missile_sim --figure fig3 --fig3-cube PL-12`（冷跑约 22 s） |
| `make_dist.py --check` | **不查它**：把它挪走后 `--check` 仍退出 0（实测） |
| `make_dist.py --zip` | **硬要求**：`verify_bundle()`（`make_dist.py:763-767`）没有 cube 就 `SystemExit("分发包缺必带文件（组装中止）")`；`RESULTS_GLOBS`（`make_dist.py:121`）本来就把它列进清单；`docs/DISTRIBUTION.md:117` 也写明「带（glob）…少它 ⇒ 图层接口从 200 ms 退化成现扫几百工况」 |

⇒ 结论：它是**内容寻址的可再生缓存**，但在本仓库自己的契约里是**分发包必带产物** ⇒ **入库**，
不需改清单（已在 `RESULTS_GLOBS` 里）。**结构性遗留**：内核/场景一变，`cube_key()` 变 ⇒ 会出现
新的未跟踪 cube，旧的那份自然变成惰性文件（应用只读命中自己指纹的那份）；要不要"只留最近一份"
或让 `--zip` 容忍缺失，是 Lead 的取舍，本轮不动。

### 42.4 spike `bg3d_iso.py` 自包含 + iso 产物重出

* `figures._box_aspect()` 是 task-27 删静态 3D 预览时一起删的，spike 之前**跑不起来**。
  按 Lead 给的最小处理：**在 spike 里就地实现一份**（`spikes/bg3d/bg3d_iso.py` 顶部，
  带出处注释），**没有**把它塞回 `figures.py`（那是刚删掉的东西，而 spike 是非交付物）。
* 顺手修掉 spike 里 6 处残留的 γ 字样：两处**画到图上的** `ax.set_ylabel("γ [kg/m²]")`、
  一处子图标题「β–γ 平面」、注释/docstring/argparse 描述，以及一处**假读数** ——
  打印把 `ginv=0.0176` 当 γ 用 `.1f` 格式化成 `γ=0.0`，看着像"γ 归零"。现在是
  `ginv=0.0176（γ=56.8）`。
* 重出 iso 产物：`out/iso/iso_report.json` 里 `gamma` 出现次数从 2 处（旧的 `limits.gamma` /
  `dv_dependence[*].gamma = 56/92`）变成 **0**，`dv_dependence` 现在记 `ginv = 0.0176 / 0.0108`；
  5 张入库 PNG 也随之更新（轴标签）。
* ⚠ 重跑会多出 13 个「不入库」产物（`iso_surfaces.json` 2.1 MB + `v1/v2/v5/v7` 的 PNG 与全部
  PDF/SVG，共 ≈13 MB）—— 按 `spikes/bg3d/README.md` 早就写明的约定**删掉**，
  只留 5 张取证 PNG + 2 个 JSON；`-k bg3d_spike` 里
  `test_in_repo_flags_match_git_and_cover_five_of_seventeen` 会把 `in_repo` 标记与
  `git ls-files` 双向对齐，删错/留错都会红。

## 43. 首页那张图：**形态漏重出**的事故、修复与新闸门（Lead 2026-10-04 验收未通过 → 已修）

### 43.1 缺陷：同一张图有**两个文件**，首页贴的是另一个

用户打开 8765（v8 解包版）看到图2 **还是旧 γ 轴**（标题「vs γ（转向损失）」、纵轴
`γ [kg/m²]`、脚注「γ ∝ 1/β，这族线是双曲线」）。不是缓存、不是没重启：

| | 文件 | 谁在用 |
| --- | --- | --- |
| 扫描形态 | `figures/fig_bg_plane_default.*` | 提交后那一路（四块按钮 / `?tag=` 回放） |
| **静态形态** | `figures/fig_bg_plane_static.*` | **首页无输入时直接贴的那一张**：`webui_static/index.html:86` 硬编码 `<img src="/figures/fig_bg_plane_static.png">` |

换轴那天只重出了 `_default`（10-04 16:02 的件，SVG 里 `ginv` 出现 11 次），
`_static` 还是 10-03 13:07 的旧件（`ginv` **0** 次）—— **用户在浏览器里看到的、和我验的，
不是同一份文件**。我回报里那个"包内 PNG sha256 eb41f20a"是 `_default` 的，证据是真的，
但**验错了对象**。

⚠ **三个验收全从这儿漏过去**：HTTP 200、文件字节数、包内探针"页面引用的资源全部 200" ——
它们**只证明"文件在"，不证明"内容是新口径"**。这条要当判据用（见 43.4）。
⚠ 更根本的一条：**"记得重出另一个形态"是人工承诺**。旧 `AGENTS.md` 的产物刷新清单只写了
`--figure bg --tag default` 一条 —— 这就是翻车的直接来源（见 43.3 的处置）。

### 43.2 修复：重出两个 `_static` 变体（mtime + sha 对照）

| 文件 | 旧（10-03） | 新（10-04） | 说明 |
| --- | --- | --- | --- |
| `figures/fig_bg_plane_static.png` | `134b5808` 641,623 B | **`8e903665` 701,988 B** | 首页贴的那张；轴标 `ginv = 1/γ　[m²/kg]　转向能力 →（越大越好）` |
| `figures/fig_bg_plane_static.svg` | `adec6ef5` 276,889 B | **`4ec812df`** | 文字在**注释**里（`svg.fonttype='path'`，`<text>` 元素数 **0**） |
| `figures/fig_bg_plane_static.pdf` | `beaf5903` 121,955 B | **`cb557693`** | |
| `fig_isotime_plane_static.{png,svg,pdf}` | `01ee99fb` / `6b1ac1ed` / `c7134175` | **逐字节不变** | 图1 与换轴无关；重出后同字节 ⇒ 没被带坏 |
| `fig_bg_plane_default.*` / `fig_isotime_plane_default.*` | 10-04 16:02 / 14:49 的件 | **逐字节不变** | 重出后同字节 ⇒ 本来就是当前口径 |
| `results/bg_static.json`、`bg_static_points.csv` | 10-04 14:49 | 重出 | 里面的网格列随之更新 |

**用的命令**（唯一入口，见 43.3）：
`python scripts\refresh_products.py` —— 它按顺序跑 5 步（图1 default / 图1 static /
图2 default / 图2 static / 图3+沙盒数据），刷完自己跑 `-k page_assets`，不过就非零退出。
字节可复现：`_default` 与 `_static` 各连跑两轮，**12 件 sha256 全不变**（见 43.5 的表）。

### 43.3 处置"人工承诺"：产物刷新收成一个入口

`scripts/refresh_products.py`（**唯一入口**）：
`--list` 列步骤、`--check` 只自校验、`--only <step>` 调试单步。
为什么不改 CLI（`--figure bg` 顺带出两套）：`--figure X --tag Y` 是"出一个形态"的**原子动作**，
WebUI 后台任务、`?tag=` 回放、CLI 别名（`--figure all` = `four`）都建在这个语义上，
把它改成"一次出两套"会牵动那些路径与产物命名；而**脚本入口能多做一件事**：
刷完**自校验**（跑判据，不过就非零退出）—— 这正是这次缺的。
`AGENTS.md` 的"改完求解器后重新生成正式产物"**只剩这一条**，并写明首页贴的是 `_static`。

### 43.4 新判据：`tests/test_page_assets.py`（10 项，0.3 s）

四层，缺一层就还会漏：

1. **页面引用层**：`webui_static/*.{html,js,css}` 里每个 `/figures/<name>` ⇒ 必须存在、
   且（在 git 工作树里时）**git tracked**；
2. **名单层**：`figures/` 里**所有** `fig_bg_plane_*` / `fig_isotime_plane_*` 变体逐个查：
   2 图族 × 2 形态 × 3 格式齐不齐、入库没有、**轴口径**对不对（β–ginv 图必须有
   `ginv = 1/γ`、不许有旧轴注记 `γ [kg/m²] 转向损失` / `转向损失 →（越小越好）`；
   图1 不许出现 γ/ginv 任何字样 —— 出现即说明两张图的轴注记被串了）；
3. **成对层（这条才是漏重出变体的直接闸门）**：同一张图的 `_default` 与 `_static`，
   轴标签必须**逐字相同** —— 基准是 `figures.py` 里的轴标签常量（唯一出处）：
   图2 = `XLABEL_BG`/`YLABEL_BG`，图1 = `XLABEL`/`YLABEL`，**去空白后**在 SVG 里逐字比对
   （SVG 注释里全角空格会被后端规范成普通空格）。比 mtime 靠谱：mtime 只说"动过"。
   ⚠ 判据**不**拿「双曲线」「转向损失」当红线 —— 新图的脚注里合法地留着它们（讲旧口径那一段）；
   红线只钉**轴标签常量**与旧轴注记。
4. **反例层**：把 10-03 那份静态图的旧文本（含旧轴注记）喂给检查函数必须报红 ——
   防止上面那些"必须过"的断言只是因为检查函数恒返回空表。

**反向演练（真文件，逐字节）**：把 `git show HEAD:figures/fig_bg_plane_static.svg`
（`adec6ef5`，旧件）写回磁盘 ⇒ `-k page_assets` 变红 **3/10**：
`test_every_bg_plane_variant_is_on_the_new_axis`（`['转向损失 →（越小越好）', "缺少新轴标记 'ginv = 1/γ'"]`）、
`test_two_forms_of_the_same_figure_share_the_same_axis_labels`（`fig_bg_plane_static.svg` 的纵轴标签
对不上 `ginv = 1/γ…`）、`test_page_referenced_bg_figures_pass_the_axis_gate`；
把新件写回 ⇒ **10/10 绿**。

### 43.5 同类排查：还查了哪些、结论

* **页面引用只有首页两张 static**：扫 `webui_static/` 全部 `.html/.js/.css`，
  `/figures/...` 只出现在 `index.html`（`fig_isotime_plane_static.png` 与
  `fig_bg_plane_static.png`）；其他引用都是 `/static/*`（同目录自产）与 `/api/*`。
* **图3（`/fig3`）与图4（`/fig4` 沙盒）页面不贴任何 `/figures/` 图**：它们是纯交互页，
  数据走 `/api/fig3/*`、`/api/sandbox//api/viewer3d/*` → `results/*`；那两条链路另有判据
  （图3 立方体**指纹**判据、`-k sandbox`/`-k viewer3d`），本轮不受换轴影响。
* **没有孤儿产物**：`figures/` 12 件逐个都在 `make_dist.py` 的必带清单里，
  清单里也没有"提到但不存在"的文件。
* **`figures/` 里没有第三种形态**：只有 `_default` / `_static`（`*_web*` 是网页副产品，不入库）。

### 43.6 验收证据怎么取（Lead 定的规矩，写死在这）

**证据必须从用户实际入口取**：首页/主界面要**带 URL 与页面上下文**，
不许用"我自己挑一个文件 URL 打开"的截图冒充"页面没问题" —— 本轮就是
"验证目标由验证者自己选 ⇒ 永远能挑到一份对的"。

本机没有连接可自动化的 Chromium（`bsk browsers` = no browsers connected），拿不到带地址栏的
页面截图，所以退一步取**服务端真实响应**（同一入口的字节）：
`GET /` → HTML 里图2 卡片是 `<section class="card" id="fig2"><h2>图2 · β–ginv</h2>
… <img class="static" src="/figures/fig_bg_plane_static.png">`；
`GET /figures/fig_bg_plane_static.png` → **200 / 701,988 B / sha256 `8e903665…`**，
与磁盘那件**逐字节一致**（旧件是 641,623 B / `134b5808…`）。取证件在
`.tmp_test/evidence/`（`home_fig2_card_served.png` + `evidence.json`，gitignored）。
⚠ 这条**不算**页面截图 —— 页面级截图仍需一个连着的浏览器（或用户自己截）。

### 43.7 两件如实记录

* **偶发写失败**：`figures/fig_bg_plane_default.svg` 与 `fig_bg_plane_static.png` 各报过一次
  `OSError: [Errno 22] Invalid argument`（matplotlib `to_filehandle` → `open(fname,'wb')`），
  之后同一步连跑 3 次全绿、12 件哈希不变 ⇒ 记成偶发（未复现，别当已修）。
* **我误杀了一次 8765 上的 v8 进程**：清残留 python 时把它的 pid 当成了自己起的临时 webui。
  已按原命令行（`app\python\python.exe run_ui.py`，工作目录 = `app\`）重启，
  8765 已恢复（`/` 200、`fig_bg_plane_static.png` 仍是旧件 641,623 B —— 与 Lead 说的
  v8 现状一致，由 v9 重打解决）。**没有写 `E:\导弹包线图-dist` 树里的任何文件。**

## 44. 图3 三维页面：轴重排（ΔV 横轴）+ 三轴自适应 + 角部"四分之一球"光晕（2026-10-04，worktree `E:\导弹包线图-ginv`，分支 `fig3-axis`，基线 `ea35d8b`）

用户口径（五条，缺一条就要重做）：① 横轴 ΔV；② 纵轴 β；③ 第三轴 **1/γ** 摆在正视图里
**看不见的那条底面轴**上；④ **三根轴都像图1/图2 那样自适应**（不许写死区间）；
⑤ 用 **红/绿**分别标"差角/好角"，不是死板区域涂色，而是由红绿各自向白底渐变的
"**四分之一球**"光晕。

### 44.1 落地的是什么

* **轴摆位**：`FIG3_AXIS_ORDER = ("dv","beta","ginv")` + `FIG3_AXIS_ROLES = ("x","y","z")`，
  响应里每根轴带 `role / slot / edge / better`；`fig3.js` 的 `axisSlots()` **缺 `role` 直接抛**
  （不许靠轴名猜），刻度棱按 role 取 `TICK_EDGE = {x:[u,-0.5,-0.5], y:[-0.5,u,-0.5], z:[0.5,-0.5,u]}`。
  相机在 (+x,+y,-z) 象限 ⇒ ΔV 在屏幕上是**从左往右**、第三轴投影最短
  （判据：`|ginv| < 0.7·min(|dv|,|β|)`）。
  ⚠ **Lead 给的"棱名"与"棱坐标"不能同时满足**：按坐标落地，棱名当参考；这一条要在汇报里点名。
* **三轴自适应**：`figures.fig3_axes(rows_)` 是**唯一出口**（ΔV 走图1 的 `_one_axis(...,"x")`：
  11 弹池 803.731~1116.277、单弹 ±12 m/s；β/1γ 走图2 的 `bg_axis`：2500.003~3750.900 /
  0.010066~0.019594）。`fig3.DV_LIM` **已删除**、`fig3scan.DEFAULT_DV_LIM = None`、
  `--fig3-dv-lim` 不传就是自适应。**网格与页面必须都从这里取**，否则"扫的范围"与"画的范围"分叉。
* **光晕**：好角 = 三轴都取最大的角 `(0.5,0.5,0.5)`、差角 = 三轴都取最小的角；相机朝 (+x,+y,-z)
  ⇒ 朝向相机的**背面**正好三块（**x=-0.5 / y=-0.5 / z=+0.5**），两个角各落在其中两/一块面上
  ⇒ 一角一团（若按"所有面"画，好角就只剩一块面、差角三块，两团会不对称）。
  纯函数 `w = (1-d/R)^1.6`（R=0.92）、`c = mix(base,bad,wb) → mix(c,good,wg)`、
  `alpha = 0.42·max(wb,wg)`；`fig3.js` 的片元着色器与 `haloColorAt()` **同一公式**，
  三块面**先画**且 `depthMask(false)` ⇒ 压在所有散点之下。
  颜色全从响应的 `colors.halo` 取，页面**零 `#rrggbb`/`rgb(` 字面量**。
* **`fit()` 系数 0.80 → 1.10**（本轮唯一"看起来变了"的视觉改动，理由是可读数）：
  0.80 把立方体的角推出画布，实测 **911×812 画布上只剩 11/25 个刻度数字可见**（9 个 ΔV 刻度被裁掉）；
  1.10 在 911×812 / 823×706 / 1243×706 / 1600×900 四种画布下都是 **25/25**。
  判据从 `fig3.js` 源码里读系数并同时要求 `≥1.0` 与 25/25（反证：改回 0.80 立刻红）。

### 44.2 真浏览器取证（本机 Edge 154，dpr 1.25，临时端口 8781）

* 刻度落点：用 `projectToScreen` 预测 25 个刻度的 CSS 位置，再到截图里找最近的暗像素团重心 ——
  在画布内的刻度偏差 **≤3 px**（0.0196：预测 (233,709) / 实测 (232,709)），**25/25 全在画布内**。
* 光晕：好角一带像素均值 (240.9,243.8,244.0)、差角一带 (246.7,240.9,241.5)，底色 (247,248,249)
  ⇒ **好角偏绿（R-G=-2.9）、差角偏红（R-G=+5.8）**；逐点核对（反投影 + 按 draw 顺序折
  `base+α·(c-base)`）在没有被面板盖住的点上**差 ≤3/255**。低不透明度是设计值。
* 反证演练（`.tmp_test/drill_counterproof.py`，改完按字节还原、`git diff` 为空）：
  `FIG3_AXIS_BETTER["dv"]="low"` ⇒ 3 条红；`FIG3_AXIS_ORDER` 换回 `("beta","dv","ginv")` ⇒ 2 条红；
  `fit` 0.80 ⇒ 1 条红。

### 44.3 遗留（都不是本轮引入）

1. `fit()` 之后立方体最远的角仍可能贴边（旧相机 0.80 下就已有 2 个角出界）——现在**刻度**全可见，
   但"盒子铺满画布"这个 2026-10-02 的视觉口径没跟着改。
2. 页面两块半透明面板（`#hud` `rgba(247,248,249,.74)`、`#side` `rgba(255,255,255,.78)`）会盖在角部
   光晕上：默认视角下"好角"在左上方、正好压 `#hud` 底下 ⇒ 想看绿色那团要把窗口拉宽，
   **不要**为此调相机默认角（`az=-1.25 / el=0.34` 是 2026-10-02 定的正视图口径）。
3. 旧指纹立方体产物 `results/fig3_cube_PL-12_e0f46009.json` 已 `git rm`，新产物
   `results/fig3_cube_PL-12_f7f5c3a1.json` 已重出（`--fig3-cube PL-12`，退出码 0）。

## 45. 图3 光晕改成六块面 + chrome 紧贴左右（Lead 复核 + 用户现场口径，2026-10-04 第二轮，分支 `fig3-axis`）

第一轮提交 `5ee2bd4`（基线 `ea35d8b`）之后 Lead 独立复核，提了两件事；本轮**只加新提交、不改 `5ee2bd4`**。

### 45.1 Lead 抓到的缺陷：光晕只画了三块背面 ⇒ 两个角不对等

第一版按"相机方向的背面"只画 **x=-0.5 / y=-0.5 / z=+0.5** 三块，于是
**好角 `(0.5,0.5,0.5)` 只被 1 块面共用、差角 `(-0.5,-0.5,-0.5)` 被 2 块共用** ⇒
用户要的"红/绿两个角对等"在**结构上**就不成立（肉眼就是红实绿淡）。

* **修法**：`halo_contract()` 改成**六个面全画**（每个 slot 都 `for at in (-0.5, 0.5)`）⇒
  **每个角恰好被三块面共用**（8 角 x 3 = 6 面 x 4）。响应新增 `face_count` 与
  `faces_per_corner = {'good':3,'bad':3}`；`haloParams` 把 `facesPerCorner` 转给前端。
  `haloBuffers()` 本来就按面通用生成 ⇒ 36 顶点 / 36 索引 / 一次 `drawElements`。
* **六面之后 alpha 必须整面一致（这条是数学，不是审美）**：好角 =「2 近面 + 1 远面」、
  差角 =「2 远面 + 1 近面」，只要按远近给两档 alpha，两个角的合成结果**不可能**相等
  （远面被立方体自身挡住/衰减）⇒ 不分层，改成整面统一再降总强度：
  `FIG3_HALO_ALPHA 0.42 -> 0.32`，角峰 `1-(1-0.32)^3 = 0.686`（≈ 旧红团的 `1-(1-0.42)^2 = 0.66`）。
* 新增两条判据：`test_fig3_halo_covers_all_six_faces_so_both_corners_are_shared_by_three`
  （`face_count=6` + `faces_per_corner`）与 `test_fig3_halo_every_corner_is_shared_by_three_faces`
  （逐角数面、两角面集合不相交、**角端点颜色**：面里等于某角的顶点，`haloColorAt()` 必须等于该角 RGB、
  alpha 整面一致）。node 自检里加 ③b/③c（从**真实缓冲区**数 `goodFaceVerts/badFaceVerts` 必须 3/3）。

### 45.2 用户现场口径：窗口打开时左图例/右色标"向内收窄"

原话："窗口打开后左侧图例与右侧颜色刻度会向内收窄的动画不在预期之内，紧贴左右即可。"
根因三条（全在 `fig3.css`，共用的 `app.css` 一个字没动）：

1. `app.css` 的**元素选择器** `main{max-width:1100px;margin:0 auto;padding:18px 24px 60px}`
   也套在 `/fig3` 的 `<main class="mainview" id="main">` 上 ⇒ 画布列被封顶 1100 并居中：
   窗口越宽两侧留白越宽，贴画布边的 chrome 就往中间收（就是那点"向内收窄"）。
   修：`.mainview{height:100vh;padding:0;max-width:none;margin:0}`（`fig3.css` 后加载，单类选择器够赢）。
2. `#side` 旧骨架同时给 `right:12px` 与 `bottom:12px`，媒体查询又补 `top:10px` ⇒
   绝对定位同时拿到 top+bottom、高度 auto ⇒ 色标面板被**拉成一整屏高**的白板。
   修：`#side{position:absolute;right:10px;top:10px;bottom:auto}`。
3. `@media (max-width:900px){#side{position:static}}` 让窗口跨 900 px 时色标先在右上、
   再退成行内块、再弹回去 —— 删掉。窄窗口（含 `.rail` 抽屉态）**不改锚定**，
   退回既有的"抽屉压在画布左侧 chrome 上"的骨架级取舍。

实测（真浏览器 1680x950 ⇒ 视口 1658x812 CSS / dpr 1.25，量法 `.tmp_test/probe_chrome_edges.py`）：

| 量 | 修前 | 修后 |
| --- | --- | --- |
| 色标右边缘离窗口右边 | 112.0 CSS | **10.4 CSS**（= right:10px + 边框） |
| 图例最左非底色像素离画布左边 | 119.2 CSS | **17.6 CSS**（= left:12px + padding:6px） |
| 色标面板尺寸 | 208 x 整屏高 | 208 x 288 CSS |
| 画布 CSS 宽 | 1100（被封顶） | **1302**（铺满轨道右侧整列） |
| reload 后两帧（+0 s / +3 s） | —— | sha256 相同（`d903316d…`）⇒ 载入后无位移 |

25 个刻度在 1302x812 画布上仍是 **25/25 全在画布内**（`.tmp_test/tick_landing.py`，偏差 ≤8 device px）。
新增判据 `test_fig3_chrome_hugs_the_window_edges_at_every_width`（CSS 文本级：`.mainview` 必须
`max-width:none; margin:0; padding:0`；`#side` 必须锚 right+top 且**不带生效的 bottom**；
任何 `@media` 里不许把 `#side`/`#legend`/`.mainview` 改成 `position:static` 或塞回 1100 封顶；
`#legend` 必须 `left:12px`）。

### 45.3 量具本身修对了（第一轮的"两角像素数字"不可信）

第一轮给的"好角像素均值 (240.9,243.8,244.0) / 差角 (246.7,240.9,241.5)"只是**方向均值**，
Lead 口径是"别再只给方向均值"。本轮 `.tmp_test/probe_two_corners.py` 直接用
**合成不透明度** `A = (px-base)·u/|u|^2`（`u = corner-base`，逐通道都必须朝该角移动，否则遮挡面板
的亮像素会伪装成小正值 —— 第一轮就是这么读出 "A≈0.03" 的假象），再用 `|A - blur(A)| < 0.06`
只留**成片渐变**的像素（把轴刻度字/母线/散点这些"角色同色的细笔画"挡在外面，否则峰值会落在刻度字上）。
结果（画布 1302x812，量法里把 `#hud`/`#side`/`#legend` 的像素遮掉）：

| 视角 | 好角（绿）A 峰 | 差角（红）A 峰 | 比 |
| --- | --- | --- | --- |
| 默认 `az=-1.25 el=0.34` | 0.492 | 0.498 | **0.986** |
| 自动旋转约 4 s 后 | 0.515 | 0.469 | **1.099** |

即两团**可见强度差 ≤10%**（理论角峰 0.686）；转过角度后峰值位置正落在肉眼看到的团心（绿右上、
红左下），另一角在该处 **A≈0**（不串色）。⚠ 半高团**面积**不可比（透视把两侧压得不一样、又被遮罩
切掉一部分），能比的是**强度**。截图：`.tmp_test/fig3_six_default_canvas.png`、
`.tmp_test/fig3_six_rotated_canvas.png`（另有 `_page.png` 两张整页图；旧的 `fig3_page_after_fit.png`
等是**满幅修复之前**的 1100 宽布局，别再当本轮证据）。

### 45.4 自检数与反证

* `python tests\run_tests.py -k fig3` **72 / 0**、`-k webui` **81 / 0**、全量 **543 / 0**（详见提交说明）。
  计数变了 ⇒ `python make_dist.py --sync-docs`：仓库全量 **543** - 46 = 包内 **497**；
  包内实跑应为 **490 通过 / 0 失败 / 7 跳过**（`-k dist_manifest` 5/5 复验过）。
* `.tmp_test/drill_counterproof.py` 现在 **7 例**（A~G），每例改完立刻按字节还原（`git status` 干净）：
  A `FIG3_AXIS_BETTER["dv"]="low"`（1 通过/4 红）、B 轴顺序回退 `("beta","dv","ginv")`（41/2）、
  C `fit` 1.10->0.80（0/1）、D 光晕退回"只画背面三块"（**2/3**，诊断里 `faces:3`、
  `goodFaceVerts:1`、`badFaceVerts:2`、`contractFacesPerCorner {'good':1,'bad':2}` —— 正是 Lead 抓到的缺陷）、
  E 撤 `.mainview` 满幅、F `#side` 改回 `right:12px; bottom:12px`、G 塞回
  `@media (max-width:900px){#side{position:static}}`（E/F/G 三条都让 chrome 判据当场红）。
* ⚠ `fig3.css` 的注释里**不许出现 markdown 星号**（`test_fig3_frontend_has_zero_color_literals_and_light_theme`
  会扫 `fig3.html/css/js`）—— 本轮先在 CSS 注释里写 `**…**` 中了一次，已全部改成普通文字。

### 45.5 这一轮剩下的

1. `fit()` 之后立方体最远的角仍可能贴边（旧账，本轮没动）；"盒子铺满画布"这个 2026-10-02 口径
   与本轮"chrome 紧贴左右"没有冲突，但**列宽一变**（轨道展开/折叠、窗口宽度）都会让盒子重新适配。
2. 窄窗口（<900 px，`.rail` 抽屉态）下抽屉会压住画布左侧的 `#hud` —— 骨架级取舍，本轮不改；
   用户口径是"图例/色标紧贴左右即可"，宽窗口已满足。
3. 第二轮的两张截图仍是**手动**点"自动旋转"取的（`browser_interact` 没有拖拽动作 ⇒ 转过的角度
   靠 `t x 0.35 rad/s` 估、不能当精确相机）；量强度时用的"遮 chrome + 只留成片渐变"这套口径
   已写进 `probe_two_corners.py`，下次复核直接复用。

## 46. 许可从 MIT 改成非商用（PolyForm Noncommercial 1.0.0）（2026-10-04，worktree `E:\导弹包线图-oss`，分支 `license-nc`，基线 `1dabc4a`）

**用户口径（直接指派，绕开当轮排班）**：「目前开放的（包括之前给的参考样例 Statshark）精度都没我们高，
我怕有居心叵测之人去卖这个服务。」⇒ 要拦的是"**拿这套东西当服务卖钱**"，**不是**"被人拿去研究/学习/改着玩"。

**拍板**：`LICENSE` = **PolyForm Noncommercial License 1.0.0**（SPDX `PolyForm-Noncommercial-1.0.0`），
官方英文正文**逐字未改**，顶部 3 行归属 + `Required Notice:` 行。它是一份 **source-available**
（**不是** OSI 认可的开源许可）的许可：自用 / 学习 / 私人研究 / **非商业**分享都允许，
**一切商业用途禁止**，**商用需事先取得书面授权**。
⇒ **§31.1 的"MIT 落地"记录已作废、保留为历史**；§24 里"推荐 MIT"的论据同样作废。

**为什么不用别的**：GPL / AGPL 管的是"分发与衍生作品的许可传染"，**管不住"自己拿去卖服务"**
（AGPL 只要求回馈源码，不禁止收费）；自定义条款得由律师写；PolyForm 是现成的
"源码公开 + 禁止商用"标准文本（含专利授权、32 天整改期、`Required Notice:` 归属），
同系列还有 Small Business / Internal Use 等，将来要放宽只需换那一份文本。

**落地清单（一次提交，分支 `license-nc`）**：

| 文件 | 改了什么 |
| --- | --- |
| `LICENSE` | MIT 正文 → PolyForm NC 官方全文（4946 B，LF，逐字）+ 归属行 |
| `README.md` | §9.5 改成**许可中文要点表**（允许 / 禁止 / 商用授权 + "非官方译述，冲突以英文原文为准"）；"许可覆盖不到的东西"独立成 **§9.6 第三方组件与游戏数据**（PSF / numpy / matplotlib / OFL / Gaijin 义务照旧） |
| `pyproject.toml` | `license = "PolyForm-Noncommercial-1.0.0"` + `license-files = ["LICENSE"]`；**刻意不加** `License ::` classifier（PolyForm 没有一一对应的） |
| `CONTRIBUTING.md` §7 | 按 PolyForm NC 分发 + 一句"商用需事先书面授权" |
| `docs/DISTRIBUTION.md` | 「许可与分发边界」重写（非商用口径 + 两个边界表 + `app/LICENSE` 随包）；产物结构树加 `LICENSE` 一行；顺手把"自检 461 项"那行**手写数字**改成指向 `--sync-docs` 生成块 |
| `docs/OSS-LICENSE.md` | 新增 §0.5「为什么从 MIT 改判」+ §4「换许可动了哪几处」；§1–§3 三选一对比保留为历史 |
| `docs/OPENSOURCE-READINESS.md` | §5 加改判声明；§1 / §3 / §5 / §6 / §7 / §9 里的状态行改成 PolyForm NC（对比表保留为历史） |
| `docs/RESTART-PLAN.md` §13.6 | "候选排序"那条加 2026-10-04 补记（结论作废） |
| `packaging/README.app.md` / `packaging/使用说明.txt` | 收件人口径**先说许可、再说游戏数据边界** |
| `make_dist.py` | 根 `LICENSE` → 包内 `app/LICENSE`（与 `app/README.md` 同层）+ 登记 `REQUIRED_IN_BUNDLE` + 产出规则；启动横幅加"非商用许可"两行 |
| `scripts/publish_github.ps1` | 步 4 的注释改成 PolyForm 口径（`License :: Other/Proprietary License` 最接近，但会丢掉"非商用"）；`-License` 帮助补一句"本仓库自带 LICENSE，默认 `None` 就是保持原样" |
| `tests/test_license.py`（**新增 4 项**） | 正文判据 + **反证**（把 MIT 正文喂进检查函数必须报红）+ 文档口径 + 第三方义务 |
| `tests/test_dist_manifest.py`（**新增 1 项**） | `LICENSE` 必须在必带清单里且有产出规则 + `pyproject.toml` 表达式同口径 + 反向演练（改名必被点名） |

**判据 / 反证**：`python tests\run_tests.py -k license`；把 `LICENSE` 换回 MIT 正文 ⇒ **判据变红**
（实测见提交说明）。**包内**那份由同一个 `test_license.py` 盯（包内 `ROOT = app/`，读 `app/LICENSE` +
`app/README.md` + `app/使用说明.txt`），组装脚本另外新增"必带 `app/LICENSE`"一条 —— 漏拷会在组装期炸。

**遗留（如实记）**：`docs/OSS-LICENSE.md` §1–§3、`docs/OPENSOURCE-READINESS.md` §5、`docs/RESTART-PLAN.md`
§13.6 与本节里**仍出现 MIT** —— 这些是**明确标注的历史决策记录**（属允许的例外）；
`scripts/publish_github.ps1` 的 `-License` 枚举里也仍有 `'MIT'`（那是脚本给**别的**项目用的能力，
不是本项目的许可声明）。

## 47. 许可口径再变：从"禁止一切商用"改成"禁止闭源商用"（2026-10-04 第二轮，分支 `license-nc`，**未提交**）

**Lead 转述的用户口径**：「**商用可以，但不许闭源**」—— 也就是 copyleft 方向（AGPL-3.0 / GPL-3.0 一类），
**不是** §46 里那份 PolyForm Noncommercial（一刀切禁一切商用）。⇒ **§46 的许可选型作废（保留为历史）**；
Lead 正在给用户列选型对比（AGPL-3.0 / GPL-3.0 / AGPL+商业授权双许可 / SSPL / BSL-1.1 / FSL-1.1 /
Elastic 2.0 / PolyForm NC / Prosperity 3.0），拍板后由 Lead 给官方正文来源（URL 或 SPDX 标识 + 版本号）。

**本轮处理（全部**未提交**）**：
* `LICENSE` **已还原成仓库里上一版的宽松许可正文**（= HEAD 原样；工作树里不留任何"看起来已经定了"的正文）。
  写好的 PolyForm 草稿挪到仓库外：`E:\导弹包线图-license-drafts\polyform-noncommercial-1.0.0.LICENSE.txt`。
* **与选型无关的部分已经落地（在工作树里，未提交）**：`make_dist.py` 把根 `LICENSE` 拷成包内 `app\LICENSE`
  + 登记进 `REQUIRED_IN_BUNDLE` + 加产出规则 + 启动横幅改成中性口径（"本包带许可正文…条款以该文件为准"）；
  `tests/test_license.py` 改成"正文必须存在、够长、**不是 MIT**（选型落地前这条**故意红**）、
  面向使用者的文档不许再声称 MIT、第三方义务不被吃掉"，反证层（MIT 正文喂进去必红）照旧；
  `tests/test_dist_manifest.py` 的新判据改成与选型无关（`LICENSE` 必带 + 有产出规则 + `pyproject.toml`
  有 `license` 表达式），协议名等 `_CHOSEN_MARKERS` 拍板后再填。
* **按"禁止一切商用"写的草稿仍留在工作树里、但顶部加了"选型未定"横幅**（拍板后一次性重写）：
  `README.md` §9.5/§9.6、`docs/DISTRIBUTION.md`「许可与分发边界」、`packaging/README.app.md`
  （= 包内 `app/README.md`）、`packaging/使用说明.txt`（= 包内 `app/使用说明.txt`）、
  `scripts/publish_github.ps1` 的 classifier 注释、`docs/OSS-LICENSE.md`、`docs/OPENSOURCE-READINESS.md`、
  `docs/RESTART-PLAN.md` §13.6。
* 该轮的实测：在 `LICENSE` 还是 PolyForm 草稿时跑过**全量自检 548 通过 / 0 失败**（新增 5 项判据），
  并用 `python make_dist.py --sync-docs` 把 **548 / 502** 写进 `docs/DISTRIBUTION.md` 与
  `packaging/README.app.md` 的生成块（计数与选型无关，仍然有效）。改成"不是 MIT"口径后
  `-k license` 预期 **4 通过 / 1 失败**（失败的那条正是"正文还没换"，选型落地即转绿）。

## 48. 许可定稿：AGPL-3.0-only（2026-10-04 第三轮，分支 `license-nc`，**已提交**）

**用户一字答复：AGPL**（要求一路收敛："怕有人拿去卖服务" → "完全非商用" → 最终 "**商用可以，但不许闭源**"）。
落地口径：**`AGPL-3.0-only`**（**`only`，不是 `or-later`** —— 版本钉死，避开"将来 FSF 新版本"的不确定性）。

* `LICENSE` = **GNU AGPL-3 官方全文逐字**：来源 `https://www.gnu.org/licenses/agpl-3.0.txt`
  （34,523 B / 661 行 / LF），只加**首行** `Copyright (c) 2026 MK`；落盘 **34,546 B**、663 个 LF、
  sha256 `43b4e2a6b1160b984849dc129bd6a54e7466c90b0d0cba2dbb08d5a393ed02bf`。
  ⇒ **§46（PolyForm NC 落地）与 §47（口径改成"禁止闭源商用"）都作废、保留为历史**；
  写好的 PolyForm 草稿留在仓库外 `E:\导弹包线图-license-drafts\polyform-noncommercial-1.0.0.LICENSE.txt`。
* **为什么 AGPL**：**第 13 条 "Remote Network Interaction"** 把"通过网络对外提供服务"也算作分发
  触发点 ⇒ "拿它偷偷开个**闭源服务**去卖"这条路被堵住；同时它**不禁商用**、而且仍是
  **OSI 认可的开源许可**（用户介意"禁商用的许可不算开源"这一点：OSI 开源定义第 6 条禁止限制
  使用领域，所以 PolyForm 那种只能叫 **source-available**）。
* 元数据：`pyproject.toml` → `license = "AGPL-3.0-only"`（PEP 639）+ classifier
  `License :: OSI Approved :: GNU Affero General Public License v3`（这个 classifier 存在，
  正好也说明 AGPL 是 OSI 开源）；免安装包把正文放在 `app/LICENSE`（`make_dist.py` 拷 +
  `REQUIRED_IN_BUNDLE` + 产出规则，漏拷在组装期就炸）。
* **面向下游的中文要点**（`README.md` §9.5 + `docs/DISTRIBUTION.md`「许可与分发边界」+
  包内 `app/README.md` / `app/使用说明.txt`）：允许商用/修改/再分发；**对外分发（含网络服务）
  必须给完整对应源码**；衍生作品必须同样以 AGPL 授权、**不得闭源**；保留版权与声明；
  **无任何担保**；"想豁免 AGPL 义务做闭源商用可联系作者另行授权"。
* **覆盖范围**（写错比写漏更糟）：本仓代码 + `vendor/wt-missile/` 内核（作者自有，2026-10-01 归属确认）
  → 由本仓 AGPL 覆盖；**War Thunder 游戏数据 `vendor/wt-missile/inputs/` 不在覆盖范围内**
  （168 份 `.blk`，权利归 Gaijin，只能自用/小范围，公开集一律不带）；第三方
  （内嵌 Python = PSF-2.0、numpy = BSD-3-Clause、matplotlib/Pillow/contourpy/kiwisolver/cycler = BSD 系、
  fonttools/pyparsing/six = MIT、Noto 字体 = OFL-1.1）**全部与 AGPL-3.0 兼容**，
  聚合分发只需保留声明，**不需要改任何代码**。
* 判据：`tests/test_license.py` 的 `_CHOSEN_MARKERS` 钉 AGPL 特征串（题名 + `Version 3, 19 November 2007`
  + `Affero` + `Remote Network Interaction`），**两条反证**：MIT 正文**必红**、**PolyForm 正文也必红**；
  文档层还钉"不许出现 `MIT License` / `OSI Approved :: MIT` / `PolyForm`、必须写第 13 条"。
  `tests/test_dist_manifest.py` 钉"包内必须有许可正文"（与协议无关）。
* **不做 per-file SPDX 头**（2026-10-04 决定，控制 blast radius；法律上不必要）⇒ 记在
  `docs/OSS-LICENSE.md` §4 的"遗留可选项"。
* 该轮实测：`-k license` **5/5**、`-k dist_manifest` **6/6**、全量 **548 / 0**；
  `docs/DISTRIBUTION.md` 的旧样张（v6/v7 的 507 / 461 / 必带 35）已改成**明确标注的历史样张**
  （"数字会随判据增减，当前数字只认生成块"）。

## 49. 公网托管调研：两个参考站 + 与 sensorwhale.com 合作的尽调（2026-10-04）

- 目标（用户 2026-10-04）：像 StatShark 一样放到网站上让别人用；怕被人拿了后端闭源卖同款 ⇒ 许可已定 AGPL-3.0-only。
- 调研结论落盘：`docs/HOSTING.md`（差距 / 三种架构 / AGPL 下的合作结构 / 尽调清单 / 阶段计划）、
  `docs/REFERENCE-SENSORWHALE.md`（候选托管方事实清单：备案、架构、数据来源、产品面对照）。
- 关键事实（2026-10-04 实测）：neothunderism 的算核在**服务端 Python**（Oracle VM），其仓无 LICENSE（保留全部权利），
  只能当对拍的第二来源、且只许引用事实与数值；sensorwhale.com 的算核在**浏览器加密 WASM**（"OFFLINE · 本地计算"），
  游戏数据**运行时从公开 datamine 镜像拉**（jsDelivr + `gszabi99/War-Thunder-Datamine@<commit>`，按 commit 做版本对比），
  托管是腾讯云 + Caddy + DNSPod，备案主体是**个人（李海锐，沪ICP备2026034415号-1）**，规模 717 注册用户 / 3,454 次计算 / 在线 1。
- 产品面对照：它的"导弹计算器"是**质点比例导引近似**（487 枚弹、单次交战时历），我们是 6DOF float32 位序复原 + 
  跨弹能力包线（ΔV–β / β–γ / 三维）⇒ 互补而非撞车，精度是我们的差异化；它首页写"1:1 复刻"而页脚写"FM 数据为本地近似，
  非 datamine 原值"，营销与免责自相矛盾（照实记）。
- AGPL × 合作的红线：① 对方**原样托管**我方公开版本 ⇒ 其义务只有"向上站用户提供源码"，给一个公开仓链接即满足（最省事）；
  ② 若把引擎**集成进他们的闭源/加密产品** ⇒ 作为第三方必须公开其对应源码，除非我方（版权人）另给一份书面例外/商业授权；
  ③ 一旦收外部贡献，需 CLA 才能保住"可双许可"的自由（目前尚未收，自由还在）。
- 建议下一步：阶段 0 = 静态只读站（零算力）+ 干净历史新仓 + §13 站内源码入口；并行把 `docs/HOSTING.md` §5 的尽调清单
  发给对方（尤其 AGPL 与"个人备案不得经营性"两条）。

- **补记（同日，独立子代理复核）**：它那个"加密护城河"是纸的 —— `GET /protected/fm-core.enc`（SWEN 魔数容器）
  与 `/protected/fm-core-wasm.enc` 任何人可下载，而 **`GET /api/engine-key` 无鉴权明文返回解密密钥** ⇒ 引擎可被离线拉走。
  另外：站内**没有任何条款/隐私/robots/ICP 字样**（`/terms`、`/privacy`、`/about`、`/robots.txt` 全是 SPA 假 200），
  但 bundle 里存在 `testGaijinLogin(email,password)` 与"Gaijin 账号…绝不上传"的矛盾措辞（即在处理用户游戏账号凭据）；
  匿名访客配额 `calcPerMin=2`、证书 90 天（2026-12-20 到期）、腾讯云上海单机无 CDN、无付费入口；
  与 StatShark 对比 = 我们是"大陆单机 + 双语的复现模型计算器" vs 它"Cloudflare 全球 + 11 语言的统计对比站"。
  ☞ 完整 31 条尽调清单（A–I 组，C 组 = AGPL 硬前提）落在 `docs/REFERENCE-SENSORWHALE.md` §7；
  三条推论（加密≠保护 / 架构级不匹配 / 与之联署无合规兜底）落在同文件 §6.1 与 `docs/HOSTING.md` §2.1。
  另：用户口径"中国人自己的 StatShark"在站内 bundle 与公开检索中均**零命中**，引用前需核实（最可能在 QQ 群公告）。

- **补记（同日，neothunderism 部署/许可复核 2026-10-04 21:19–21:39）**：与 10-02 的 §上轮分析相比
  **全部未变** —— Pages 200、`apiBase` 仍 `https://150.136.64.13.sslip.io`、commit `a2c7ee60…`、release
  `2026.10.01.2`、仓库 2026-10-02 后无推送；许可**仍是无 LICENSE**（`license=null`、`/license` 404、树内零命中）
  ⇒ 保留全部权利。新增四条对我们有用的：
  ① **它的后端与我们 `webui` 同构**：标准库 `BaseHTTPRequestHandler` + `ThreadingHTTPServer` + 线程池，
     `POST /api/jobs` 回 **202 + job id**、前端轮询；请求体 ≤ 32768 B；队列满回 **400**（不是 429）——
     ⇒ 我们上服务端**不用换框架**，缺的只是配额/持久化/反代。
  ② 它的产物**只在内存**（`EPHEMERAL_RESULTS=True`、`MAX_FINISHED_JOBS=2`）且**无请求级超时** —— 我们要反过来：落盘 + 超时。
  ③ ⚠ **程序化对拍可能被它自己的部署挡住**：`POST /api/jobs` 带任何 JSON 对象体**从不回响应**（数组体却立刻 400）
     ⇒ 对拍第③步要么按公开 schema 带齐必填字段先验证能拿到 202，要么退回**用它网页 UI 人工跑工况**。
  ④ ⚠ **它没有任何免责声明**（`gaijin/copyright/trademark/disclaimer` 全站零命中）⇒ 我们**不许替它宣告**
     "数据来自游戏、权利归 Gaijin"，也不能说它"开源/可商用"；只能黑箱引用事实与数值 + 给 URL。
  另：页脚静态写 "All calculations run on this computer."，连上后端即被覆写成 "LIVE TEST / Calculations run on the server."
  （同类"文案与事实不一致"，与 sensorwhale 的"无遥测 vs devtools 上报"并列）；后端 IP 与仓库 HEAD 的 `app/*` **逐字节相同**，
  Pages 那份只是每个 LF 前多一个 CR。落盘位置：`docs/REFERENCE-NEOTHUNDERISM.md` §6 / §6.1–§6.3，
  `docs/HOSTING.md` §2 新增"后端形态"一行。

## 50. 路径 A 落地：纯静态图册（只发不含等时线的图1/图2）（2026-10-04）

- 用户口径：先只做「不含等时线的纯静态版图1、图2」（图2 = 修正后的纵轴 ginv = 1/γ）；
  **C（上云适配）暂不动**，后续在 WSL 里做。
- 新增 `scripts/build_static_site.py`：抄 `figures/` 里两个 `_static` 变体三格式 + `LICENSE`，
  同源生成亮色 landing 页；页头内核版本/工况**现读 `results/*_static.json`**；未给 `--source-url` 时
  **不写任何外链**（AGPL §13 入口留作参数，不写占位 URL）。
- **构建期闸门**（不是文档提醒）：每张卡片现读 `with_iso` / `with_scan`，为真或 `iso_levels` 非空 ⇒ 拒绝出站；
  实测两个静态产物是 `with_iso=false` / `with_scan=false` / `iso_levels=[]` / `backend=unreported|not-run`。
- 新增判据 `tests/test_static_site.py`（9 项，0.3 s）：清单恰好 8 个文件、图与仓库同名文件**逐字节相同**、
  引用全在且零第三方、可见文案无 markdown 星号、LICENSE 是 AGPL、源码链接只在给了参数时出现、
  页头元数据来自产物；**含一条反证**：把 `fig_isotime_plane_default`（含等时线）当图1 ⇒ 必抛 `GateError`。
- 真浏览器验收（本地 8790 静态服务）：图1/图2 均正常渲染，图2 图内纵轴为 `ginv = 1 / γ`、
  脚注写明「本次未跑仿真层（--bg-no-scan）」⇒ 静态版确实无等时线；产物 `build/site/`（8 文件 / 1.6 MB）。
- 发布方式：整目录丢静态 host（Cloudflare Pages 拖拽 / `wrangler pages deploy build/site` / 大陆云 Caddy）。
- 落盘：`docs/HOSTING.md` §6.0；交付线 `lastest` 仍冻结在 `c8af650`（本工作在 `hosting-research` 分支）。

## 51. 第一阶段收尾：γ 口径页 + 图内文字外移（2026-10-04）

- 用户口径：第一阶段先静态双图 + 口径文档，二阶段再做等时线结合工况的动态分析；本轮追加「图内文字描述搬到页面」与「静态形态（刚打开未输入）无基准弹、全红」。
- 口径页：`src/missile_sim/sitebuild.py` 的 `METHOD_PAGE`（**只讲 γ**：定义式 / 单位过载来历 / 面积出处 / 固有量 / 取倒数 / 派生量 Q·n*·R·β_eff / 适用边界），数字现读 `results/*_static.json` 注入，占位符残留即拒发；反向判据禁实现级内容（导引律/控制环/高抛/惯量/大气密度/推进时序/终止事件）。
- 图内文字外移（`figures-fig3` 落地）：`bg_subtitle` 只留参考工况且只给马赫数；图2 去「弹池 N 型」与「机动惩罚比 R 取 n=…G」（用户核实该表述无效，临界 G 由图上的等 n* 线读）；图下批注全部移出，文本单一出处 = `figures.PLANE_FOOTNOTES/plane_notes()`、`BG_FOOTNOTES`、`BG_READ_NOTE`、`bg_scan_def()`、`bg_scan_note()`；静态无基准弹靠显示开关 `--no-baseline`（默认 True，**不进 `engine.cache_key()`**；网页「只出图不扫描」仍保留绿标）。
- 12 件成品重出（`scripts/refresh_products.py`）：`_static` 绿点 0 处、`_default` 4 处。
- 验收：全量 **570/0**；-k dist_manifest 6/6、-k static_site 16/16（含两条反证）、-k figures_bg 20/20、-k page_assets 10/10、-k figures_repro 7/7、-k figure_labels 7/7；真浏览器实测两图（无绿点、图内无批注、页面承载全部图注）。
- 教训（写下来免得再犯）：① `README.md` 是**混合行尾**，用 `edit` 工具插一行会把同段 5 行规范化成 CRLF ⇒ `--stat` 6/5 而 `-w` 1/0；正确做法是「HEAD 原文 + 只插入那一行」（本轮已这样恢复）。② 用 `[System.IO.File]::ReadAllText` 查行尾时**必须给绝对路径** —— 否则落到进程 CWD（另一个工作树），读数全是假的。

## 52. 阶段 A：全弹池目录 + 静态可行性判定（2026-10-04）

- 用户口径：11 弹之外让用户自组对比弹池，三张图轴/点实时自适应；发布时打包全弹坐标，让静态层自己出图，图脚本只管叠等时线/面。**先静态版（A），再实时（B），最后重构动态（C）**。
- **实测**：内核预设 168 条（全是对空弹：IR 119 / ARH 49），**159 可算**（全表 2~4 s）；**不可算 9 条 = 5 个型号** = PL-15 与 AIM-54A/B/C/C+（`propulsion*` 多发动机族，权威两级公式不覆盖，`mapping.blk_metrics` 明确报错）。⚠ 用户记的「KH-31 系列」**不成立**：`kh31` 在预设表里 0 命中。
- 落地：`catalog.py`（枚举/折叠/打包/自校验，**不写物理公式**）、`solver.preset_names/preset_info`、`--catalog`、`refresh_products.py` 的 catalog 步、`tests/test_catalog.py`（6 项含四条反证）、`results/missile_catalog.json`（随包：`RESULTS_KEEP` + `REQUIRED_IN_BUNDLE` 各加一条）。
- **静态可行性**（用户直接问）：按弹池自适应缩放 ✅ 纯静态可行（几何；数据 = 随站发布的派生目录）；**现场拉 Datamine 算 ❌**（浏览器读不到本地目录、纯静态无后端；把 blk 放进站点又踩「不分发游戏数据」）；本地免安装包 ✅ 可现场重算；**等时线/面按需叠加需要后端**（阶段 C）。
- **判据口径修正（连根）**：`figures/*_web*` 与 `results/*_web*` 是 `.gitignore` 第 63~65 行**明文**的临时网页产物（应用跑一次就落一份）。旧版 `-k page_assets` 要求「figures/ 里每个图件都入库」⇒**只要有人打开过应用就永久红**，而「修」法居然是去删临时件。现在加 `_git_ignored_figures()`（`git ls-files --others --ignored --exclude-standard`），两条名单/轴口径判据都跳过被忽略的文件，并补一条反证（过滤规则不许过宽）。实测：磁盘上有临时件时 **11/11 绿**（旧口径 8/10 红）。
- ⚠ **事故与教训（2026-10-04 23:35）**：`webui-author` 为「清临时件」跑了一条把 `git status` 里所有`??` 路径 `Remove-Item` 的命令 —— 真正该清的 `figures/*_web*` **被忽略、根本不出现在 `git status`**，于是它**只能伤到别人未入库的新文件**：我 23:33 建的 `catalog.py`/`test_catalog.py` 被删。已重写并**立刻 `git add` 进索引**（已暂存的文件 `git clean` 不动）。**纪律**：① 共享工作树里禁止按 `git status`扫荡删除，禁止 `git clean` / `checkout --` / `reset --hard`；② 新文件尽早 `git add`（唯一能挡住别人`clean` 的措施）；③ 删除一律点名绝对路径、先报后动；④ 临时脚本只写 `%TEMP%`；⑤ `.tmp_test/`、`build/`、`dist/` 在 gitignore 里，`git status` 看不到它们 —— 既不会被误删，也不能靠 `git status` 清。

## 53. 静态站复发布：168/168 全可算 + 机动性能页 + 图面导出按钮（2026-12-04）

`gh-pages` 推到 `516bd62`（本次三条：`5a64c03` 内容、`10ad64e` 样式、`516bd62` 版式修复）。
线上 <https://strinova-xinghui.github.io/missile-envelope/> 与 `build/site-app` **逐字节一致**
（`index.html` / `app.js` / `app.css` / `maneuver.*` / `fig3.js` 全 SAME）。

### 53.1 发布内容

* 目录 **168 个预设 / 168 全可算**（旧的 159/9 口径作废），落地页 `README.md` 已同步改写；
* 新增**机动性能**页三块图（过载包线 / 动压↔速度高度 / 最大过载转弯轨迹），数据走 `maneuver.json|js`（各 ~927 KB）；
* 每张对比图右上角**半透明**「复制 / 导出」两个按钮（图1/图2/图3 + 机动 01/02/03，**沙盒不挂**）；
* 发布目录里旧的 `backend.js` **已删**（它是早期 full 产物残留，与 lite 零后端口径冲突；
  `sitebuild.check_release_lite` 现在返回空清单）。

### 53.2 这轮真正花时间的是两个**静默**故障（都不是报错型的）

1. **`.figtools` 的样式落在 `#region-backend` 里** ⇒ `lite` 构建整段剥掉，线上 CSS 一条都没有。
   页面照常 200、按钮照常在 DOM 里，只是没有定位也没有透明度。
2. **更根本的：`#region-backend` 那个区段本身画得太宽**（第 253~403 行）。
   它把**整段界面改版**（顶栏 / `.brandmark` / `.cardhead` / `.figbox` / `.sitefoot` / `@media` …）
   都圈了进去 —— `lite` 一剥，线上 CSS 只剩 `:root` 和骨架。截图里品牌方块与图例被放大成几个黑疙瘩。
   区段是 `eeeb52c`（等 n* 线改 2G）那次加进来的，随后 `5f27885` 把机动性能页**追加**在后面，
   于是两个里程碑之间那一大段版式全被吞掉，而**所有「文件在不在 / 字节一不一致」的验收都是绿的**。
   现在区段收窄到只含后端条与等时线两块；判据 `test_lite_build_keeps_the_layout_css` **真构建一次**，
   断言 `.topbar` / `.brandmark` / `.cardhead` / `.figbox` / `.figtools` / `.sitefoot` / `@media` 都在、
   `.backend-bar` / `.backend-modes` / `.iso-line` 都不在。

**教训**：`#region-*` 是「按行范围剥」的，它不理解语义 ——
**新内容追加到文件末尾时，很容易顺手追加进一个早已闭合不了的区间里**。
改完 CSS 必须看**构建产物**，不能只看源码；`grep -c` 一个必然存在的选择器（如 `.brandmark`）是最便宜的探针。

### 53.3 真浏览器验收（Edge `--headless=new`，iframe 里取 Blob 再解回 canvas 数色）

| 图 | 导出尺寸 | 不同颜色数 |
| --- | --- | --- |
| 图1 | 1520×840 | 120 |
| 图3（3D，canvas+标签合成） | 771×420 | 47 |
| 机动 01 | 1760×864 | 204 |
| 机动 02 | 1520×776 | 222 |
| 机动 03 | 1440×1120 | 141 |

空白 PNG 只会有 1 种颜色 ⇒ 颜色数远大于 1 就证明**不是白图**。
`fig3.js` 的 `preserveDrawingBuffer: true` 正是这条能成立的前提（去掉它三个 3D 数字会变成 1）。

### 53.4 测试

`-k figtools` **14 项**（新增）：范围（六张、`#sandboxbox` 必须不在）/ 挂载（六个宿主 + `pageBoot()` 里在 `manRender()` 之后）/
像素（WebGL 缓冲、样式内联、标签合成）/ 纪律（零第三方零网络、过 `check_app_asset`）/ 样式（右上角 + 半透明 + 悬停）/ 真构建。
其中 **5 条带反证**（把沙盒塞进清单、把 `preserveDrawingBuffer` 改 false、把 opacity 改 1 等，判据必须红）。
全量自检 **804 项：767 通过 / 37 跳过 / 0 失败**（219.7 s）。

## 54. 缩放范围收紧：图1 去掉缩放，图3 只认框线内（2026-12-04）

用户原话：「滚轮放大区域过大了，一不注意就容易在图1和3上触发缩放，去除图1缩放能力，图3严格限制在框线内」。

起因是**误触**：滚轮事件绑在整块卡片（`.figs2d-host`）上，含轴题、图例与四周留白 ——
用户想滚页面，指针一进图区就被 `preventDefault()` 吃掉滚动，图还跟着放大。

### 54.1 改法

| 图 | 改动 |
| --- | --- |
| 机动图1（过载包线） | `maneuver2d.js` 的 `zoomOf / zoomSet / zoomedProject / bindZoom / ZOOM` **整块删除**（不是留着不调用），投影回到默认那一条；`index.html` 撤掉 `man1zin/man1zout/man1zreset` 三个按钮；`app.js` 撤掉接线 |
| 机动图3（沙盒） | `maneuver3d.js` 新增 `insidePlot(svg, ev)`；wheel 与 dblclick 都**先判框线再 `preventDefault()`** —— 顺序反了等于整块宿主照吃滚动，这是这轮最容易写错的一行 |
| 机动图2 | 一直不缩放（对照图），现在三张口径一致 |

`insidePlot()` 不依赖任何 CSS 尺寸假设：`getBoundingClientRect()` + `preserveAspectRatio="xMidYMid meet"`
的等比映射把指针换成 viewBox 坐标，再与 `rectOf(VIEW)` 比。拿不到尺寸/坐标（无头环境、桩对象）时**返回 true** ——
宁可在无头环境里像以前那样能滚，也不要静默把缩放关掉。

顺带修了一件放大后才看得见的事：末端标记、引线、型号标签属于**数据**，被挂进 `#m3d-clip` 裁剪层；
抬头、轴题、图例属于**版式**，留在框外（标题本来就在框线上方、轴题在下方，一起裁就没了）。

### 54.2 判据（`-k zoom`，4 项，2 条反证）

* 图1 源码里 `M.zoomOf / M.zoomSet / M.zoomedProject / M.bindZoom / M.ZOOM` **一个都不许留**、不许有 `wheel` 监听、
  投影必须是 `M.project(...)` 那一条；页面不许有 `man1zin*` 三个 id；`app.js` 不许有 `M2.zoomSet`；
  脚注不许再承诺「滚轮缩放、拖拽平移」。
* 反证：把 `M.bindZoom = function () {};` 塞回去 ⇒ 必须红。
* 图3：`insidePlot()` 存在且按 `rectOf` 判；wheel 里 `insidePlot` 必须在 `preventDefault` **之前**；
  dblclick 有判定；降级分支 `return true`；`drawEnd(plotted,` 在裁剪层里。
* 反证：删掉 wheel 里的框线判定 ⇒ 必须红。

真浏览器实测（本机 Edge `--headless=new`，iframe 里直接派发 `WheelEvent`）：

| 检查 | 结果 |
| --- | --- |
| `MANEUVER2D.zoomOf / bindZoom` | `undefined` / `undefined`（出口真的删了） |
| 图1 缩放按钮 | 0 个 |
| `insidePlot` 图心 / 左上角 | `true` / `false` |
| 沙盒滚轮：框线外 / 框线内 | k 1 → **1**（未变、`defaultPrevented=false`）/ k → **1.568**（`defaultPrevented=true`） |
| 图1 上派发 wheel | `defaultPrevented=false`（页面照常滚动） |

### 54.3 已上线

`gh-pages` 推到 `22eabab`；`index.html` / `app.js` / `maneuver2d.js` / `maneuver3d.js` 与本地 `build/site-app` **逐字节一致**。

## 55. 静态站数据重出 + 「能否实时对齐上游」的实测结论（2026-12-04）

### 55.1 数据重出（已上线 gh-pages `480fc45`）

| 产物 | 之前 | 现在 |
| --- | --- | --- |
| `results/maneuver_envelope.json` | 2026-11-25，**104 型**、内核 sha `dad09cae…`（旧） | 2026-12-04，**109 型**（含 PL-15 族）、sha `6c2d316b…` |
| `results/missile_catalog.json` 等 6 份 | 时间戳停在 14:42 | 随 `refresh_products.py` 重出（**数值逐位不变**，只有 `generated_utc` 变了） |

机动性能那份产物**之前是陈旧的**：`maneuver.py` 在 `002ac29`（11-25）之后改过（包线改实测、去拖拽、只留左转），
而 `maneuver_envelope.json` 一直没重出 —— 页面居然还能正常显示，因为契约没变（这又是一个「看起来没问题」）。
重出后 `missiles` 从 104 → **109**（`drawable_entries()` 跟着目录长），`tracks` 仍是 1100（11 弹 × 20 高度 × 5 初速）。
成本实测 **380 s**（`maneuver.write_json()`，fast 档）。

⚠ 机动性能**不在** `scripts/refresh_products.py` 的 STEPS 里 —— 六步只刷图1/图2/图3/目录。
这次的教训：**改了 `maneuver.py` 就必须手动重出它**，没有任何自动入口会提醒你。

### 55.2 「实时对齐上游数据」能不能做（详见 `docs/STATIC-LAYER-REALTIME.md` §7）

结论一句话：**图上的坐标能实时跟；跑出来的轨迹永远跟不了。**

* **能**：ΔV / BC / γ / ginv —— 纯算子，输入只有 blkx。仓库里**早就有** `derive.js` + 同意门，
  只是被 `lite` 的两道闸关着（`region_strip` 剥 `#region-net`、`deBoot` 遇 `LITEMODE.lite` 直接 return）。
* **唯一的代码缺口**：`derive.js` 的 `stagesOf()` 明确拒绝 `propulsion*` 多脉冲族，
  而 `mapping.py` 在 `d31af18` 已经支持两族。**JS 没跟上**。（我写了个 40 行原型：PL-15 给出
  `dv=1306.36 bc=3064.0 γ=92.88 dry=119.0`，与 Python 侧逐位一致。）
* **半实时**：目录条目增删 —— 目录是构建期冻结的 168 条，上游新增型号不会自动出现；
  严格做要 GitHub API，**匿名 60 次/小时**，实测已被限流（`X-RateLimit-Remaining: 0`）。
* **不能**：等时线 / 等时面 / 任意工况轨迹 / 机动性能三块图 —— 要跑 6DOF 内核，浏览器里没有。

### 55.3 实测的数字（这一节以后被问就引这里）

* `raw.githubusercontent.com` 回 `Access-Control-Allow-Origin: *` ⇒ 浏览器跨源可读，不需要代理；
  单份 blkx ≈ 25 KB，`Cache-Control: max-age=300`。
* master 现在是 **2.61.0.64**，站上是 **2.59.0.28** 口径。
* 19 枚候选逐枚比：**18 枚逐位相同**，只有 **PL-15** 变（ΔV 889.66 → **1306.36**，BC 2664.9 → **3064.0**）。
* 全表 168 个预设逐枚比：**156 个一致、12 个变了**（PL-15 族 2 + R-60 族 6 + R-73 族 4）。
* 现拉成本：19 枚 ≈ **0.5 MB**（5 份实测 2313 ms）；扩到 168 枚 ≈ **4.3 MB**（不建议默认拉全表）。
* 版本探针只要 **10 B / 0.36 s**（`GET /master/version`）—— 足够做「上游有没有变」的轻量检查。


## 56. 版本门禁放开成「登记制」+ 静态站启用上游链接（2026-12-04）

用户指令两条：「将自研 Rust 内核的门禁去掉，同时启用静态站的链接机制确保远射性能表始终最新」；
前序口径：「只跟坐标即可」「立刻启用」「忽略版本门禁」，红线是**仓库与分发包里一个游戏数据字节都不许有**。

### 56.1 内核：白名单 → 登记制

`vendor/wt-missile/wt_missile.py`（新 SHA `fc36a52a…90b6`）：

* `validate()` 的版本白名单改成 `version not in PROFILES_BY_VERSION`；
  `default_dt()` / `scene_simulate()` 的 `client_clock` 改由 `timing_basis(version)` 决定；
* 新增 `UPSTREAM_TIMING_BASIS` / `TIMING_BASIS_BY_VERSION` / `register_version()` / `timing_basis()` /
  `preset_names_for()` / `PROFILE_OVERRIDES` / `set_profiles()`；`load_profile()` 优先吃内存 profile（不读盘）；
* `profile_support()` / `missile_class()` 改查登记表；产物身份多 `timing_basis`。
* **门是「证据溯源门」不是「兼容性门」**：0.02083 s（1/48）是从 2.59.0.28 的 ELF 逆出来的，
  所以放开后必须如实标：数据是新的、步长/调度常量仍是 .28 的取证口径（`timing_basis` 就是干这个的）。

外壳（`src/missile_sim/solver.py` / `engine.py` / `spec.py` / `catalog.py` / 新 `upstream.py`）：

* `resolve_version()`：未登记 ⇒ `SolverUnavailable`（不回落）；`version=None` 但登记过别的版本 ⇒ **告警一次**
  （`_WARNED_DEFAULT_VERSION`）——这是「注册了 2.61 却在算 2.59」唯一不静默的出口；
* `scenario_dict(version=)` → `_simulate` → `run(version=)` → `shot_from` 全链透传；`plan_ignition` 也带上
  （点火规则/发动机块名都来自 blk，读错版本 = 拿另一枚弹的点火时序解这一枚）；
* `Shot.data_version`（新字段）+ `identity(version=)[data_version]`，与内核自报 `version` / `timing_basis` **三件事分开写**；
* `engine.cache_key()` 把数据版本并进键，`CACHE_SCHEMA 7 → 8`（键语义变了）；`Engine(version=)` 进 payload；
* `catalog.SCHEMA 2 → 3`：`solver` 块多 `data_version`，上游版本的行多 `metadata_version`（seeker 等仍取自内核那版）；
  `catalog.verify()` 现在会因为 `data_version` 不符**拒收**（用 2.61 建的表不许自称 2.59）；
* `upstream.py`：`register_git_ref()` 改走一次性 `git cat-file --batch`（原来逐个 `git show` 实测 639 个文件 **294.9 s**，
  现在同一个 tag 全量 **1~2 s**；只登记 2 枚 0.45 s）；新增 `unregister()`（测试/换快照用）。

实测（本机，`MSIM_DATAMINE=E:/WT/War-Thunder-Datamine`，本地 tag `2.61.0.64`，不联网）：

| 检查 | 结果 |
| --- | --- |
| `solver.run(Scene(), missile="cn_pl12", version="2.61.0.64")` | `t_end=45.1861 / v=615.4568`，与 2.59 **逐位相同** |
| 未登记版本 `9.9.9.9` | `Shot(ok=False)` + `未登记的数据版本`，不回落 |
| 登记后不传 `version` | 默认仍 2.59，但 `RuntimeWarning` 一次（带版本名） |

判据：`tests/test_upstream.py` **11 项**（含「两版逐位相同」「catalog 不许冒充」两条真判据 + 批量取进程数反证）。

### 56.2 静态站：lite 也现拉了，但被同意门罩着

* `app.js::deBoot()` 删掉 `LITEMODE.lite` 早退；`sitebuild.PROFILES["lite"].region_strip["net"]` 只剥 `app.js` 那一处
  fetch 兜底，`derive.js` 的真实现**保留在产物里**；
* `derive.js`：`stagesOf()` 支持 2.6x 的 `propulsion<N>.impulse<M>` 多脉冲族（与 `mapping._stages_from_propulsion` 同式）、
  干重取末段 `m_end`、`DERIVE_VERSION 2 → 3`、并发上限 6、结果按清单顺序压实；
* **修掉一个静默缺陷**：真 `loadPool` 原来不带 `net` 字段，而壳判的是 `if (!res.net)` ⇒ `undefined` 为真 ⇒
  **连拉成功也被当成"本页为纯静态版：不联网"**（坐标不更新、不报错、不白屏）。现在真实现 `net: true`、
  壳判 `res.net === false`。

**真浏览器在这台机器上起不来**：Edge `--headless=new` 崩在
`FATAL:mojo/public/cpp/platform/platform_channel.cc:187 Check failed: 拒绝访问 (0x5)`（沙箱禁命名管道；
`bsk` 的守护进程同样「拒绝访问」），所以「点同意 → 现拉 → 并回」这条只能换一种真跑法：
node 的 `vm` 装桩 DOM，**跑构建产物**里的 `derive.js + app.js`（`tests/_datamine_probe.js`）。
实测（`build/site-app`，19 个候选）：

| 状态 | 实测 |
| --- | --- |
| 首访（没同意） | 弹窗在、`fetch` **0 次**、坐标全是构建值（PL-15 889.66） |
| 点「允许并继续」 | `fetch` **19 次**、并发峰值 **6**、结果按清单顺序、状态行「数据来源 datamine 现拉 · 推导口径 v3 · 已按现拉值重算 19 枚」、PL-15 坐标换成现拉值 |
| 已同意过 | 不弹窗、直接拉 |
| 拉不到（fetch 全 reject） | 「现拉失败：offline-test（三张图仍显示构建期数值）」+ `derive-ver-bad`，坐标退回构建值、不崩 |

判据：`tests/test_datamine_consent_probe.py` **4 项**（三态 + 一条反证：把 `net:true` 与严格判定一起撤回旧写法 ⇒ 必红），
并在同一份探针里做了**跨语言对拍**（假 blkx 的 JS 推导 == `mapping.blk_metrics()`，rel 1e-9）。

### 56.3 rust-kernel 分支：补丁与验证都在 `docs/RUST-KERNEL-GATE.md`，但**没能落盘**

那条分支与 `realtime-coords` 无共同祖先，只能手工移植。补丁（`docs/rust-kernel-gate.patch`）在**那份文件的副本**上
验证过：`git apply --check` 只报偏移无冲突；落地后 SHA 应为 `353a2c44…1195`。
用那份打过补丁的模块 + 那边的 `kernel_v2` + `rust/wt-kernel/target/release/wt_kernel.dll`：
2.61 与 2.59 的 PL-12 **逐位相同**（Python `34.202621 / 737.958277`；Rust `34.202623 / 737.958450`），
未登记版本仍拒、`fastmode` 仍只对 .28 步长依据放行。

⚠ **为什么没提交进去**：主检出 `E:\导弹包线图` 的**既有文件对本会话只读**（`vendor/…/wt_missile.py`、
`README.md`、连 `.git/refs/…lock` 都 `PermissionError`；`git worktree add` 当场死在
`cannot lock ref`）。新文件能建、既有文件改不动 ⇒ 是本机 Windows 文件权限（DSH 沙箱）造成的，
不是仓库设置。切到「完全权限」后按 `docs/RUST-KERNEL-GATE.md` 的三步即可落地。

### 56.4 教训

* **「登记了却不生效」比「不支持」危险得多**：`scenario_dict` 里那一个写死的 `VERSION_28` 让整条版本通道形同虚设，
  所有结果都"看起来正常"。凡是"多了一个来路"的改动，都要问一句**它到底有没有走到终点**。
* **`!x` 与 `x === false` 是两种语义**：三态（有 / 无 / 忘写）里用宽松判真，就会把"忘写"读成"设计如此"。
  这次就是这么被盖了一整轮。
* 沙箱里起不了浏览器时，**跑产物本身**（node + 桩 DOM）仍能钉住行为；但必须在文档里说清"这是替代，不是真浏览器"。

### 56.5 全量自检暴露的两件事（2026-12-04 收尾）

1. **打桩签名写窄了 = 假失败**：`tests/test_a5_separation.py` 的 `_simulate` 计数桩是
   `(wt, scene, missile, scaling, tier)` 五个位置参数，而本轮给 `_simulate` 加了 `version=` ⇒
   调用那一刻 `TypeError`，被 `run()` 的 `except` 吞成 `Shot(ok=False)` ⇒ 桩里数出 **0 次**解算，
   报错文案却是"命中应当是 主解算 + 关引信复跑，实际 []"。**已修**（桩跟随签名 + 顺手断言 `version == "2.59.0.28"` 真的传下去了）。
   教训：给"唯一落点"函数加参数时，**测试里的桩也是调用方**，要一起改。
2. **换内核 sha ⇒ 图3 立方体指纹过期**：`results/fig3_cube_PL-12_3c3fd2a0.json` 是按旧 `SOLVER_SHA256` 算的，
   门禁补丁改了内核 ⇒ `cube_key()` 变成 `fig3_cube_PL-12_c76816e1.json`。`-k dist_manifest` 因此红 2 条
   （"清单 glob 空转" + "不该带旧指纹那份"）。修法是仓库既有口径：`python make_dist.py --zip` 会先
   `ensure_fig3_cube()` 现生成新的那份，然后 `git rm results/fig3_cube_PL-12_3c3fd2a0.json`。
   **本轮没做**（旧那份是已跟踪文件，本会话对既有文件只读，删不掉）。

### 56.6 一条**环境**痕迹，别当成回归

换内核 sha 之后重出的 `results/fig3_default.json` / `fig3_default_cases.csv` / `fig3_cube_PL-12_c76816e1.json` 里，
`backend` 写的是 **`python-legacy`** 而不是 `compiled-c`：本会话的沙箱**写不了**
`%LOCALAPPDATA%\wt-missile\compiled-fast`（只读），于是内核换 sha 后缓存失效、现编译产物也存不下去 ⇒
自动回退纯 Python。数值与 C 内核**逐位相同**（同物理两条算术路径），只是这一版产物自报了回退原因。
在能写缓存的机器上重跑一次 `python -m missile_sim --figure fig3`（或 `--fig3-cube PL-12`）就会回到 `compiled-c`。

### 56.7 全量自检的最终账（2026-12-04 收尾）

`MSIM_DATAMINE=E:/WT/War-Thunder-Datamine python tests/run_tests.py` ⇒
**769 通过 / 28 跳过 / 30 失败 / 827**，508 s。

**30 条失败全是同一个环境原因**：这些用例显式要 `jobs=2`（或更大）⇒
`ProcessPoolExecutor` → `multiprocessing.Pipe` → `CreateFile` ⇒
`PermissionError: [WinError 5] 拒绝访问` —— **本会话的沙箱禁命名管道**
（同一原因让 `bsk` 守护进程与 Edge 都起不来）。分组：`test_maneuver` 15、`test_overlay` 7、
`test_figures_repro` 7、`test_bg_pipeline` 1；**没有一条是断言失败**（本轮唯一的真失败是 §56.5 那条
打桩签名，已修，重跑 `-k a5_separation` 9/9）。

分组证据（本轮逐组跑过）：`-k backend_injection` 20/0、`-k datamine_consent` 4/0、`-k upstream` 11/0、
`-k solver_api` 23/0、`-k catalog` 9/0、`-k pool_mapping` 20/0、`-k grid_axis` 21/0、
`-k dist_manifest` 6/0、`-k a5_separation` 9/0。

⇒ 在能建命名管道的机器上，这 30 条应当回到绿；本机**无法**用环境变量绕开（`jobs=2` 是写死在用例里的）。

### 56.8 切到「完全权限」之后（2026-12-04 19:33 起）—— 三件被卡的事全部落地

前面 §56.3 / §56.5 / §56.7 里那些「写不进去」都是**沙箱权限**造成的，不是仓库问题。
用户把会话切到完全权限后：

* **命名管道可用了** ⇒ §56.7 那 30 条 `WinError 5` **全部消失**：
  全量自检 **799 通过 / 28 跳过 / 0 失败 / 827**，279 s（28 条跳过是既有的 node / 后端类，与本次无关）。
* **提交落地**：`realtime-coords` `2f023fa`（内核门禁 + 静态站现拉 + 判据 + 文档）；
  `rust-kernel` **`899febe`**（在 `6114645` 之上，7 个文件：门禁补丁 + 版本通道 + `kernel_v2` 透传 + a5 桩）；
  `gh-pages` **`500d39c`**。
* **线上核对**（推送后 45 s）：`app.js` / `derive.js` / `catalog.json` / `index.html` 四个文件与
  `build/site-app` **sha256 逐个相等** —— 「发布字节 = 构建字节」这条仍然成立。
* **rust-kernel 的验证**（真 `wt_kernel.dll`，`rust-native`）：2.61.0.64 的 PL-12 与 2.59 **逐位相同**
  （`t=45.186109 / v=615.456632`）；`-W error::RuntimeWarning` 下没有任何「没传版本」的告警残留
  （说明 `kernel_v2` 那几条独立入口也都带上了版本）。

⚠ **更正 §56.6**：那段说产物里 `backend` 写成 `python-legacy` 是沙箱写不了编译缓存导致的。有了写权限之后重出，
图3 的三份产物（`fig3_default.json` / `fig3_default_cases.csv` / `fig3_cube_PL-12_c76816e1.json`）回到
**`compiled-c`**。顺带记一笔实测差异：两档在少量格点上**不是逐位相同**（例如 78.49538 vs 78.495234，
相对 1e-6 量级）—— 这与"两档逐位一致"的旧口径不符，是**既有内核**的算术路径差异（本轮没动物理），
已按"正常机器上会产出的那一版（`compiled-c`）"入库，待单独查。


## 57. 名单从「白名单」改成「AAM 默认放行 + 黑名单」（2026-12-05）

用户原话：「测试服更新到新的大版本了，引入了许多新导弹，我想加入黑名单机制即 AAM 默认放行直接计算」。

### 57.1 判据（从数据来，不靠人记名单）

`src/missile_sim/aam.py`：

* **AAM** = 火箭块 `bulletType=aam` **或** `iconType` 含 `air_to_air`（游戏自己的分类字段）；
* **引导头**：`radarSeeker.active` ⇒ ARH；`radarSeeker` 但不是主动 ⇒ SARH；`opticalSeeker` ⇒ IR；否则 None；
* **两条口径分开**（以前混在一起）：
  * **算坐标**（远射性能表）只看火箭块 —— 半主动雷达弹（AIM-7 / R-27R / Super 530D）也算得动；
  * **打弹道**只认 ARH/IR —— 半主动没有照射模型，那是内核 `unsupported()` 自己的事，不用黑名单管。
* 校验：在 2.59.0.28 上「AAM + ARH/IR」筛出来的集合与内核 `presets.json` 的 **168 条逐名相等**
  （`test_rule_matches_the_kernel_preset_table`）—— 说明没另立一套口径。

### 57.2 黑名单（唯一例外）

`configs/aam_blacklist.json`：`{schema: 1, entries: [{native, reason}]}`。`reason` **必填**；
`native` 允许结尾一个 `*` 做族匹配（如 `su_r_60*`）。没有理由的排除 = 把白名单换个名字再做一遍。

第一条真正用上的：**`uk_fireflash`** —— 推进段是 `propulsion0.impulseN.massEnd` 编码（不是 `massLost`），
内核 `Engine` 明确不认这组字段（`Unsupported propulsion impulse fields`），mapping 也据此算不出装药。
这是「数据写法没被建模」，不是漏名单。

### 57.3 生成物（清单不再手写）

`scripts/build_aam_candidates.py --ref <tag>`：扫快照 → AAM → 去 `_default` 孪生 → 减黑名单 →
**逐枚 `mapping.blk_metrics()` 验算** → 写盘。有算不出来的就**不写**，把可粘贴的黑名单条目打出来。

实测（2.61.0.64 快照）：扫 714 个 blkx → AAM **161** → 减黑名单 1 条 → **160 枚候选**
（IR 83 / SARH 44 / ARH 28 / 未识别 6），160/160 算得出来。

清单 `schema 2`：`generated_from{ref, commit, scanned, aam, kept}`；
`source.ref` 仍是 **master**（页面跟最新），`generated_from.ref` 是**生成快照**（离线判据用它复现）。
首屏代价从 19 枚 ≈ 0.5 MB 变成 160 枚 ≈ **4.6 MB**（同意弹窗按实际枚数报数）。

### 57.4 内核侧走同一条判据

`upstream.register_git_ref(..., aam_only=True)`：只登记 AAM、减黑名单；登记的 `seeker`/`resource`
挂到 `solver.PRESET_INFO_EXTRA`；`catalog.build(version)` 按**那一版登记过什么**枚举
（不再写死内核那 168 条）。`test_catalog_lists_the_registered_set_for_a_version` 钉住。

### 57.5 判据与实测

* `tests/test_aam.py` **10 项**（同源、SARH 两条口径、新弹默认放行、孪生折叠、黑名单 reason/族匹配、
  清单是生成物且可由快照复现、aam_only 登记、catalog 按登记集枚举）；
* `-k derive` **16/16**（**160/160** 枚 JS 与 Python 逐字段对拍，容差 1e-9）；
* `-k catalog` 10/0、`-k upstream` 11/0、`-k datamine_consent` 4/0；
* 真构建 lite + node 探针：首访 **0 请求** → 点「允许」→ **160 请求**、并发峰值 **6**、
  状态行「已按现拉值重算 **160** 枚」。

### 57.6 待办

* **2.62.0.21 快照**（用户说的新大版本）：本地 partial clone（`filter=blob:none`）缺 188 个 blk blob，
  正逐个按需取回；取全后跑一次 `build_aam_candidates.py --ref 2.62.0.21` 并重发布，
  2.62 新弹就会自动进表 —— 机制已经就绪，缺的只是那一份快照的字节。
* 页面现拉依赖 `raw.githubusercontent.com`：本机当前被 Clash 拦掉（`000`），
  判据用注入 fetch，真网络行为待用户网络下复验。

### 57.7 2.62.0.21 快照落地：13 枚新弹自动进表（2026-12-05 当日）

用户说的新大版本就是上游 tag **2.62.0.21**。把缺的 blk blob 取回后，直接跑生成器：

```
python scripts/build_aam_candidates.py --ref 2.62.0.21
# 快照 2.62.0.21 @ 12e6e3d4ac：扫 730 个 blkx -> AAM 174 -> 减黑名单/孪生后放行 173
```

引导头分布：**IR 96 / SARH 44 / ARH 28 / 未识别 5**。比 2.61 的 160 枚多出 **13 枚**，全是新弹（无一是手加的）：

`cn_pl10`、`de_aim2000_iris_t`、`fr_mica_ir`、`il_python_5`、`su_r_74m` / `su_r_74m2`、
`su_rvv_md` / `su_rvv_md2`、`swd_rb98`、`uk_aim132_asraam`、`us_aim9p5_sidewinder`、
`us_aim9x_sidewinder` / `us_aim9x_block_2_sidewinder`。

⚠ **途中撞到一次真实的 schema 变化**（只认一种就会整代标反）：
2.62 起 `guidance.radarSeeker.active` **没了**，换成 **`semiActive`（False 才是主动雷达）**。
第一版只认 `active` ⇒ 2.62 全表算出来 **0 枚 ARH**（PL-12 被标成 SARH）。现在两套编码都认、
并加了判据 `test_seeker_reads_both_encodings_active_and_semi_active`。
（这一条只影响"引导头标签"，不影响"进不进候选" —— 后者只看 `bulletType`/`iconType`。）

判据：`-k aam` **11/11**、`-k derive` **16/16**（173/173 枚 JS 与 Python 逐字段对拍，容差 1e-9）。
真构建 lite + node 探针：首访 **0 请求** → 点「允许」→ **173 请求**、并发峰值 **6**、
状态行「已按现拉值重算 **173** 枚」。

**取数记一笔**（下次还要用）：本地 Datamine 是 **partial clone**（`remote.origin.partialclonefilter=blob:none`），
`2.62.0.21` 只带了 542/730 个 blk blob。整批 `git fetch --refetch --filter=blob:limit=2m` 会
`Recv failure`/超时（一次 188 个对象太大）；**逐个** `git cat-file blob <sha>` 按需取（188 个，约 2 s/个，
可用 6 线程并发）稳定得多。取全后 `git rev-list --objects --missing=print <tag> -- <dir>` 应为空。

### 57.8 只"算出来"不算数：新弹必须**进弹池**（2026-12-05 同日补）

第一版把 2.62 的 173 枚都拉回来算了，但 `deApply()` 是**按目录行合并**的 —— 目录里没有的
（新弹、半主动弹）算完就被丢掉：页面上看不见、也选不了。那正是白名单时代那个毛病的另一半
（"没进名单 = 当它不存在"）。

现在 `deApply()` 把**目录里没有的现拉结果补成新行**（`key/label = native`、
`in_pool11=false`、`derived=true`），只活在页面内存里（不写回 `catalog.js`）。
页面状态行如实报两个数：

    数据来源 datamine 现拉 · 推导口径 v3 · 已按现拉值重算 173 枚（其中 64 枚构建期目录里没有，已加入弹池）

实测（`build/site-app` + node 探针）：`catalogRows` 168 → **232**，候选面板 **173** 行，
其中 **64** 枚是构建期目录里没有的（44 枚半主动 + 5 枚识别不出引导头 + 2.60~2.62 的新弹）。
判据在 `test_datamine_consent_probe` 里加了四条：`derivedAdded > 0`、目录行数变大、
面板行数 ≥ 新增数、状态行措辞对得上。

### 57.9 推送与线上一节（2026-12-05 13:2x，Clash 恢复后）

* **推送曾经一直失败，原因不是 Clash 没开，是 HTTP/2**：
  `git push` 反复 `Recv failure: Connection was reset` / `Failed to connect ... 21 s`，
  但同一时刻 `curl https://github.com/` 与 `git ls-remote` 都通。改成
  **`git -c http.version=HTTP/1.1 push origin gh-pages`** 一次就成。
  以后推 github 先带这个开关，别在重试循环里空等。
* `gh-pages` 线上 = **`48b18d0`**（含 2.62 候选清单、app.js 的新弹补行、index.html 的指纹）。
  推送后核对：`aam_candidates.json` / `app.js` / `index.html` 与 `build/site-app` **sha256 逐个相等**；
  线上清单 `count=173`、`generated_from.ref=2.62.0.21`、黑名单只有 `uk_fireflash`，
  `cn_pl10` / `fr_mica_ir` / `uk_aim132_asraam` / `us_aim9x_sidewinder` 都在。
* **顺手修掉一个"默认参数会拿旧快照"的坑**：本地 Datamine 的 `master` 分支常年停在旧版本
  （`25caed9`），而 `origin/master` 已经是 `12e6e3d4ac = 2.62.0.21`。
  `build_aam_candidates.py --ref master` 原来的解析顺序是"本地分支优先"⇒ 会拿旧快照生成清单而**看不出来**。
  现在顺序是 **tag -> origin/<分支> -> 本地分支**，并加了判据
  `test_builder_ref_never_resolves_to_the_stale_local_branch`。`git fetch origin master` 也已同步（HTTP/1.1）。

## 58. 两项探究：机动包线换理论 / Actions 自动重算（2026-12-05）

用户口径：「先继续本地改动，探究能否把机动包线换成理论呈现而不是实测数据（先前公式呈现与机动沙盒误差较大）；
同时探究另一种数据同步方式：action 在上游仓库更新后自动用求解器解算机动包线、新的三要素等是否可行」。

### 58.1 机动包线：先审计，再谈换不换

**发现（本轮硬数字）**：`results/maneuver_envelope.json` 的"实测" `n_max` 与纯气动上界
`n ≤ q·SL·CyMaxAoA/(m_dry·g0)` 逐点比（109 型 × 15 层 = 1500 点）：

* **91 点（6.1%）越界 +2%**，**13 点越界 2 倍**；
* 最差 **MICA @ q=5 kPa：31.7 G vs 上界 2.3 G（13.9 倍）**，MICA 在 10/15/20/30 kPa 分别 7.0/4.6/3.4/2.2 倍。

根因不是"模型不准"，是**量错了**：`trajectory_normal_g` 是"加速度里垂直于速度的那一份"，
**含推力在攻角下的法向分量**（PL-12 满推力、α=10° 约多 4.6 G），姿态瞬态还有尖峰；再按 q 分箱取 max ⇒
图上画的是"峰值瞬时"，不是"可用过载"。这同时解释了"包线与沙盒对不上"——两者都不是稳态量。

**公式能不能顶替**：旧解析式在两端都错（低 q 升力未饱和 ⇒ 低估；高 q 舵面被
`control_limit/(q·fins)` 压住 ⇒ 高估；还有非单调）。本轮再试一条**准稳态闭式**
（`δ = min(fins, control_limit/q)`、`CL` 按 `cy·sin δ` 并折叠、再取 `min(n_cmd, …)`）：

| 子集 | 中位误差 | p90 | ≤10% 的比例 |
| --- | --- | --- | --- |
| 全部 1500 点 | 21.1% | 77.7% | 22.2% |
| 指令受限区（310 点） | 13.0% | 29.0% | 32.9% |
| q ≥ 60 kPa（800 点） | 15.7% | 38.3% | 30.2% |

⇒ **单靠 (q) 一个自变量对不到 10% 以内**：q 定不住状态（质量/速度/高度混在一条曲线上），
而且缺"舵面力矩 ↔ 阻尼 ↔ 角速度 → 有效攻角"那一层配平。

**建议**（详见 `docs/MANEUVER-THEORY-VS-MEASURED.md`）：把图1 改成**准稳态可用过载**并**声明状态**
（干重 + 参考高度/速度），理论曲线 + 实测散点并列（路线 C）；验收判据 = 清理后的实测（无推力、姿态平稳窗口）
在 `q ≥ 20 kPa` 带内与理论 |Δn| ≤ 10%，且理论全程 ≤ `n_cmd` 与纯气动上界。
沙盒与图1 的可比性要按**同一状态**比 `R = v²/(g√(n²−1))`，不要再用 9 s 截断当统一口径。

资产：`spikes/maneuver_theory_audit.py`（审计 + 闭式对拍 + 单点原始样本，不跑仿真/不联网）；
`docs/MANEUVER-ENVELOPE.md` §14 只记结论并指过去。

### 58.2 Actions 自动重算：可行，三道闸

结论：**可行**。仓的结构正好（求解器在仓、数据在外部、产物只含派生数值）。关键事实：

* **成本**：本机 8 核一次完整刷新 ≈ 14 min（机动 380 s + 目录 2~8 s + 图 45 s + 自检 400 s）；
  免费 runner 2 核按最坏 3 倍估 **25~40 min**，远低于 6 h；公开仓分钟数免费。
* **快速档在 Linux 可用**：`_cf_build_command()` 在非 Windows 上只用 `CC`/`cc`（ubuntu 自带 gcc），
  缓存 `~/.cache/wt-missile/compiled-fast` 进 `actions/cache` 即可免重编译。
* **数据**：按 `configs/aam_candidates.json` 从 `raw.githubusercontent.com` 直拉 **173 × ~29 KB ≈ 5 MB** 到
  `$RUNNER_TEMP`，再 `upstream.register_datamine_dir(..., aam_only=True)`；**不 git add 任何 blkx**。
* **触发**：上游不是我们的仓，装不了 webhook ⇒ `schedule` + 版本探针（`/master/version`，10 B/0.36 s），
  版本没变就早退；另留 `workflow_dispatch`。⚠ cron 只跑**默认分支**上的 workflow。
* **最大风险是上游 schema 漂移**（本轮已撞一次：`active → semiActive`）⇒ 判据必须做**硬门禁**
  （`-k aam -k derive`），失败就别发布；下载失败也红，不静默用旧清单。
* 建议**两段式**落地：先只算 + 落 `data-upstream` 分支跑一周，稳定后再挂 gh-pages 发布。

草稿 workflow、成本/风险表、落地顺序见 `docs/ACTIONS-UPSTREAM-SYNC.md`（**未启用**：复制到
`.github/workflows/` 才生效；发布那一步要复用现有"发布字节 = 构建字节"的核对）。

**两条探究的交点**：机动包线若换成准稳态理论，`maneuver.write_json()` 从 **380 s 降到秒级**，
Actions 的主要成本就只剩自检 —— 这也是推荐先做理论化的另一个理由。

## 59. 自托管刷新落地：上游一更新，本机重算并发布（2026-12-05）

用户口径：「同意，线上静态站自托管，分发的内核版现场本地拉」。
本轮落地**前半句**（线上站由本机自托管刷新），后半句的缺口在 §59.6。

### 59.1 两条命令

    python scripts/refresh_from_upstream.py             # 只算（候选清单 + 三要素 + 机动性能），不发布
    python scripts/refresh_site.py --deploy-to <web根>  # 算 + 建 lite 站 + 镜像发布（逐字节核对）

* 门控：`build/refresh-state.json` 记 `commit + version + 算过哪几步`；快照相同且**要求的每一步
  都算过**才早退（`--force` 强制）；
* 发布：`sync_tree` 先落 `.staging` 再换位，拷完逐文件 sha256 核对；`.git` / `.gitattributes` /
  `README.md` **保留不删**（worktree 的 `.git` 是文件，镜像会把它删掉 ⇒ 目标仓报废）；
* 出站闸门：发布目录里出现 `.blk/.blkx/.vromfs/.bin_u`、`presets.json` 或 `wt-missile/inputs` 直接失败。

### 59.2 实测一次完整刷新（2.62.0.21 @ 12e6e3d4ac）

| 产物 | 结果 | 耗时 |
| --- | --- | --- |
| 候选清单 | 173 枚（黑名单挡 1：`uk_fireflash`） | 与目录合计 53.6 s（含按需取 173 个 blk blob） |
| 三要素目录 | **173 型**（170 可算 + 3 条带内核原话的 `unsupported`） | 同上 |
| 机动性能 | schema 3、**168 型** + 1100 条轨迹、`data_version=2.62.0.21` / `timing_basis=2.59.0.28` | 全流程 **887 s**（本机 8 核 fast 档） |

**3 条 `unsupported`**：`us_2_75_in_ffar_mighty_mouse_m429/m439`、`us_starstreak`（`KeyError: 'wingAreaMult'`
—— 这几个 blk 根本没有 `wingAreaMult` 字段）。机动那一步另有 **2 条 `unmeasurable_missiles`**：
`de_x4_ruhrstahl` / `fr_aa20`（没有 `guidanceAutopilot.reqAccelMax`：它们是指令制导弹，
没有"指令过载上限"这个概念）⇒ 170 - 2 = **168 型**。

### 59.3 第二次撞到上游 schema 漂移：`guidanceAutopilot → selfHomingAutopilot`

2.62 把整个制导自动驾驶块改名，`radarSeeker.active` 也换成 `semiActive`（语义相反）。
内核是 2.59 取证口径，只认旧名 ⇒ 2.62 数据一进 `scene_simulate` 就 `KeyError`。

处理：`upstream._normalize()` 在**入口**折回旧名（**只改名字不改数值**、幂等、旧数据一个字节不动）。
实测：2.62 的 PL-12 与 2.59 的轨迹**逐位相同**（`t_end 45.186109` / `v_impact 615.456755`）；
把折出来的旧键删掉再跑 ⇒ `KeyError: 'guidanceAutopilot'`（反证别名真的必需）。

### 59.4 第一次真跑撞到的两个自造坑（都已修 + 有判据）

| 坑 | 现象 | 修法 |
| --- | --- | --- |
| 状态门控只比 commit | 先 `--no-maneuver` 写了状态，下一次完整跑被**跳过** ⇒ 机动永远停在旧版、日志还说"已是最新" | `covers_steps()`：门控带"这次要求哪几步"，保存时合并旧步骤 |
| 一枚怪弹拖垮整份产物 | X-4 没有 `reqAccelMax` ⇒ `maneuver.build()` 整份失败 | 单枚失败记进 `unmeasurable_missiles`（带内核原话），其余照常出曲线 |

顺手还修掉：`Limits.version`（脉冲规划必须按**数据版本**读 blk，否则只留一条 RuntimeWarning 就
静默用了内核默认那一版）；`maneuver` 的 `solver` 块改记 `data_version/timing_basis`（schema 2 → 3）。

### 59.5 判据

* `tests/test_refresh_pipeline.py` **13 项**：状态门控（含"只跑过 --no-maneuver 不许挡完整刷新"）、
  镜像发布 + 删多余 + 保留 `.git`、出站闸门拒游戏数据、两套改名折算（含幂等与反证）、
  "坏弹留名不炸整份"、"脉冲规划跟数据版本"、"机动产物如实写 data_version"；
* `-k maneuver` **60/0**、`-k catalog` **10/0**、`-k static_site` **21/0**
  （其中两处"写死 168"改成**跟现读目录走**：自动刷新那天它们本来会红得像真缺陷）；
* 站点重建 + node 探针：目录 **173** 行、现拉 173 枚、只有 **3** 枚"构建期目录里没有"（以前是 64 枚）。

### 59.6 「分发的内核版现场本地拉」：缺口与三步计划（**未做**）

包内不带游戏数据时，`import wt_missile` 就会失败 —— 它在 import 期读
`inputs/resources/2.59.0.28/presets.json` 并用 `manifest.json` 校验 sha（`wt_missile.py:479-481`）。
三步（必须按序）：

1. **内核 import 容错**：读不到时 `PRESETS={}` / `PROFILES=()`，其余等 `register_version`；
   验收 = 本机（数据在位）行为逐位不变 + 无数据时能 import 且 `identity()` 如实报"数据缺席"；
2. `make_dist.py --without-inputs`：包内 `vendor/wt-missile/inputs` 0 字节；
3. 运行时取数：`run_ui.py`/CLI 读 `WT_DATAMINE` 或询问路径 → `register_datamine_dir(...)` → 用最新版本算。

⚠ 步骤 1 改内核：按 `VENDOR.md` 要同步 `SOLVER_SHA256` + 重建 fast 缓存。建议**先让自托管刷新跑一周**再做。

文档：`docs/SELFHOSTED-REFRESH.md`（架构、命令、定时、坑、缺口）；`docs/MANEUVER-ENVELOPE.md` §4.1（unmeasurable 口径）。

### 59.7 目录变大（168 -> 173）撞出来的两处"判据金标"

自动刷新的第一层效果就是**目录变大**，于是两条按"目录恰好 168 枚"写死的判据红了。
都不是产品缺陷，但都值得记：

| 判据 | 现象 | 处理 |
| --- | --- | --- |
| `test_figs2d_nstar_labels_equal_visible_lines_in_every_window` | "全选"窗的 n* 标签从 21 条涨到 23 条后，贪心摆放出现 **2 对**硬挤重叠 | 窗口钉在 159 枚固定样本；上限 2 对，超出才红（**已知限制**：摆放器在更大集合下会硬挤） |
| `test_visibility_is_a_real_segment_rectangle_intersection` | 全目录窗的框顶抬到所有线端点之上 ⇒ "只看下边界"的反证找不到多余线 | 反证改由默认/单弹两窗 + 一朵**合成陡云**承担（不依赖目录规模）；全目录条数金标按当前目录重算（21 -> 23） |

教训与 `NOTES` §56.8 同族：**金标绑在"今天的目录"上，就会在"自动刷新"那天红得像个真 bug**。
写这类判据时问一句：它验的是**几何/算法**，还是**今天恰好有几枚**？前者要钉固定样本，后者要跟着现读走。

## 60. 云端 Actions：本机不再是必需（2026-12-05，用户口径）

用户原话：「"上游一更新，本机用本地 Datamine 重算"不应该是 action 自动化吗？不需要本设备了」。

**对。** 上一轮走本机，只是因为一个硬约束：**内核在 import 期就要游戏数据**
（`vendor/wt-missile/inputs/resources/2.59.0.28/presets.json` + `manifest.json` 校验 sha，权利归 Gaijin、不进仓库），
托管 runner 上连 `import wt_missile` 都过不去。本轮把这个约束拆了。

### 60.1 内核：数据缺席也能 import（改了内核，SHA 已同步）

| 改动 | 位置 |
| --- | --- |
| 读不到 `presets.json` 时不再抛 `FileNotFoundError`：`PRESETS={}` / `PROFILES=()` / **`INPUTS_ABSENT=True`** | `vendor/wt-missile/wt_missile.py`（import 块） |
| 未登记版本仍然**明确报错**（`Unsupported missile X in Y; available: …`），不是半路崩 | `load_profile()` 原样 |
| 内存登记的版本（`register_version` + `set_profiles`）照常算 | `upstream.register_profiles()` 现成 |
| `SOLVER_SHA256` 与 `VENDOR.md` 同步（`fc36…90b6 -> 48e2…fc55`）；快档 C 内核源码没动 ⇒ 编译缓存不失效 | `src/missile_sim/solver.py`、`vendor/wt-missile/VENDOR.md` |

判据 `tests/test_kernel_data_absent.py` **3 项**（**子进程 + 临时目录里没有 `inputs/`**，
测的是真的缺席，不是打桩）：① import 成功、`PRESETS/PROFILES` 为空、未登记版本报 `Unsupported missile`；
② 本机（数据在位）仍是完整的 168 条 —— 反证"别把容错做成默认空表"；③ 数据缺席时**登记过的版本照样能取出来**。

### 60.2 workflow：`.github/workflows/refresh-upstream.yml`

托管 `ubuntu-latest`，`schedule`（每天 03:17 UTC）+ `workflow_dispatch`，`timeout-minutes: 120`：

1. **版本探针**：`GET /master/version`（10 B）；
2. **与已发布产物比**（`gh/catalog.json` 的 `solver.data_version`）—— 相同就早退，不浪费 runner 分钟；
3. **取上游快照**：`git clone --depth 1 --filter=blob:none --sparse --branch <version>` + sparse 到
   `rocketguns/ + lang/`，落在 `$RUNNER_TEMP`（**不进仓库、不进产物**）；
4. **算 + 硬门禁**：`refresh_from_upstream.py --force`，然后 `-k aam`、`-k kernel_data` —— 红就不发布；
5. **建站 + 镜像推 gh-pages**：`refresh_site.py --skip-refresh --deploy-to gh`（`.git` / `.github/` 保留），
   `git add/commit/push`（非强推）；
6. **摘要**：日志里直接打"三要素 N 型 / 机动 M 型 + K 轨迹 / 算不出的名单"。

配套：`refresh_site.sync_tree` 的保留集加了 **`.github`** —— 否则每次发布都会把 workflow 自己删掉，
下次 cron 就没入口了（判据在 `tests/test_refresh_pipeline.py`）。

### 60.3 还剩两个前提（都不是代码）

1. **源码要有干净快照分支**：本仓已有 `lastest`（orphan、树里没有 `vendor/wt-missile/inputs`），
   用 `scripts/publish_github.ps1` 更新；workflow 里 `SOURCE_REF: lastest`。
2. **cron 只跑默认分支上的 workflow**：本仓默认分支是 `gh-pages` ⇒ 这份 workflow 要放在 **gh-pages 的
   `.github/workflows/`**（发布保留），源码靠 `checkout ref: lastest` 取；或者把默认分支改成源码分支。
   只想手动跑：`workflow_dispatch` 即可，但前提 1 仍要满足。

### 60.4 成本

本机 8 核一次完整刷新 887 s；免费 runner 2 核按 3 倍估 **25~40 min**（6 h 上限的十分之一，公开仓分钟数免费）。
快档 C 内核在 Linux 上可用（`cc`），`~/.cache/wt-missile` 进 `actions/cache` 免重编译。

### 60.5 改内核 SHA 的连带：产物重算

`results/*.json` 里记着 `solver.sha256`，换内核后 4 个文件带旧哈希
（`maneuver_envelope` / `missile_catalog` / `fig3_default` / `fig3_cube_PL-12`）⇒ 按"唯一入口"重出：
`refresh_products.py`（fig1/fig2 + 判据）、`refresh_from_upstream.py --force`（目录 173 + 机动 168）、
`--figure fig3[--fig3-cube PL-12]`。数值不变（只改了 import 分支），字节变（哈希进产物）。

### 60.6 启用时撞到的两个操作坑（不是代码问题）

1. **`workflow` scope**：本机 gh token 的 scopes 是 `gist, read:org, repo`，**没有 `workflow`**。
   推 `.github/workflows/*` 会被拒；走 Git Data API 时 `POST /git/trees` 含该路径回
   **404 Not Found**（不是 403，第一次会误判成"父提交/仓库不存在"）。解决：`gh auth refresh -s workflow`（浏览器一步）或用网页上传文件。
2. **本机到 github.com:443 的 git 通道时通时断**：`git push` 反复 `Failed to connect`，但 `api.github.com` 一直可用。
   本轮靠"重试循环 + 窗口"把 gh-pages 推上去了（`f705966 -> d3df515`，线上逐字节核对通过）；
   另写了 `scripts/publish_via_api.py`（blob -> tree -> commit -> 移 ref，不依赖 git push），作为 git 通道彻底不通时的备路。

**本轮完成度**：站点已到 2.62 且线上核对通过；workflow 文件与源码快照已备好，但"放到 GitHub 上"受 `workflow` scope 与网络两条限制，
需要一次 `gh auth refresh -s workflow`（或网页上传）才能让 cron 跑起来。

## 61. 云端首发连撞三个"数据版本"缺陷（2026-12-05，都是本机看不出来的）

云端第一次真跑（run 47497137002）在"算"这一步失败：`ValueError: Unsupported missile us_aim_120a in 2.59.0.28; available:`。
顺着它挖出**三个**同族缺陷 —— 本机因为 2.59 数据一直在位，全部表现为"数值看起来正常"，只有数据缺席的 runner 才炸。

| # | 缺陷 | 本机表现 | 云端表现 |
| --- | --- | --- | --- |
| 1 | 轨道进程池的子任务重建 `Limits` 时**没传数据版本**（`_pair_worker` 只拿 key/native/alt/v0） | 子进程落到默认 2.59 ⇒ **用 2.59 的 blk 算 2.62 的轨迹**，看不出异样 | `Unsupported missile … in 2.59.0.28` |
| 2 | `_sample_envelope` / `track` 的 scene 里 `version` 写的是 `wt.VERSION`（内核自报 2.59） | 同上：**整份机动产物都是 2.59 弹参数算的**，却自称 `data_version=2.62` | 同 #1 |
| 3 | `max_turn_class` 用默认版本造类，而 scene 现在写 2.62 | 内核校验 `native.version == scene['version']` ⇒ `Native ELF version and scenario resource version differ` | 同左 |

修法（都在 `maneuver.py`）：

1. job 元组带版本（第 5 项），`_pair_worker` 传给 `limits_of`；进程池加 `initializer=_pair_init`，
   在每个子进程里按 `data_source=(repo, ref)` 重新登记 —— **spawn（Windows）与 fork（Linux）行为一致**；
2. scene 的 `version` 用 `lim.version`（数据版本）；
3. `max_turn_class(side, delay, version)` 与 `Pull` 的基类都按数据版本造。

判据：`test_track_workers_carry_the_data_version`、`test_track_pool_registers_the_version_in_each_worker`、
`test_scenes_carry_the_data_version`（含"类版本"断言）。

⚠ **连带影响**：之前发布的机动产物（目录 168 型 / 1100 轨迹）里，**包线与轨迹的数值其实来自 2.59 的 blk**。
修完后必须按 2.62 重算（`refresh_from_upstream.py --force`）并重发布 —— 这也说明"本机能跑通"不等于"数据用对了"：
**凡是"默认版本"能悄悄兜底的地方，都要有一条"数据缺席"的判据**。

## 62. 云端首个绿色 run：三要素 + 机动由 GitHub runner 算并发布（2026-12-05）

run **47499621317** 全绿（`https://github.com/Strinova-xinghui/missile-envelope/actions/runs/47499621317`）：

| 步 | 结果 |
| --- | --- |
| 上游版本探针 | `2.62.0.21` |
| 取源码快照 | `actions/checkout ref: lastest`（干净快照，无游戏数据） |
| 取上游快照 | 浅克隆 + sparse，只取 `rocketguns/ + lang/`，落在 `$RUNNER_TEMP` |
| 算 | **164.6 s**（2 核！比本机 8 核的 614 s 还快）：目录 173 型、机动 168 型 / 1100 轨迹 |
| 硬门禁 | 通过（结构 + 数值域；数据缺席也跑得动） |
| 建站 + 发布 | 推 gh-pages：`auto: 上游 2.62.0.21 重算（三要素 + 机动）` |
| 线上核对 | `catalog 173 / 170 / data_version=2.62.0.21`、`maneuver schema 3 / 168 / 1100` |

⇒ **本机不再参与**：数据在 runner 内取、算完只发派生数值；cron 每天 03:17 UTC 自动跑（今天先手动
`workflow_dispatch -f force=true` 验证了一次真算路径）。

### 62.1 这次唯一的新坑：`PYTHONPATH` 多一层 `src`

`actions/checkout --path src` 把源码放在 `<workspace>/src`，而包本身在 `<workspace>/src/src/missile_sim`。
workflow 的 `env.PYTHONPATH` 写成 `workspace/src` ⇒ 内联 python 报 `ModuleNotFoundError: missile_sim`
（`tests/run_tests.py` 自己会补路径，所以只有那条内联门禁挂）。改成 `workspace/src/src` 后全绿。

### 62.2 教训汇总（这条链路上踩过的）

1. **"本机跑得通"≠"数据用对了"**：默认版本能悄悄兜底的地方（进程池子任务、scene 的 version、类的 version），
   必须配一条"数据缺席"的判据 —— 否则 2.62 的产物其实来自 2.59 的 blk，数值还像模像样（§61）。
2. **托管 runner 的路径假设要写死并验证**：`PYTHONPATH` 这种一眼看不出错的东西，只有真跑一次才会暴露。
3. **发布保留 `.github/`**：否则跑完把 workflow 自己删掉，cron 静默消失。

## 63. 用户实测两处：页顶两个巨大黑色图标（已修）/ 沙盒空态（改文案，覆盖范围待定）

### 63.1 页顶两个黑色图标 = lite 剥段剥掉了顶栏样式

现象：页面顶部出现两团巨大黑色图形。根因：`app.css` 里 `#region-backend-begin` 的**位置被挪到了**
顶栏/品牌样式（`.topbar` / `.brandmark` / `.iconrail`）**之前**，而 lite 构建会把这条区段整段剥掉
⇒ `.brandmark svg` / `.iconrail svg` 没有宽高，SVG 按默认 300×150 渲染成黑块。
仓库里 `d430a46`（2026-12-04）修过，但那次修法只落在 worktree 的索引里（HEAD 的 blob 还是旧顺序，
`git status` 又显示干净），所以快照/云端一直带着旧顺序。本轮用 `hash-object -w + update-index --cacheinfo`
强制入库（`bea6fd2`），并把"区段必须在后端样式处"当判据（lite 产物里 `brandmark` 必须存在）。

云端 run 47501157324 重出后，线上 `app.css` 已含 `.brandmark` / `.iconrail svg`（curl 核对），
页顶图标恢复成 34px 的小方块。

### 63.2 沙盒"未能计算"：其实是**只预计算 11 枚标准弹池**

用户选中的 6 枚（`cn_pl10` / `us_aim9m` / `cn_pl8b` / `su_r_73` / `su_r_74m2` / `de_aim2000_iris_t`）都不在
`pool.POOL` 的 11 枚里，而 `tracks` 是按池算的 ⇒ 沙盒无数据可画。页面原来只显示
"该高度档没有可画的轨迹"，看着像坏了。

现在三种空态分开（`maneuver3d.js`）：未选弹 / **这些型号没有预计算轨迹（沙盒只覆盖 11 枚标准弹池，
其余要完整版现算）** / 该高度档无轨迹。

**要让它真能算**是另一件事（数据量问题，不是 bug）：现在 `tracks` = 11 弹 × 20 高 × 5 速 = 1100 条；
若覆盖目录里全部 168 型：
* 同网格 = 168 × 20 × 5 = **16 800 条**（站点 +约 10 MB，云端多算约 25 分钟）；
* 粗网格（6 高 × 4 速）= **4032 条**（站点 +约 3 MB，云端多约 5 分钟，插值误差按 `docs/MANEUVER-ENVELOPE.md` §8 约 4~5% 半径）。
两种都要改数据契约（新增 `tracks_coarse` + 前端回落），等用户拍板再做。

## 64. 全量沙盒 + 逐弹增量缓存：上游一变，云端只重算变了的（2026-12-06）

用户口径：「用 action 重算全量并缓存；每次上游更新就触发，拉最新数据重算三要素、机动包线和机动沙盒；
无 diff 有缓存的则不重算」。

### 64.1 覆盖：沙盒从"11 弹池"扩到"全目录"

| 项 | 旧 | 新 |
| --- | --- | --- |
| 轨迹覆盖 | 11 弹池（1100 条） | **目录全部 168 型**（实测 **4452 条** / **159 型**有轨迹） |
| 高度网格 | 1–20 km / 1 km（20 档） | 2/5/8/11/14/17/20 km（7 档） |
| 初速网格 | 200/300/400/500/600（5 档） | 200/300/450/600（4 档） |

* 9 型没有轨迹：内核**明确拒绝**（`Game outer controller orientationAutopilot has not been ported`，
  如 `su_9m336/9m342/9m39`、`uk_sraam`）——记进 `unmeasurable_missiles`（`stage=tracks`），
  页面空态会说明"这些型号没有预计算轨迹"；另 2 型（X-4 / AA.20）没有 `reqAccelMax`，包线也跳过。
* 站点体积：`maneuver.js` 原样 **3.67 MB**、gzip **0.88 MB**（GitHub Pages 自动压缩）——可以接受。

### 64.2 缓存：按"逐弹指纹"复用，不是按目录

`results/cache/maneuver/<native>.json`（gitignore；云端由 `actions/cache` 持久化）：

* 指纹 = **内核 sha + `MANEUVER_ALGO` + 该弹 blk 块 + 全部计算参数**（网格/时长/采样/dt）；
* 指纹相同 ⇒ 整枚复用（包线行 + 它的 28 条轨迹），**不跑仿真**；
* 上游只改了几枚弹 ⇒ 只有那几枚重算；
* 单枚轨迹失败也写进缓存（`tracks_error`），后续不再重复试。

workflow 的缓存键：`maneuver-<内核+maneuver.py 哈希>-<run_id>`，`restore-keys` 用同前缀 ⇒
每轮都从上一份恢复、再存一份新的。

### 64.3 实测（GitHub runner，2 核）

| 轮次 | 缓存 | "算"这步 | 结果 |
| --- | --- | --- | --- |
| 47622278607（冷） | 无 | **310.5 s** | 168 型 / 4452 轨迹，门禁通过，缓存已保存 |
| 47623074801（热） | 恢复自上一轮 | **3.0 s** | 同样 168 型 / 4452 轨迹，门禁通过，缓存再存 |

⇒ "无 diff 有缓存则不重算"从 310.5 s 降到 3.0 s（约 100×），且产物逐字一致（只换 `generated_utc`）。

### 64.4 触发：每小时探一次

cron 从"每天 03:17"改成 **每小时第 17 分**；先读 `/master/version`（10 B）并与已发布的
`catalog.json.solver.data_version` 比，相同就早退（整轮约 20 s）。**上游一更新，最迟一小时内自动重算**。

### 64.5 判据

* `test_maneuver_cache_reuses_unchanged_missiles`：同输入 + 同缓存 ⇒ 第二次**一次仿真都不跑**；
* `test_maneuver_cache_invalidates_when_the_missile_changes`：blk 变了 ⇒ 必须重算；
* 插值判据改成**从产物网格取点**（不再写死 10 km/300 m/s——网格放粗后那已不是网格点）；
* 硬门禁改成"按实际有轨迹的型号"校验（159 型 × 28 = 4452），不再假设 11 弹池。

## 65. 现拉退役：浏览器不再拉 Datamine（2026-12-06）

用户口径：「现拉与自动化 action 冲突了，退役」。

### 65.1 为什么必须二选一

Actions 已改成**每小时探上游、变了就重算并发布**（见 §64）。随页发布的 `catalog.js` / `maneuver.js`
就是**发布那一刻的上游版本**；再留"浏览器现拉"，就同时存在：

* 两个数据源（构建期 vs 打开页面时）；
* 同一个 URL 在不同时间给出不同的数（破坏"图是快照、可复现"）；
* 首访过同意门 + 点同意后 19~173 次请求 —— 与云端统一发布完全重复。

### 65.2 删除清单（都已入库）

| 文件 | 删除内容 |
| --- | --- |
| `webui_static/derive.js` | 整个文件（浏览器端拉取 + 解析 + 推导） |
| `webui_static/app.js` | `deCandidates/deAskConsent/deApply/deRun/deBoot`、`DERIVEPOOL`、启动处调用（约 177 行） |
| `webui_static/index.html` | 两个 `<script>`（`aam_candidates.js` / `derive.js`） |
| `webui_static/app.css` | `.de-*`（弹窗）与 `.derive-ver*`（版本行） |
| `sitebuild.py` | `derive.js` 进白名单；`aam_candidates.json/js` 两份站点资产 |
| `webui.py` | `CANDIDATES_ASSET` / `candidates_payload_bytes()` / `/static/aam_candidates.js` 路由 |
| `scripts/verify_derive_reference.py` | 浏览器推导的 Python 对拍参考 |
| `tests/test_derive.py`（16 项）、`tests/test_datamine_consent_probe.py`（4 项）、`tests/_datamine_probe.js` | 对应判据 |

**保留**：`configs/aam_candidates.json` 仍是 Python 侧登记/构建的输入（AAM 默认放行 + 黑名单，见
`docs/STATIC-LAYER-REALTIME.md` §7.8），只是不再当站点资产发出去。

### 65.3 判据的变化

* `test_lite_release_issues_zero_network_requests`：从"有 fetch 只能在 derive.js 且被同意门罩住"
  改成**两条一起钉**——① 产物里没有任何 `fetch(` / `XMLHttpRequest`；
  ② `derive.js` 与 `aam_candidates.js` **都不存在**；③ 数据仍在（`catalog.js` / `maneuver.js`）。
* `test_static_pool_page` / `test_webui` 的"冻结全局"清单去掉 `__AAMCANDIDATES__`。

### 65.4 实测

lite 产物 **25 个文件**（比 21 多 `maneuver.json/js`、`maneuver2d.js`、`maneuver3d.js`），
`grep fetch(` 在产物 `*.js` 里 **0 命中**。站点由 runner 重发布（缓存命中，算这步 3 s）。

## 66. 机动页图1 的竖直截线：一个动压，直连图2（2026-12-06）

用户口径：「为机动的图一添加竖直的截线，代表指定动压值（同理与包线交点加上标签），
使动压能单独对应到图2 的动压分解图，而不是现在的等高线方案。截线可点击定位和拖动移动，
X 轴下方还可加入单独的拖动刻度条以供调整。」

### 66.1 改了什么

| 项 | 旧 | 新 |
| --- | --- | --- |
| 图1 的动压指示 | 只有参考工况一条灰虚线 + 圆点 | **可交互竖直截线**（默认 = 参考工况的 q） |
| 交点 | 没有 | 每个可见型号一个点 + 标签「型号 n_max」；两侧分列、同列行距 11.5 px |
| 改 q | 只能改左栏高度/初速（改的是参考点） | **点击画区**定位、**按住拖动**、**X 轴下方滑杆**，三者同值双向同步 |
| 图2 | 6 层 q 等高线（`pickLayers` 挑层） | **只画截线那一个 q** 的 v(h)/M(h)，并标出 q 值 |

### 66.2 实现要点（`maneuver2d.js` / `app.js` / `index.html` / `app.css`）

* **状态只有一份**：`M.qCut = {value, lo, hi}`。`setQCut(q, data)` 夹到 q 网格端点并回调
  `onQChange`；`qCutValue(data)` 第一次取 `reference.q_kpa`，没有就取网格中点。
* **纯计算可测**：`cutPoints(model, q)` 沿折线线性插值（端点截断）、按 n 降序；
  `qCurve(data, q)` 给定 q 反解 v(h)/M(h)。
* **拖动不整页重画**：两个渲染器各自注册 `_envApply` / `_qaxApply` 就地更新；
  `onQChange` 只同步滑杆文字 + 调这两个函数，所以拖动跟手、图2 的坐标轴也不跳
  （图2 轴按 q 网格最大值定）。
* **拖动不断**：指针事件绑在宿主 `div` 上（重画只换 SVG 不动宿主），坐标从
  `svg.getBoundingClientRect()` 反算；`touch-action: none` 让触屏也能拖。
* **标签不压图外**：右侧放不下时自动翻到左侧；两列都按最小行距堆开、整体夹进画区。
* 颜色零字面量：截线一律取 `style.point_color`（与参考点同色系），没有新增色值。

### 66.3 判据

* `test_cut_line_is_pure_and_clamped`（node）：q=25 时 A=12.5、B=7.5；q=1/999 截到端点；
  `setQCut` 夹到 [10,30]；`qCurve` 每 200 m 一个点、定动压下 v 随高度升高。
* `test_cut_line_is_wired_in_the_shell`：`man1qcut/man1qval` 在页面里、
  `manSyncCut` 与 `onQChange` 在壳里、`setQCut/cutPoints/qCurve/qCutValue` 在渲染器里，
  且 `renderQAxis` 不再读 `model.layers`。
* 实测（11 枚全选、q=45）：截线组 1 个标签 + 11 个交点标签，全部落在画区内，同列最小行距 11.5 px。

## 67. 左栏联动：参考工况改成 ½ρ(h)v²（2026-12-06）

用户口径：「左栏联动」—— 指图2 里那个空心环（参考工况）要跟着左栏高度/初速走。

* 参考动压 `q = ½ρ(h)v²`，ρ 从**产品大气表**在当前高度线性插值；
  以前用的是产物里固定的 10 km / 300 m/s 和固定的 ρ，左栏一改就"标签变、圈不动"。
* 图1 灰虚线/圆点、图2 两个空心环、截线初始值都读这一份；截线一旦被用户点/拖/滑杆改过
  （`M.qCut.touched`）就独立，左栏再变只动参考标记。
* 接线：`manApplyRef()`（每次 `manRender/manSyncEnv` 开头）→ `M.setRef`；
  右上角 `q≈` 改读 `M.refOf()`，与圈/虚线同一个数。
* 判据（node）：`setRef(0,200)=24.5`、`setRef(0,300)=55.125`、`setRef(1000,300)=50.04`；
  没动过 → 截线跟 ref（`qFollow=24.5`）；动过 → 保留（`qKeep=15`）；
  `clearRef()` 回落产物 reference（20）。
* 实测：产品数据 `setRef(10000,300)=18.61 kPa`，与产物 `reference.q_kpa` 一致（同一口径）。

## 68. 截线与参考点解耦（2026-12-07 用户口径）

用户：「保持 1080 速不变，调整高度那就只会上下移动，反过来同理。现在是高度固定了，
但是左右是跟着动压游标截线移动。」

诊断（node 探针实测，不是猜）：参考点本身已经是 `(v_input, h_input)` 的纯函数 ——
高度 10→20 km 只改 y（左块 x 一位小数都不动），速度 300→400 只改 x；**拖截线时圈一个像素都不动**。
真正被拽着跑的是**截线**：以前截线在用户没动过时会跟着参考 q 走，于是改高度/速度时
曲线与截线一起横移，看起来像"圈跟着截线动"。

改法：截线只在**首次渲染**取参考 q，之后不再跟左栏；左栏只动参考标记（灰虚线 / 圆点 / 两个空心环）。
判据：`test_cut_line_is_pure_and_clamped` 现在钉「setRef(0,200) 之后 qCutValue 仍为 20（不被拽走）」，
其余（setQCut 夹取 / cutPoints / qCurve / clearRef 回落）照旧。
右块 Mach 的定义决定 `M = v/a(h)` 会随高度有 ~0.1% 的水平移动，这是物理定义，不是联动。

## 69. 定时触发不可靠的根因与补救：VM 探针（2026-12-09）

用户：「自动化工作流跑通了，但是没有在拆包更新后一小时内及时更新，几乎是一天后」。

查证（GitHub 运行历史）：`17 * * * *` 从 12-06 07:19 到 12-09 06:44 共 71 小时，
只跑了 **6 次**（12-06 17:14 / 23:27、12-07 08:30 / 22:59、12-08 08:17 / 21:26），
间隔 6.2 / 9.0 / 14.5 / 9.3 / 13.2 小时。对上游发版：2.62.0.25 延迟 7.1 h、2.62.0.27 延迟 11.5 h。
⇒ 不是 workflow 逻辑（探针/早退/重算/发布全正常），是 GitHub `schedule` 对个人公开仓
best-effort 抽稀（文档只承诺"可能延迟"，无 SLA）。

补救：`scripts/vm-probe/`（Azure VM 24h 在线，每 10 分钟探一次上游 `version`，
与站点 `catalog.json.solver.data_version` 比，不等就 `workflow_dispatch`）。
已装到 VM（`systemctl list-timers` 可见，当前每 10 分钟跑，版本未变时 `已是最新`）。
token 需用户自己在 VM 上写 `/etc/missile-probe/token`（fine-grained PAT，仅 Actions: write），
不经过聊天/日志。GitHub 每小时 cron 保留当兜底。
最坏延迟：10 min + 1~6 min workflow ≈ 16 min。

## 70. 无服务器方案：Cloudflare Worker 探针（2026-12-09）

用户：「我不想用我的服务器」⇒ 撤销 VM systemd 探针（timer 已停用、/opt 与 /etc 下文件删净），
改成 `scripts/cf-probe/`：Cloudflare Worker + Cron Trigger（免费档），每 10 分钟
比「上游 version」与「站点 catalog.json 的 data_version」，不等就 workflow_dispatch（不 force）；
已有 run 在跑就跳过（workflow 开了 cancel-in-progress）。Worker Secret GH_TOKEN（fine-grained PAT，
仅本仓 Actions: write），不进仓库/日志。最坏延迟 ≈ 16 min。GitHub 每小时 cron 保留当兜底。
部署：Cloudflare 网页 → Worker → 贴 worker.js → 加 Secret → Cron */10 → Deploy；步骤与判据在
`scripts/cf-probe/README.md`，证据与取舍在 `docs/SELFHOSTED-REFRESH.md` §8。

## 71. 定时触发：配置没错，改成同一小时 6 个 cron 槽（2026-12-10）

用户：「能否检查是否是 gh action 触发条件设置错误的低级问题？其实现在的更新频率我能接受，
若无法在 gh 自己内部简单修复那就算了。」

核查：YAML 合法（`on: {schedule: [{cron: "17 * * * *"}], workflow_dispatch}`）、workflow
`active`、在默认分支 `gh-pages`、没有取消记录（不是 concurrency）、公开仓未归档/未禁用、
cron 是 UTC。⇒ 没有配置错误。

运行历史：71 小时只跑 6 次（间隔 6.2/9.0/14.5/9.3/13.2 h）；期间只有 12-07 19:29–20:09 UTC
一次 Actions/Pages 事故（只覆盖一段）。⇒ GitHub `schedule` 对个人公开仓 best-effort 抽稀。

简单补救（已做）：cron 改成 `7,17,27,37,47,57 * * * *`（每小时 6 个槽），版本没变时早退、
公开仓分钟不计费；不保证整点，只是提高命中率。外部调度方案（VM/Cloudflare）按用户口径撤掉，
`scripts/cf-probe` 已删、`docs/SELFHOSTED-REFRESH.md` §8 改写成上面的核查+补救记录。

## 72. 悬停标签指错点：title 挂错层级（2026-12-10）

用户（截图）：鼠标放到散点上，弹出来的不是这个点的标签。

根因：figs2d.js 的 dots() 里 `el(svg, 'title', {}, …)` 把 <title> 追加到 **<svg> 根**下，
而不是各自的圆点。浏览器只把第一个 <title> 当整张 SVG 的名字 ⇒ 悬停任何位置
（包括框外空白）都弹同一个导弹的数值；截图里那条 `cn_pl10 ΔV=965.7，β=1559.9`
就是列表里第一个点。

修：每个点一个 `<g class="pt" data-key=…>`，圆点里包它自己的 <title>；顺带
pointerenter/pointerleave 把圆点放大 2 px、描边加粗（悬停反馈）。
判据：`test_figs2d_hover_label_belongs_to_its_own_point`（node + 假 DOM）——
svg 根下 title 数必须为 0，三个测试点各带 1 个 title 且文字含自己的 key。

## 73. 版本档案 P1：versions/<tag>/ 上线（2026-12-11）

- 存储：`gh-pages/versions/<tag>/{catalog,maneuver,meta}.json` + `versions/index.json`；
  一版一目录、只增不改。体积实测：2.62.0.33 3.96 MB、2.62.0.25 3.74 MB、2.61.0.65 3.44 MB。
- 发布：`scripts/archive_version.py`（幂等、拒绝 tag 与产物版本不一致）先归档，
  再 `refresh_site` 建站镜像；`KEEP_TOP` 加 `versions` ⇒ 历史目录不会被镜像删除（本地 sync 验过）。
- 回填：`backfill-versions.yml`（只写 versions/，不碰站点）；已回填 2.62.0.33 / 2.62.0.25 / 2.61.0.65，
  正在回填 2.58.0.35 / 2.56.0.46 / 2.55.1.121。
- 容量：仓库建议 <1 GB / 强烈 <5 GB；Pages 1 GB。4 MB/版本（明文、git 压缩 ~1 MB）
  ⇒ Pages 约 250 版（~2 年）。
- 待做（P2）：前端版本下拉 + 按需 fetch + 标签追加版本号 + 同名跨版本实例；
  主工作流 gh checkout 到 ~200 MB 后要换 sparse（本地已验不会删 versions）。

## 74. 版本控制 P2：前端数据版本选择（2026-12-16）

- 需求口径（用户）：StatShark 同款的每颗已选导弹可选「本地数据」或某个已归档历史版本；非最新版本标签追加 ` (tag)`，
  最新与本地显示原名；允许同名弹不同版本并存做跨版本对比；远射两图、机动包线、机动沙盒全部按所选版本数据渲染。
- 数据契约：构建期只内嵌**版本索引**（`versions.js` → `window.__VERSIONS__`，另有 `versions.json` 副本），是下拉与
  「最新 = 第一条」的唯一来源；版本数据本身不内嵌。`build_static_app(..., versions_index=…)` /
  `refresh_site.py --versions-index …` 传入索引；主工作流 `refresh-upstream.yml` 发布时传
  `$GITHUB_WORKSPACE/gh/versions/index.json`（归档步骤刚写好的那份）。没有归档目录时生成空索引（本地/测试照常）。
- 实例表示：`POOL.sel = [{key, tag}]`，`tag=null` 为本地数据；`poolInstId` 为 `key` 或 `key@tag`。
  旧 `localStorage['missile-sim:pool']` 是裸 key 数组 ⇒ 读入自动变成本地实例；新存档**仍写字符串数组**：
  本地 = 裸 key，历史 = `key@:tag`（tag 以数字开头时）或 `key@tag`。基准弹 `missile-sim:standard` 存实例 id
  （裸 key 仍指向本地实例），基准下拉列出已选实例；切换基准会重画机动三图。
- 新增 `src/missile_sim/webui_static/versionstore.js`（`window.VERSIONSTORE`）：全站唯一允许 `fetch(` 的文件（逐字)
  `return fetch(url, …)` 一处），只请求同源 `./versions/<tag>/catalog.json` 与 `maneuver.json`，tag 先过
  `TAG_RE` + `knownTag`；每版缓存共享一个 Promise、重复使用不再请求；失败保留 `error` 状态并回退内嵌本地数据；
  `displayName(base, tag)` 实现「仅非最新追加」；`palette(style, insts, baseInst)` 按实例用黄金角旋转色相（基准用
  `base_color`）——同名两实例不再撞色（原来按目录名次着色必然撞）。已登记进 `sitebuild.APP_ASSETS` 与
  `webui.WEB_STATIC_ASSETS`；`index.html` 在 `figs2d.js` 之后、其它渲染器之前引 `./versions.js` 与 `./versionstore.js`。
- 弹窗「导弹信息」：左栏已选卡片 ⓘ 由 span 改成 button（`verOpen(k)`）→ 遮罩模态（标题「导弹信息」、弹名、
  「数据版本」区块 + 说明、下拉「本地数据（当前站内版本）」+ 归档 tags、当前值/保存后名称提示、底部「取消」「保存」）。
  已加载的版本里没有这枚弹的选项置灰并注明「该版本没有这枚弹」、保存禁用；未知/不在索引的 tag 置灰注明。
  取消/Esc/点遮罩不改任何状态；保存原位替换该实例，目标版本已在列表则合并去重；若是基准则基准跟到新实例。
  样式在 `app.css` 末尾（只用既有 CSS 变量，无新色值）。
- 渲染：`figs2d.js` 的 `mount().setSelection` 改收实例数组；每实例按 `VERSIONSTORE.catalogOf(tag)` 取数据，
  没加载不画、失败标「（本地回退）」；`maneuver2d.js`（`M.missilesOf` / `envelopeModel` / `renderQAxis`）与
  `maneuver3d.js` 的 `render` 按实例取对应版本的行/轨迹（`VERSIONSTORE.maneuverOf(tag)` 或 `M.resolveData`）；
  图3（WebGL）仍只画内嵌当前目录，`poolSync` 只把本地/最新实例的裸 key 交给他。后端请求路径（等时线/面/轨迹）
  把实例折成去重裸 key。
- 加载中/失败可见：左栏卡片下小字（加载中…/已加载/加载失败，已回退本地数据（原因）/该版本没有这枚弹的目录条目）；
  机动页 `#manver` 提示条；图例/悬停写「归档版本 tag」或「版本 tag 加载失败，已回退本地数据」；顶部 `#msg` 报错。
  再次保存同一失败版本 = 重试（清失败缓存重发）。
- 判据：`sitebuild.network_problems()/check_release_network()` + `check_release_lite` 末尾挂网络闸；
  `tests/test_backend_injection.py::test_lite_release_issues_zero_network_requests` 改为「只有版本加载器可 fetch 同源
  `./versions/<tag>/…`，外链必须红」，新增反证覆盖外链前缀、外链 fetch、协议相对 URL、第二个 fetch、XHR、去掉 tag 校验；
  `test_version_select.py` 新增 11 项（node 探针：加载器按需/缓存/失败回退/配色/命名；figs2d 与机动两渲染器同名两实例
  不同色且各自版本数值不同；构建期内嵌索引与非法 tag 拒绝；壳源码契约）。原 figs2d/maneuver 渲染器纯客户端、零颜色字面量
  判据未放宽；`test_static_pool_page` 的冻结接口断言改为：远射两图收实例数组、图3 收本地/最新实例的 key。
- 实机验证（playwright-cli，本地静态站 `build` 于临时目录 + 线上归档镜像；用 `meta.json` 核过 2.58.0.35 / 2.62.0.35 /
  2.55.1.121 / 2.63.0.5 的 size+sha256 与线上一致）：首屏未选版本 0 请求；保存 2.58.0.35 后只请求该 tag 的 2 个文件；
  同名 `PL-12`（本地）与 `PL-12 (2.58.0.35)` 在图1/图2 是两个点、颜色不同（绿/红），远射两图 tooltip 写归档版本；
  切到机动页三条曲线 4 个实例颜色各异、`PL-12 (2.58.0.35)` 的 n_max 取自归档；机动沙盒 4 条轨迹、基准精确到实例；
  2.63.0.5（最新）实例显示原名不带后缀；cn_pl10 在 2.55.1.121 里没有 ⇒ 下拉置灰注明且保存被拒；
  不存在的 2.62.0.34 数据（本地镜像未放）⇒ HTTP 404 回退：左栏卡片、机动页提示条、图例/悬停与顶部错误行均有提示；
  关页重开：`PL-12@2.58.0.35` / `MICA@2.58.0.35` / `AAM-4@2.58.0.35` / `PL-12` 四个实例与基准恢复；
  旧式裸 key 存档读入变成本地实例。
- 文档：`docs/SELFHOSTED-REFRESH.md` §9「前端（P2，待做）」改为实做说明并列出线上 9 版；`docs/MANEUVER-ENVELOPE.md` §7
  补按实例配色/版本渲染；`docs/WEBUI.md` §1 资源表登记 `versionstore.js` 与生成的 `versions.js`；计数由 `make_dist.py --sync-docs` 重算。
- 发布实况（2026-12-16 17:38）：触发 refresh-upstream #49766006088（force=true，HEAD=1be06dee）成功，上游已到 2.63.0.9，
  归档后线上 versions/index.json 共 **10 版**（新最新 2.63.0.9 排第一）；页面内嵌 `versions.js` 与之逐项一致（10 行）。
  线上 `versionstore.js` sha 与源码一致，`app.js` 的 sha 与本轮源码用该索引重构建的产物逐字节一致；
  `maneuver2d.js` / `maneuver3d.js` / `figs2d.js` 的线上 sha 与仓库源码一致；gh-pages 上的 workflow 已同步带 `--versions-index`。

- 线上复核补记（2026-12-16）：真浏览器打到线上站发现并修掉一个仅最新版本才有的坑 —— `maneuver3d.isBaseOf`
  原先也按 label 判基准，而最新归档版本按口径显示原名（`PL-12`），与本地同名实例标签一模一样，两枚都被染绿。
  改为只认实例 id；3D 探针补反证（本地 `PL-12` + `PL-12@2.63.0.5`）。修正提交 `87cec88`，重推 lastest `81d9b5f5`，
  重跑 refresh-upstream #49770755382 成功（force，归档幂等 kept）；线上 `maneuver3d.js` 的 sha256 与源码一致，
  真浏览器重验：本地 `PL-12` 为基准（绿、加粗）时最新归档实例 `PL-12@2.63.0.9` 不再是基准（红细线），机动包线同。


## 75. 版本只展示实际有变化的（P2.1：内容去重 + 逐弹 changes，2026-12-18）

- 用户反馈（2026-12-17，截图里 `il_python_4` 的 ⓘ 下拉列了全部归档 tag）：「以 python4 为例，这个文件根本没有这么频繁变化，应当只展示实际有变化的版本。同理没变化的版本也没必要存档」。
  实测线上 16→19 个 tag 里绝大多数是整份数据与前一版完全相同的重复（2.63.0.9/.12/.13/.14/.15/.17/.18/.20/.24/.26 等）；`il_python_4` 只在 2.62.0.33 出现时变过一次。
- **`scripts/archive_version.py` 重写**（CLI 不变：`--tag <ver> --out <versions>/<ver>`）：
  - `content_digest(catalog, maneuver, tag)` = sha256 over 规范化后的整份产物：去掉 `generated_utc`、`solver.data_version`、每行 `resource` 的 `upstream/<tag>/` 前缀；missiles/unsupported/unmeasurable 按 key、tracks 按 (key, alt, speed) 排序。
  - 新 tag 指纹 == 已存 canonical ⇒ `stored=False`：**不建目录**，只写 `aliases[tag]=canonical`、`latest_tag=tag`；指纹不同才写 `versions/<tag>/…`。旧管线遗留的重复目录自动识成别名并 prune（`shutil.rmtree`）。
  - `versions/index.json` 升 **schema 2**：`latest_tag`（最新见过的上游 tag，可能是别名）、`versions`（只列 canonical，最早出现该内容的 tag，倒序）、`aliases`、`changes`（{弹 key: [它的数据实际有变化的 canonical tag…]}；每次归档从全部 canonical 重算，基线算「首次出现」；被删除的版本不列）。
  - 幂等：同 tag 内容没变时沿用旧 meta 的 generated_utc；索引除 generated_utc 外全同则沿用旧时间戳 → 反复归档字节不变（force 重跑不会产生无意义 diff）。
- **sitebuild**：`_versions_payload()` 透传 `latest_tag` / `aliases` / `changes`（校验 tag 形状；`changes` 只留 canonical tag，旧 schema 1 仍按 versions+（无 changes）透传）。内嵌 versions.js 约 9.8 KB（原 ~1.9 KB）。
- **前端**：
  - `versionstore.js` 加 `canonTags()/aliases()/canonOf()/changesOf()/latestUpstreamTag()/latestTag()`；`latestTag()` 返回「最新数据」的 canonical（旧 `latest_tag` 是别名时落到 canonical）——`displayName` 对最新上游 tag、最新 canonical 及其别名都显示原名，其它非最新 canonical 加 ` (tag)`。
  - `load()/status()/desc()/errorOf()/retry()/hasMissile()/resolve()` 都经 `canonKey`：旧存档里的别名 tag（如 2.63.0.18）自动落到 canonical（2.63.0.5）的存档目录与缓存；`app.js` 的 `poolNorm/poolUnpack` 也经 `poolCanonTag` 规范化旧 localStorage。另修：ⓘ 的 onclick 现在传实例对象 `verOpen(it)`（原来传 id 字符串在带 tag 的实例上会丢 tag），且 `verOpen` 接受 id 字符串/对象/裸 key。
  - 弹窗 `verOpen` 的选项 =「本地数据（当前站内版本）」+ `changesOf(it.key).tags`（只列这枚弹实际有变化的 canonical 版本，倒序；当前已选 tag 即使被筛掉也保留）；desc 写「共 N 个实际有变化的历史版本」。旧 schema 1 索引（`changesOf.known=false`）退回列出全部 canonical。
  - 例：`il_python_4` → 本地 + `2.62.0.33` 一项；`PL-12` → 2.58.0.35 / 2.56.0.46 / 2.55.1.121；`MICA` → 2.61.0.65 / 2.58.0.35 / 2.56.0.46 / 2.55.1.121；没变过的弹不列历史版本。
- **验证**：`tests/test_version_select.py` 增 5 项（16 项全过）：archive 去重（同内容别名不建目录、只改一个弹只记它、基线、幂等字节相同）；旧重复目录 prune；loader schema2（canonical/alias/changes、别名 load 只打 canonical URL、旧 schema1 回退）；sitebuild 透传与坏 tag 拒绝；dialog 过滤源码契约。本地 playwright 真浏览器（用 19 版重放出的 8 canonical 目录构建站点）：PL-12 下拉 4 项、MICA 5 项、cn_pl10 2 项；保存 2.58.0.35 正常加载；点 ⓘ 归档实例正常；旧 localStorage `2.63.0.18` 读入变 canonical `2.63.0.5` 且显示原名；资源请求只打 canonical 目录。
- **线上重放**（19 个 tag）：canonical 8 个（2.55.1.121 / 2.56.0.46 / 2.58.0.35 / 2.61.0.65 / 2.62.0.25 / 2.62.0.33 / 2.62.0.34 / 2.63.0.5，共 29.3 MB，原 19 个目录 ~73 MB）；11 个别名（2.62.0.35→2.62.0.34 等；2.63.0.9/.12/.13/.14/.15/.17/.18/.20/.24/.26→2.63.0.5）。`il_python_4` changes=['2.62.0.33']。
- **全量自检与上线**：全量 856 项 = **828 通过 / 28 跳过 / 0 失败**（571 s）；提交 `3ee3a32`，lastest 快照 `e24c9bcb`，云端 force run `50449244541` 成功。
  gh-pages 的 `versions/` 从 19 个 tag 目录收敛为 **8 个 canonical**（11 个别名只在 `versions/index.json` 的 aliases 里），线上索引 schema 2、9875 B；
  `versions.js`/`versions.json` 与线上 `versions/index.json` 逐字段相等（latest_tag=2.63.0.26）；被删的旧目录（如 2.63.0.26）返回 404，canonical 2.63.0.5 仍 200；
  线上 `app.js` sha 前 8 位 `833957e3`、`versionstore.js` `d8d35bcb`（均为新版）。真浏览器打线上站点：`il_python_4` 的 ⓘ 下拉只剩「本地数据（当前站内版本）」+「数据版本 2.62.0.33」（desc 写「共 1 个实际有变化的历史版本」），保存后读到归档并画出 `il_python_4 (2.62.0.33)` 点；PL-12 下拉只剩 2.58.0.35 / 2.56.0.46 / 2.55.1.121。

## 76. 机动沙盒：开始机动标点 + 右下局部放大；9X/R-73/R-74 延迟与分段 PID 复核（2026-12-27）

- 用户新任务（2026-12-27）：「机动沙盒这张图添加标点展示开始机动也就是考虑机动延迟后的时间和位置。并在轨迹最不容易到达的右下角放这些位置的局部放大图。同时 9X、R73、R74 这类多段 PID 的我游戏实测会先较为直飞一段距离再猛回头，疑似为分段 PID 影响。」随后更正：游戏实测有直飞猛回头，而网站基本看不出，正在排查是我们的机动延迟还是分段 PID 做错了。
- **实现（只改前端 + 文档/测试，不重算 results，不改内核物理）**：
  - `maneuver3d.js`：`M.delayFor()` 从 payload 的 `missiles[]` 读 `delay_s`（`trackFor` 补回 `delay_s`、`t_end_s`）；`M.startPoint(track)` 按 `delay_s / t_end_s` 在 `left` 采样点间线性插值（9 s / 61 点，0.15 s/点；delay=1.0 s 得 x≈369.3 m 而非取最近点 391 m）；`M.trackSlice` 截初始段；`M.insetRectOf/insetInnerOf` 固定右下角。
  - 每条已选轨迹在开始机动点画空心菱形 + 实心圆心（基准加大加粗），`<title>`/`data-start-t/x/z` 写时间与 (x,z)；`drawLaunch` 文字移到轴线下避免盖住 z=0 标点。
  - 右下角局部放大图（252×184，距右/下 12 px，卡片不透明底来自 CSS 变量）：x/z 同比例（`fitPoints` 一个 s）、只画每枚弹从发射到 `min(track_duration_s, max(delay_s)+1.35 s)` 的 slice，带自身坐标刻度与同样标点；主图缩放时 inset 不漂移（node 探针钉住）。图例/读图说明/index.html 副标题更新；`.m3d-inset-bg` 用 `var(--card)`/`var(--line)`（不新增色值）。
  - `index.html` 副标题加「◇ 开始机动（延迟结束）· 右下为局部放大」；读图说明写清 `t = delay_s = warmUpTime + timeOut`、位置插值、悬停读 t/x/z；点明 9X/R-73/R-74 的 `warmUpTime=1.0 s` 与分段 PID 情况。
- **「网站看不出」复核（线上 payload 2.63.0.47 + 本地 2.62.0.21 内核实跑）**：
  - 线上 9X/R-73/R-74M/R-74M2 的 `delay_s` 都是 1.0 s（PL-12/MICA 0.3 s）；11 km/300 m/s 网格点 9X 延迟点 (369.3 m, 0)，z 到 1.20 s 还是 0、1.35 s 才 4 m、1.5 s 11 m、2.1 s 87 m；R-73 (373.0, 0)、R-74M2 (363.7, 0)。数据里本来就有直飞段，只是主图 5 km 横跨下 ~1 s 只有 ~10 px，远看不出。
  - 内核实跑 9X（有延迟 1.0 s vs delay=0）：有延迟时法向过载 t≤1.0 s 为 ~0.8–1.0 G，1.10 s 2.6 G → 1.15 s 8.4 → 1.20 s 13.1 → 1.25 s 17.8 → 1.30 s 20.8 G；delay=0 时 0.4 s 已 15.1 G（z 3.1 m）没有直飞平台。⇒ 先直飞后猛拉主要来自当前 `delay_s`（warmUpTime=1.0），不是分段 PID 独自制造。
  - 分段 PID：这批弹确实有 `guidanceAutopilot.pid0..pid3` 时间表（2.62.0.21：9X 0.8/1.5/5.25/5.3 s；R-73/R-74M 0.8/1.5/4.8/4.9 s；R-74M2 末段 6.25/6.3 s）；内核 `Controller.pid()` 用 `_interp` 随 age 线性插值 `prop/intg/diff/intgLim`，沙盒 `max_turn_class` 延迟结束后调用的就是这个同一个 controller.pid（PID 未被绕过）。本轮**未改**延迟公式与 PID 插值（若后续排查确认口径要改，改数据层/内核重算后标点与 inset 自动跟随，无需再改前端）。
- **判据**：`tests/test_maneuver.py` 新增 3 项（`test_maneuver_start_point_and_inset_math`、`test_maneuver3d_renders_start_markers_and_lower_right_inset`、`test_maneuver_page_copy_documents_delay_markers_and_staged_pid`）。`-k maneuver` 69/69 通过，`-k version_select` 16/16、`-k static_pool_page` 60/60、`-k backend_injection` 17/17；全量 856→**859** 项，make_dist --sync-docs 更新 DISTRIBUTION/README.app 计数；全量 831 通过 / 28 跳过 / 0 失败。
- 文档：`docs/MANEUVER-ENVELOPE.md` 追加 §15（实现 + 数值复核 + PID 说明）；真浏览器（本地 2.63.0.47 数据）验证 13 弹选择：13 个主图标点 + 13 个 inset 标点、inset 标题/刻度/轨迹正常，`il_python_4` t=1.2 s x=474.33 m、9X t=1.0 s x=369 m、R-73 x=372.44 m、R-74M2 x=363.67 m；DOM `<title>` 显示 t/x/z。
- **上线（2026-12-27 17:10）**：提交 `bbd92c0`，lastest `f4bfdebd`；云端 `refresh-upstream.yml` force run `52085967551` 成功（gh-pages 当前 `ef2bcb1f`）。线上 `maneuver3d.js` = 50728 B（含 `m3d-inset`）、`index.html` 副标题有「◇ 开始机动（延迟结束）· 右下为局部放大」；真浏览器线上 13 弹选择：主图 13 个开始机动标点 + inset 13 个标点 + inset 标题/刻度/轨迹正常，读图说明已出现延迟标点与分段 PID 两条。`il_python_4` title「t=1.2 s · x=474 m，z=0 m」，9X「t=1.0 s · x=369 m」，R-73 x=372.44 m，R-74M2 x=363.67 m；最新线上索引仍 schema 2 / latest 2.63.0.47。
  （注：刚发布时 CDN 仍缓存旧 `maneuver3d.js`/`app.js` 一小会儿，带缓存参数刷新即拿到新版；页面内脚本用 `?v=hash`，正常刷新也会拿新 hash。）

## 77. 机动沙盒：inset 内显示可见的时间/距离数据标签（2026-12-28）

- 用户反馈（2026-12-28，配图）：「标点可见，但我需要的是时间、距离的数据标签」——上一轮只在菱形 `<title>` 悬停里给 t/x/z，截图上没有时间/距离文字。
- **实现**：
  - `maneuver3d.js` 的 `M.startPoint()` 新增 `dist_m = hypot(x,z)`（距发射点距离；延迟期间直飞 z=0，所以就是前向距离 x）；主图/inset 标点的 `data-start-d`、`<title>` 同步。
  - inset 内每个开始机动菱形旁新增**可见标签**：格式 `1.0s · 369m`（时间(s) · 距发射点(m)），7 px 小字 + `.m3d-startlabel{paint-order:stroke;stroke:var(--card);stroke-width:2.4px;stroke-linejoin:round}` 描边；细引线用该弹曲线色把标签连回菱形。
  - 标签排版改成行式 `M.packStartLabels(items, bands, opt)`：优先用 inset 里 z=0 线下方空白带、不够再用上方；每行按「新标签自身宽度 + 3px gap」避让，在带内按自框宽度分行（行距 = h+1.2）。inset 宽度 252→270（高 184 不变）让每行最多 4 个 7px 标签；13 弹选择全部 `data-kept=1`、无互压。底部说明改「标签：时间(s) · 距发射点(m) · x/z 同比例」；图例第三行与 app.js 读图说明同步。
  - 主图上的 13 个标点仍挤在原点几十像素内，所以文字标签只画在右下局部放大图中；主图悬停仍给 x/z。
  - ⚠ 这次修了两个自己踩的坑：① 初版沿菱形外侧逐个候选，但 13 个标签只有 1 列/行、行距 11px < 标签高+间距 ⇒ 全部退回 fallback 互压；改成真正的行式表格 + 零点线下空白带后全部排开（② 行内避让一开始只判新标签起点，忘了减掉自身宽度，测试立即抓到；已修为 `[b.x0-gap-w, b.x1+gap]`）。
- **判据**（`tests/test_maneuver.py`）：math 测试增 `dist_m` 逐值（p1=40、p2=hypot(90,4)、p3=hypot(105,7)、p9=hypot(120,10)）与两个挤在一起的标签必须分开；render 测试增 3 个 `.m3d-startlabel`：`0.2s · 40m` / `0.45s · 91m` / `0.0s · 0m`，都在 inset 且 `data-kept=1`、data-start-d 有值；copy 测试增标签/halo 契约。`-k maneuver` 69/69、`-k version_select` 16/16。全量项数仍 859（未加新测试函数，只加断言）。
- **真浏览器**（live 2.63.0.47 数据、13 弹选择）验证：inset 13 个标签全部可见、无重叠，`data-kept=1`；示例：9X「1.0s · 369m」、R-74M2「1.0s · 364m」、il_python_4「1.2s · 474m」、su_pl5e2「1.5s · 845m」；单选 9X 也显示「1.0s · 369m」。
- 文档：`docs/MANEUVER-ENVELOPE.md` §15.3。
- **上线（2026-12-28 13:04）**：提交 `800922d`，lastest `89fc4e2f`，云端 force run `52228481433` 成功（gh-pages `29bfb8ad`）；线上 `maneuver3d.js` 56763 B = 工作区新版，含 `m3d-startlabel` / `packStartLabels`。真浏览器线上 13 弹选择：13 个可见标签全部 `data-kept=1`、无互压；`1.2s · 545m`、`1.5s · 845m`、`1.0s · 369m`、`1.0s · 364m` 等值正确；单测全量 859 项 = 831 通过 / 28 跳过 / 0 失败（432.8 s，Makefile/docs 无需更新计数）。

## 78. 机动沙盒：开始机动时间/距离标签带曲线颜色（2026-12-28 追加）

- 用户反馈：「标签页带颜色或者名字方便区分喵」。选择「带颜色」：inset 内时间/距离标签 `.m3d-startlabel` 的 fill 由统一灰 `st.text` 改为 `it.color`（与菱形、引线、该弹曲线、基准弹绿色一致）；不增加名称列，避免把 13 个标签撑成多行/挤爆 inset。
- 图例第三行改「右下局部放大标时间/距离，标签颜色同曲线」；inset 底部改「标签：时间(s) · 距发射点(m) · 文字颜色同曲线 · x/z 同比例」；app.js 读图说明加「标签文字颜色与该弹曲线一致」。
- 判据（tests/test_maneuver.py）：render 探针新增 `fill` 与 `trackColors`，断言三个测试标签分别等于各自曲线颜色、互不相同且非 `#555555`；copy 测试增 app.js 文案与 `fill: it.color`。`-k renders_start`/`-k page_copy` 通过；全量项数仍 859。
- 真浏览器（live 2.63.0.47、13 弹）：`fill` 与各 `.m3d-track path` stroke 逐项相等（9X #36d32f、R-74M2 #388E3C、il_python_4 #dc5985 等），13 个 `data-kept=1` 无互压，截图可读。
- 文档：`docs/MANEUVER-ENVELOPE.md` §15.4。
- **上线（2026-12-28 13:41）**：提交 `12214f9`，lastest `332cc780`，云端 force run `52233258954` 成功（gh-pages `d3c3ebe1`）；线上 `maneuver3d.js` 56786 B = 工作区新版，含 `fill: it.color`。真浏览器线上 13 弹：13 个 `.m3d-startlabel` 全部 `data-kept=1`、`fill` 与各自曲线 stroke 一致（uk_aim132 #D32F2F、su_pl5e2 #2f5fd3、il_python_3 #a5dc59、9m #ab249a 等）；全量项数仍 859，`-k maneuver` 69/69。

## 79. 2026-12-31 紧急加更：inset 改左下角 + 隐藏/显示开关；PL-15 双脉冲加「仅一级」独立点

- **A. 局部放大图改左下角 + 开关**（`maneuver3d.js`）：`M.TOGGLE={w:118,h:21,gap:6,margin:12}`；`insetRectOf` 改为 x=rect.x+12（y = toggle.y-6-h，仍 270×184），不再贴右；`insetToggleRectOf` 固定于主画区左下角（rect.x+12, rect.bottom-12-21）。SVG `g.m3d-inset-toggle[role=button][tabindex=0]` 带方框✓/空框 + 「隐藏局部放大/显示局部放大」；状态 `host._m3dInsetHidden`，`M.insetHiddenOf/setInsetHidden/toggleInset`，点击或 Enter/Space 切换后 `M.redraw()`；隐藏只去掉 inset 及其局部轨迹/数据标签，主图开始机动标点/曲线与开关仍在。CSS `.m3d-toggle-bg`/`.m3d-inset-toggle`。图例、index.html 副标题、app.js 读图说明改「左下」并写明可隐藏/显示。旧 §15.1–15.4 的“右下角”位置被覆盖。
- **B. PL-15 双脉冲的「只燃烧一级」独立点（远射性能散点）**：用户确认口径「实质上类似于一枚单独的弹，拥有独立坐标，选 PL-15 时就会同时添加这两个点」。
  - `catalog.py`：`SCHEMA=4`；`stage1_point_of('cn_pl15')` = `{dv: vacuum_dv(stages[:1]), bc/gamma/ginv: bg.point_of_mass(entry, stages[0][1]), dry_kg: m1}`；只有 cn_pl15 行带可选 `stage1`；`bg.point_of_mass()` 新增（与 point_of 共用 _point，仅换燃尽质量）。
  - 本地 2.62.0.21 重算 `results/missile_catalog.json`（schema 4）：主点 ΔV=1306.363, β=3063.965, γ=92.876, ginv=0.010767；仅一级 ΔV=1016.215, β=3475.926, γ=105.363, ginv=0.009491, dry_kg=135。
  - `figs2d.js`：buildSel 选中 cn_pl15 且有 stage1 时自动再 push 一个独立点（inst=`cn_pl15~stage1`、label=`PL-15（仅一级）`、同色空心圆 hollow=true、独立 dv/bc/ginv（gamma 只在目录 stage1 里，figs2d 有零物理词检查）、title 标「只烧第一脉冲」）；`dots()` 支持 hollow（fill #ffffff / stroke=点色 / stroke-width 1.8 / data-hollow=1）；renderPlane、renderBg 均透传 hollow；旧归档无 stage1 时只画主点（向后兼容）。
- **测试**：`test_catalog.py` +1（仅 PL-15 有 stage1、ΔV 更小、β 更大、ginv 更小、helper 一致）；`test_figs2d.py` +1 node 探针（两张图各 2 点、inst/hollow/填色/标题/坐标、无 stage1 回退 1 点、PL-12+PL-15 混合 3 点）；`tests/test_maneuver.py` math/render/copy 断言更新（左下方、`tog`、点击切换隐藏→显示循环、旧右下表述删掉）。全量项数 859→**861**（+2），后续 `make_dist --sync-docs` 更新计数。
- **真浏览器**：live 数据 13 弹：左下方 inset、13 个彩色时间/距离标签；点开关后 inset 与 13 标签消失、主图 13 个标点仍在、按钮文案变「显示局部放大」，再点恢复。本地新 catalog 选 PL-15：ΔV–β 图 2 点（cn_pl15 实心 + cn_pl15~stage1 空心），标签 PL-15 / PL-15（仅一级），坐标 (1306.4,3064.0)/(1016.2,3475.9)；β–ginv 图同样 2 点（3064/3475.9, 0.01077/0.00949）。
- 文档：`docs/MANEUVER-ENVELOPE.md` §15.5 + §16。
- **上线（2026-12-31 08:39）**：提交 `926b480`，lastest `cea2e8e7`，云端 force run `52871585592` 成功（gh-pages `b349a074`）；线上 `maneuver3d.js` 59815 B、`figs2d.js` 44755 B = 工作区新版；live `catalog.js` = schema 4，`cn_pl15.stage1` 与本地一致（dv 1016.215、bc 3475.926、ginv 0.009491）。真浏览器线上验证：第 1 张远射散点图选 PL-15 同时出现 `cn_pl15`（实心，ΔV 1306.4/β3064.0）与 `cn_pl15~stage1`（空心，ΔV1016.2/β3475.9，data-hollow=1）两个点，图2 同样 2 点；线上13 弹机动沙盒：inset rect (64,285,270,184) 在左下、13 个彩色标签，点开关→inset=false/labels=0/main=13/按钮「显示局部放大」，再点→inset=true/labels=13/「隐藏局部放大」。全量 861 项 = 833 通过 / 28 跳过 / 0 失败（334.4 s）。
  （线上 `cn_pl15` 主点显示名沿用活目录里的 key；`仅一级` 点的标签自动继承主点 label，所以线上显示 `cn_pl15（仅一级）`，本地带显示名表时显示 `PL-15（仅一级）`。）

## 80. 2026-12-31 追加：三维空间图同步 PL-15「仅一级」独立点

- 用户反馈：「三维空间图没有同步」。`fig3.js modelOf(catalog, keys, st)`：仅当 keys 显式含 cn_pl15 且行有 stage1 时，主点后追加同 key、label + '（仅一级）'、dv/beta/ginv=stage1、hollow:true；追加在 fig3Axes 之前，轴域包住仅一级点；keys=null 旧口径不变。
- `viewer.buildCloud()`：hollow 点不进 disc `B_HIT`，改走现成 ring `B_MISS`（FS_RING，size 0.032，主点 disc size 0.020）→ 3D 空心环；颜色沿用 key/baseKey 规则，标签由 paintLabels 的 d.points 自动带上；无 stage1 的旧归档仍只画主点。
- 测试：tests/test_fig3_static.py NODE_HOST 增 models 输出 + `test_fig3_model_syncs_the_pl15_stage1_hollow_point`（2 点、hollow、stage1 坐标、轴域包住、无 stage1 回退 1 点、PL-12 仅 1 点）；`-k fig3` 87 通过/3 跳过/0 失败；全量 861→862，make_dist --sync-docs。
- 文档：`docs/MANEUVER-ENVELOPE.md` §16.1。
- **上线（2026-12-31 09:06）**：提交 `6478f71`，lastest `70c9c7a6`，云端 force run `52875076173` 成功（gh-pages `94002619`）；线上 `fig3.js` 63867 B = 工作区新版，含「（仅一级）」/`hollow`/`B_MISS` 环绘制。真浏览器线上选 `cn_pl15`：3D `#fig3host .fig3-lbl` = `cn_pl15`、`cn_pl15（仅一级）`；`POOL.views.fig3.stats().points = 2`，三轴域 dv [998.806,1323.772]、beta [3003.964705,3535.926346]、ginv [0.008591,0.011667]（包住仅一级点）；同一选择下 ΔV–β 与 β–ginv 两张图各 2 个 `g.pt`。画布像素聚类：空心环 14×14 px（物理像素中心 662,221）、主点 5×7 px（285,489），两点均实际绘制（主点贴近盒角、与 0.0115 刻度字相邻，视觉较不显眼）；截图 `.tmp_p2/pl15_stage1_fig3_live.png`。全量 862 项 = 834 通过 / 28 跳过 / 0 失败（573.5 s）。

## 81. 2026-12-31 机动沙盒图视口重做：缩放 + 拖动平移（从头构建）

用户口径：「为机动沙盒图加入缩放能力，不参考此前旧版的缩放实现，从头构建」「不止缩放，还有有拖动能力」。

- 旧实现整套删除：`maneuver3d.js` 的 `M.ZOOM / M.zoomOf / M.zoomSet / M.scaled / M.resetZoom / bindZoom`、宿主 `_m3dZoom / _m3dZoomBound`、`fit.panX/panY` 全部移除（`maneuver2d.js` 的图1 不缩放口径不变）。
- 新视口 `host._m3dViewport = { k, dx, dy }`：k 相对 `fitPoints` 的倍数（1..40）；dx/dy 是相对画区中心、以 viewBox 像素计的平移；屏幕 = 画区中心 + k·(适配投影−画区中心) + (dx,dy)，只有唯一比例 `s·k`（放大后圆还是圆）。
- 新纯函数：`viewClamp / viewStateOf / viewStateSet / viewFit / viewZoomedAt（指针锚定）/ viewPanned（1:1）/ clientToView（getScreenCTM 优先，bbox + preserveAspectRatio 兜底）/ insidePlot`；平移夹取 |dx| ≤ (k−1)·w/2、|dy| ≤ (k−1)·h/2（放大后的原画区始终盖满框线，拖不出空白也丢不了图）。
- 交互：框线内滚轮以指针为锚缩放（框外放行页面滚动，仍是先 `insidePlot` 再 `preventDefault`）；放大后按住拖动平移（move/up 监听挂 window，pointercancel/blur 兜底，非主键、非主指针、inset 开关上按下不启动；光标 grab/grabbing；放大时 SVG touch-action:none）；双击复位；−/＋/⟲ 走 `M3.zoomBy` / `M3.resetView`；标题栏新 `#man3zoom` 经 `M.onViewChange` → app.js `manSyncZoom()` 显示「缩放 N×」；放大/平移后末端已出框的轨迹不画末端标签；inset 与隐藏开关仍固定不动。
- 文案：index.html 卡片副标题/读图说明改「框线内滚轮缩放 · 按住拖动平移 · 双击复位」，按钮 title 注明以图心为锚；app.js 图注同步；`docs/MANEUVER-ENVELOPE.md` 新 §17，§9/§12.1 旧缩放口径标注为被 §17 取代。
- 测试：`tests/test_maneuver.py` 把 2 条旧缩放判据替换为 5 条新判据（旧出口整套不存在/新纯函数与事件接线/框线判定与反证；node 算视口纯数学；node DOM 桩真喂 wheel+pointer 事件）；`test_sandbox_view_model…` 验 3× 等比例、锚点前后误差 <1e-9、`viewZoomedAt(k=2→3.4, 锚点)` = {dx:−42, dy:28}、k=2 夹取 ±286/±237、clientToView（1440×1120 → 2×，client(610,320)→view(300,150)）；交互探针验框外滚轮不拦不缩、框内放大且 preventDefault、拖动 (40,15) 的 1:1、越界夹取、pointerup 清监听、双击复位、适配视图/inset 开关上不启动拖动。全量 862→**865 项 = 837 通过 / 28 跳过 / 0 失败**（276.8 s）。
- 真浏览器（本地站，左栏 13 枚选中、11 枚有轨迹）：滚轮 (670,401) −240 → `k=1.43294, dx=16.2787, dy=−3.6321`，锚点反算 (300.12,279.82)；按钮 + 两次 → k=1.8225；拖动 (670,401)→(720,430) → dx 16.28→85.36、dy −3.63→36.43（≈ +69.08/+40.07 viewBox 像素，1:1）；拖动中 cursor=grabbing、松手 grab；双击复位 k=1/0/0；连续 + 到 40× 封顶；框线外顶边滚轮 view 不变且页面滚动 +200px；框线内滚轮 view 变而页面 scrollY 不动；缩放时点 inset 开关隐藏/显示后视口不变、11 个主菱形保留；标题栏显示「缩放 1.82×」。截图 `.tmp_p2/view_zoom_live_local.png`。
- **上线（2026-12-31 11:15）**：提交 `79cf9b7`，lastest `9ef69b32`，云端 force run `52891961851` 成功（gh-pages `4d3ec43c`）；线上 `maneuver3d.js` 68092 B = 工作区（含 `M.viewClamp`/`M.zoomBy`/`pointermove`，旧 `zoomOf` 已无），线上 `app.js` 含 `manSyncZoom`/`onViewChange`，`index.html` 含 `#man3zoom` 与「按住拖动平移」。
  真浏览器线上（左栏 13 枚、已渲染 13 枚）：滚轮在 (633,452) −240 → k=1.43294、dx=38.4104、dy=−34.0793，锚点反算 (249.78,349.91)（鼠标处为 250,350）；＋按钮 → k=1.35；拖动 (633,452)→(683,482) → dx 38.41→107.49、dy −34.08→7.37（+69.08/+41.45 viewBox 像素，1:1 屏幕位移）；拖动中 cursor=grabbing、松手 grab；双击与 ⟲ 都复位到 1/0/0；框线外顶边滚轮不缩放且页面滚动 +200px；标题栏显示「缩放 1.43×」；13 个 inset 标签与 13 个主图开始机动菱形在缩放/拖动后保持不变。截图 `.tmp_p2/view_zoom_live.png`。

## 82. 2027-01-01 局部放大图可像图片一样拖边框/四角改大小

用户口径：「顺手小功能：局部放大图像图片一样可以拖住边框和顶点改变窗口尺寸」。

- 交互：局部放大图的边框上画 8 个手柄（4 角 + 4 边中点），另有整圈 8px 透明边框命中带。拖边只改那一维（对边固定），拖角同时改宽高；四角优先命中；不翻面。命中用 `M.insetDirAt` 纯几何，不依赖节点。
- 约束：最小 180×120；不超出主画区；底边不超过开关上方 6px（开关始终可点）；默认仍是左下角 270×184（`{64,285,270,184}`）。
- 状态 `host._m3dInsetBox = {x, y, w, h}`（viewBox 坐标），重画 / 切弹 / 主图缩放 / 隐藏再显示都保留；读走 `M.insetBoxOf`、写走 `M.insetBoxSet`、纯几何 `M.insetClamp / insetResized / insetDirAt / insetCursorOf`。
- pointerdown 优先级：① inset 边框/四角/四边命中 → 改 inset 尺寸（任何主图缩放级别都可用）；② 点在 inset 内部 → 不拖主图（小窗独立）；③ 否则、主图已放大 → 拖主图平移。移动/松手用上一轮的 `followPointer` 挂 window；改尺寸时主图视口不变。
- 渲染：`drawInset(..., box)` 用宿主 box；手柄/透明边框只在 inset 可见时画（隐藏时全消失）；x 刻度数随 inner.w 自适应（2..6）；下方注脚按宽度选长/中/短文案；CSS 只用 `var(--card/--line/--accent)`；光标按 `data-inset-dir`。
- 文案：index.html 卡片副标题在「左下为局部放大（可隐藏/显示）」后加「可拖边框/角改大小」；app.js 读图说明加一段（拖边/拖角/最小 180×120/尺寸保留）。
- 判据：`-k inset` 5 项（纯数学扩展、DOM 桩事件、渲染手柄+自定义 box+夹取+隐藏、CSS/文案）；`-k maneuver` 74 通过；全量 865→**867 项 = 839 通过 / 28 跳过 / 0 失败**（332.0 s）。
- 真浏览器本地（13 枚选中、11 枚有轨迹）：右边框中点拖 +60px → w 270→352.896；再向左拖 300px → 夹到 w=180；左上角拖 (−40,−20)px → `{x:52, y:257.368, w:192, h:211.632}`（x 夹到主画区左边）；底边向上拖 100px → h 夹到 120；主图放大 1.35× 后 inset 尺寸不变、主图平移仍可；在 inset 内按下拖动主图不动；左下开关隐藏/显示后尺寸保留、隐藏时手柄 0、显示后 8 个手柄仍在；最后把右边拖到 w=380.528、上边拖到 h=253.080（y=215.920），11 个局部标签仍可见。截图 `.tmp_p2/inset_resize_final.png`。
- 文档：`docs/MANEUVER-ENVELOPE.md` §18。
