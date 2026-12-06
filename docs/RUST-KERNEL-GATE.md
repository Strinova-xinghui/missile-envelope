# 把「版本门禁放开」移植到 `rust-kernel` 分支（2026-12-04）

这份文档 + 同目录的 `rust-kernel-gate.patch` 是**给 `rust-kernel` 分支用**的。

## 为什么不能 cherry-pick

`rust-kernel` 与 `realtime-coords` **没有共同祖先**（`git merge-base` 为空，
`rev-list --left-right --count` = `25 13`）。那边 `vendor/wt-missile/wt_missile.py` 是
`DAD09CAEA2C3…`（缺 2026-12-01 的 `propulsionAutopilot` 改动），所以只能**手工移植**。

## 三步

```powershell
cd E:\导弹包线图                       # 分支 rust-kernel
git apply -p1 --verbose docs\rust-kernel-gate.patch
```

落地后 `vendor/wt-missile/wt_missile.py` 的 SHA-256 必须是
**`353A2C44B633A0FD8FA5ADC4CADC651FA65A61C5B49EC2669E5EBD3D3D12F1195`**（147 967 B）。

然后再改两处身份（不改就等于"内核换了、外壳还在报旧哈希"，`load_solver()` 会直接抛）：

1. `src/missile_sim/solver.py` 的 `SOLVER_SHA256` ⇒ `353a2c44b633a0fd8fa5adc4cadc651fa65a61c5b49ec2669e5ebd3d3d12f1195`；
2. `vendor/wt-missile/VENDOR.md` 的「求解器源码 SHA-256」那一行同步，并注明
   「2026-12-04 放开版本门禁（数据可换版本；步长依据仍标 `timing_basis`）」。

## 那条分支还差一步：版本通道

门禁放开之后，`solver.run()` **仍然读不到**登记进来的新数据，因为那边的
`scenario_dict()` 把 `"version"` 写死成 `VERSION_28`（与 `realtime-coords` 本轮修掉的是同一个坑）。
补齐方式与本仓一致（源码见 `src/missile_sim/solver.py` 的 `resolve_version()` 一节）：

| 位置 | 改法 |
| --- | --- |
| `solver.py` | 加 `default_version()` / `registered_versions()` / `resolve_version()`（未登记抛 `SolverUnavailable`；登记过别的版本又没传 ⇒ 只告警一次） |
| `scenario_dict(...)` | 多一个 `version=None` 参数，`"version": resolve_version(version)` |
| `_simulate / _simulate_rust / run / plan_ignition / cpa_of` | 逐层透传 `version`（Rust 那条在 `kernel_v2.cf_config()` 里按 `s["version"]` 取 profile，**同一条门**） |
| `identity()` / `shot_from()` | 如实写 `data_version`（数据版本）与 `timing_basis`（步长依据），不要把两者混成一个 `version` |
| `engine.cache_key()` | 把 `version` 并进键，并 `CACHE_SCHEMA += 1`（否则两版数据互相命中缓存且看不出来） |

## 已在本机验证过什么（2026-12-04）

拿 `rust-kernel` 那份 `wt_missile.py` 的**副本**打上补丁（不是改主检出），然后：

| 检查 | 结果 |
| --- | --- |
| `register_version("2.61.0.64", …)` + `set_profiles(...)` | ✅ 登记成功，`PROFILES_BY_VERSION` 变成 `['2.59.0.28', '2.61.0.64']` |
| `load_profile("cn_pl12", "2.61.0.64")` | ✅ `mass=198.0`、`resource='upstream/2.61.0.64/cn_pl12'`、`timing_basis='2.59.0.28'` |
| Python 内核 `scene_simulate(...)` 2.59 vs 2.61 | ✅ **逐位相同**：`t=34.202621 / v=737.958277` |
| **Rust 路径**（那边 `kernel_v2` + `rust/wt-kernel/target/release/wt_kernel.dll`） | ✅ **逐位相同**：`t=34.202623 / v=737.958450`（Rust 与 Python 本来就有 2e-6 的末位差，两版数据之间 0 差） |
| `validate(version='9.9.9.9')` | ✅ 仍然拒绝：`No data registered for version '9.9.9.9'` |
| `fastmode` + 非 .28 的步长依据 | ✅ 仍然拒绝（`fastmode is verified only for data whose timing basis is 2.59.0.28`） |

## ✅ 已落地（2026-12-04）

这条分支上的提交是 **`899febe`**（`rust-kernel`，在 `6114645` 之上），一次改 7 个文件：

| 文件 | 改了什么 |
| --- | --- |
| `vendor/wt-missile/wt_missile.py` | 门禁补丁（本目录的 `rust-kernel-gate.patch`），新 SHA `353a2c44…1195` |
| `vendor/wt-missile/VENDOR.md` | 同步 SHA + 注明「数据可换版本，步长依据仍标 timing_basis」 |
| `src/missile_sim/solver.py` | `resolve_version` + 全链 `version` 透传 + `identity` 分写 `timing_basis`/`data_version` |
| `src/missile_sim/engine.py` | 数据版本进缓存键（`CACHE_SCHEMA 6 → 7`）、`Engine(version=)` 透传 |
| `src/missile_sim/spec.py` | `Shot.data_version` |
| `src/missile_sim/kernel_v2.py` | `solve / solve_many / run / _shot_of` 也带 `version`（否则这几条入口仍静默读 2.59） |
| `tests/test_a5_separation.py` | 解算计数桩跟随 `_simulate` 新签名 |

落地时的验证（本机真实 `rust/wt-kernel/target/release/wt_kernel.dll`，`rust-native`）：

* 2.61.0.64 的 PL-12 与 2.59 **逐位相同**：`t=45.186109 / v=615.456632`；
* 未登记版本仍拒；`-W error::RuntimeWarning` 下没有任何「没传版本」的告警残留（说明每条入口都带上了版本）；
* `-k solver_api` 23/0、`-k a5_separation` 9/0、`-k pool_mapping` 17/0。

⚠ 早先（本会话前半段）这里写的是「主检出对沙箱只读、提交不了」。切到完全权限后已按本文三步落地，
原始障碍（既有文件 `PermissionError`、`git worktree add` 死在 `cannot lock ref`）不再存在。
