# -*- coding: utf-8 -*-
"""内核在**没有游戏数据**的机器上也要能 import（2026-12-05：托管 CI 的前提）。

背景：GitHub Actions 的 runner 拿不到 `vendor/wt-missile/inputs/**`（权利归 Gaijin，不进仓库）。
以前内核在 import 期就 `read_bytes()` 那一份 `presets.json`，于是**连 import 都过不去** ——
云端一条命令都跑不了（本地自托管才绕得过去）。现在数据缺席时 PRESETS 为空、`INPUTS_ABSENT=True`，
任何**未登记**版本在 `load_profile` 里得到明确报错，而不是半路 FileNotFoundError。

判据落在**子进程 + 临时目录**上：把内核单文件拷到一个没有 `inputs/` 的目录再 import ——
这样测的就是真的"数据缺席"，不是打桩出来的。
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / "vendor" / "wt-missile"


def _run_in_dir(module_dir: Path, body: str) -> subprocess.CompletedProcess:
    code = "import sys\nsys.path.insert(0, %r)\n%s" % (str(module_dir), body)
    return subprocess.run([sys.executable, "-c", code],
                          capture_output=True, text=True, encoding="utf-8", timeout=120)


def test_kernel_imports_without_game_data_and_fails_loudly(tmp_path):
    """没有 inputs/ 时：import 成功、PRESETS 为空、未登记版本给出**明确**报错。"""
    d = tmp_path / "wt-missile"
    d.mkdir()
    shutil.copyfile(VENDOR / "wt_missile.py", d / "wt_missile.py")
    proc = _run_in_dir(d, (
        "import wt_missile as w\n"
        "print('FLAGS', w.INPUTS_ABSENT, len(w.PRESETS), len(w.PROFILES))\n"
        "try:\n"
        "    w.load_profile('cn_pl12')\n"
        "except ValueError as exc:\n"
        "    print('ERR', exc)\n"
    ))
    assert proc.returncode == 0, proc.stderr[-1200:]
    flags = proc.stdout.splitlines()[0].split()
    assert flags[1] == "True", "数据缺席时 INPUTS_ABSENT 必须是 True：" + proc.stdout
    assert flags[2] == "0" and flags[3] == "0", "数据缺席时 PRESETS/PROFILES 必须为空"
    assert "Unsupported missile cn_pl12" in proc.stdout, \
        "未登记版本要报 Unsupported missile（不是 FileNotFoundError）"


def test_kernel_reports_data_present_on_this_machine():
    """本机（数据在位）必须仍然是"完整"状态 —— 别把容错改成默认空表。"""
    sys.path.insert(0, str(VENDOR))
    try:
        import wt_missile
    finally:
        sys.path.remove(str(VENDOR))
    assert wt_missile.INPUTS_ABSENT is False
    assert len(wt_missile.PRESETS) == 168, "本机应当还是 2.59.0.28 那份 168 条预设"


def test_registered_version_still_works_without_game_data(tmp_path):
    """数据缺席时，**内存登记**的上游版本照样能算（托管 CI 走的就是这条路）。"""
    d = tmp_path / "wt-missile"
    d.mkdir()
    shutil.copyfile(VENDOR / "wt_missile.py", d / "wt_missile.py")
    proc = _run_in_dir(d, (
        "import wt_missile as w\n"
        "prof = {'rocket': {'caliber': 0.2, 'length': 3.0, 'mass': 100.0, 'wingAreaMult': 1.0}}\n"
        "w.register_version('9.9.9.9', {'fake_missile': prof})\n"
        "w.set_profiles('9.9.9.9', {'fake_missile': prof})\n"
        "print('REG', w.load_profile('fake_missile', '9.9.9.9')[1]['version'])\n"
    ))
    # 只要求"登记后能按名字取出来"；拒绝其他错误
    assert "REG 9.9.9.9" in proc.stdout, proc.stdout + proc.stderr[-600:]
