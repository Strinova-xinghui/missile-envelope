# -*- coding: utf-8 -*-
"""把**上游 Datamine 数据**接进内核（用户 2026-12-04 口径）。

背景：内核原来只认 `2.59.0.28` / `2.59.0.22` 两个版本（那两步长常量是从 .28 的 ELF 里逆出来的）。
现在放开成「登记制」：任何版本都能用，只要调用方显式声明**步长依据**。

三条纪律：

1. **不落盘**：上游 blkx 解析后只留在内存（`register_version` + `set_profiles`），
   仓库与外部分发仍然一个游戏数据字节都不含；
2. **如实标注**：`timing_basis` 会跟着产物走（`solver.identity()["timing_basis"]`），
   读者能看见「数据是 2.61 的、步长仍是 .28 的取证口径」；
3. **不猜**：没登记过的版本仍然拒绝（`No data registered for version`）。

用法：

    from missile_sim import upstream
    upstream.register_datamine_dir(Path("E:/WT/War-Thunder-Datamine"), version="2.61.0.64")
"""
from __future__ import annotations

import json
from pathlib import Path

from . import aam, solver

#: 上游 `rocketguns` 目录（相对 Datamine 根）。
ROCKGUNS = Path("aces.vromfs.bin_u") / "gamedata" / "weapons" / "rocketguns"


def _to_tuple(node):
    """blkx 的 JSON list → tuple（内核 `unsupported()` 用 `isinstance(x, tuple)` 判重复配置）。"""
    if isinstance(node, dict):
        return {k: _to_tuple(v) for k, v in node.items()}
    if isinstance(node, list):
        return tuple(_to_tuple(v) for v in node)
    return node


#: 上游改名/改语义（2026-12-05 在 2.62.0.21 撞到，**只改名字不改数值**）：
#:
#:   guidanceAutopilot  ->  selfHomingAutopilot   （整个制导自动驾驶块）
#:   radarSeeker.active ->  radarSeeker.semiActive（语义还反过来：False 才是主动）
#:
#: 内核是 2.59 的取证口径，只认旧名；不在这里做一次等价改写，2.62 的数据一进
#: scene_simulate 就会 KeyError('guidanceAutopilot')（不是静默错，是当场炸）。
_RENAMES = (("selfHomingAutopilot", "guidanceAutopilot"),)


def _normalize(rocket: dict) -> dict:
    """把新版的字段名折回内核认的那一套（幂等；旧数据一个字节都不动）。"""
    guidance = rocket.get("guidance")
    if not isinstance(guidance, dict):
        return rocket
    for new, old in _RENAMES:
        if old not in guidance and isinstance(guidance.get(new), dict):
            guidance[old] = guidance[new]
    radar = guidance.get("radarSeeker")
    if isinstance(radar, dict) and "active" not in radar and "semiActive" in radar:
        radar["active"] = not bool(radar.get("semiActive"))
    return rocket


def _rocket_of(raw: bytes, label: str) -> dict:
    """一份 blkx 的**原始字节** → 内核口径的 rocket 块（list 全转 tuple + 改名折算）。"""
    try:
        doc = json.loads(raw.decode("utf-8", "replace"))
    except json.JSONDecodeError as exc:
        raise ValueError("%s 不是合法 JSON：%s" % (label, exc))
    rocket = doc.get("rocket") if isinstance(doc, dict) else None
    if not isinstance(rocket, dict):
        raise ValueError("%s 里没有 rocket 块" % label)
    return _normalize(_to_tuple(rocket))


def load_blkx(path: Path) -> dict:
    """一份 `.blkx`（纯 JSON）→ 内核口径的 rocket 块（list 全转 tuple）。"""
    return _rocket_of(Path(path).read_bytes(), str(path))


def register_profiles(profiles: dict, version: str, *,
                      timing_basis: str = "2.59.0.28", metadata=None) -> tuple:
    """把 `{native: rocket}` 登记成内核里的一个版本。返回登记到的名字元组。"""
    if not profiles:
        raise ValueError("register_profiles(): profiles 不能为空")
    wt = solver.load_solver()
    names = wt.register_version(version, list(profiles), timing_basis=timing_basis)
    wt.set_profiles(version, profiles)
    if metadata:
        # 预设元信息（seeker 之类）挂到 solver 的旁表上 —— catalog 要给新弹写 seeker，
        # 而内核自带的 PRESETS 只有 2.59 那一份。
        solver.PRESET_INFO_EXTRA[str(version)] = {
            str(k): dict(v) for k, v in metadata.items()}
    return tuple(names)


def _apply_aam_policy(profiles: dict, version: str, blacklist):
    """默认放行 AAM、减黑名单、并给每枚挂上 seeker / 出处元信息。

    返回 (放行后的 profiles, 元信息表)。判据与站上的候选清单**同一份**（aam.py），
    所以「站上算哪几枚」与「Python 侧登记哪几枚」不会各说各话。
    """
    rows = aam.rows_from_rockets(dict(profiles))
    black = aam.load_blacklist() if blacklist is None else dict(blacklist)
    allowed, blocked = aam.partition(rows, black)
    kept = {k: v for k, v in profiles.items() if k in allowed}
    meta = {k: {"native": k, "seeker": (allowed[k].get("seeker") or ""),
                "resource": "upstream/%s/%s" % (version, k), "resource_sha256": ""}
            for k in allowed}
    if blocked:
        print("[upstream] 黑名单挡掉 %d 枚：%s"
              % (len(blocked), ", ".join(n for n, _r in blocked[:6])))
    return kept, meta


def register_datamine_dir(datamine_root: Path, version: str, *,
                          timing_basis: str = "2.59.0.28",
                          only=None, aam_only: bool = False, blacklist=None) -> tuple:
    """从一份 Datamine 检出目录里读 `rocketguns/*.blkx` 并整批登记。

    `only` 给了就只登记这些 native（例如候选清单里的 19 枚）；不给就登记目录里全部。
    """
    root = Path(datamine_root) / ROCKGUNS
    if not root.is_dir():
        raise FileNotFoundError(f"上游 rocketguns 目录不在：{root}")
    wanted = None if only is None else {str(x) for x in only}
    profiles = {}
    for path in sorted(root.glob("*.blkx")):
        native = path.stem
        if wanted is not None and native not in wanted:
            continue
        try:
            profiles[native] = load_blkx(path)
        except (ValueError, json.JSONDecodeError):
            continue                      # 不是导弹（炸弹/吊舱）就跳过，不猜
    meta = None
    if aam_only:
        profiles, meta = _apply_aam_policy(profiles, version, blacklist)
    return register_profiles(profiles, version, timing_basis=timing_basis, metadata=meta)


def _git(repo: Path, *args: str) -> bytes:
    """跑一次 git 并返回 stdout 字节（失败抛 RuntimeError，不静默给空）。"""
    import subprocess

    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError("git %s 失败：%s" % (" ".join(args),
                                                proc.stderr.decode("utf-8", "replace")[:200]))
    return proc.stdout


def list_rockguns(repo: Path, ref: str) -> list:
    """某个 git ref 下的 `rocketguns/*.blkx` 文件名（不含路径）。"""
    out = _git(repo, "ls-tree", "-r", "--name-only", ref, "--", ROCKGUNS.as_posix())
    return [Path(line).name for line in out.decode("utf-8", "replace").splitlines() if line]


def load_blkx_from_ref(repo: Path, ref: str, name: str) -> dict:
    """从 git ref 里读一份 blkx（`git show ref:path`），返回 rocket 块。"""
    raw = _git(repo, "show", "%s:%s" % (ref, (ROCKGUNS / name).as_posix()))
    return _rocket_of(raw, "%s:%s" % (ref, name))


def load_blkx_many_from_ref(repo: Path, ref: str, names) -> dict:
    """一次 `git cat-file --batch` 取回多份 blkx → {文件名: 原始字节}。

    为什么不是逐个 `git show`：实测 639 个 blkx 逐个跑要 **294.9 s**（每个进程约 0.46 s），
    而真正要用的只有 168 个预设名。改成一次 `cat-file --batch` 之后，同一个 tag 全量
    只要 **1~2 s**（进程开销只付一次）。取不到的文件**不出现在结果里** —— 由调用方决定
    跳过还是报错，这里不替它猜。
    """
    import subprocess

    names = [str(n) for n in names]
    if not names:
        return {}
    query = "".join("%s:%s\n" % (ref, (ROCKGUNS / n).as_posix()) for n in names)
    proc = subprocess.Popen(["git", "-C", str(repo), "cat-file", "--batch"],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    out, err = proc.communicate(query.encode("utf-8"))
    if proc.returncode != 0:
        raise RuntimeError("git cat-file --batch 失败：%s"
                           % err.decode("utf-8", "replace")[:200])
    blobs, pos = {}, 0
    for name in names:
        nl = out.find(b"\n", pos)
        if nl < 0:
            break                              # 输出被截断：剩下的当"没拿到"
        header = out[pos:nl].decode("utf-8", "replace").split()
        pos = nl + 1
        if len(header) < 3 or header[-1] == "missing":
            continue                           # `<ref>:<path> missing` ⇒ 这个 ref 里没有
        try:
            size = int(header[2])
        except ValueError:
            continue
        blobs[name] = out[pos:pos + size]
        pos += size + 1                        # blob 内容后面紧跟一个换行
    return blobs


def register_git_ref(datamine_root: Path, ref: str, version: str | None = None, *,
                     timing_basis: str = "2.59.0.28", only=None,
                     aam_only: bool = False, blacklist=None) -> tuple:
    """从本地 Datamine 检出的某个 **git ref**（tag / 分支）整批登记。

    这份检出本身可能停在很旧的提交（本机是 2.59.0.11），但 git 里带着全部历史 tag，
    所以「要 2.61.0.64 的数据」不需要重新 clone —— `git show <tag>:<path>` 就够。

    `only=` 收窄到真正要用的名字（`solver.preset_names()` 那 168 个）能少读一半文件；
    取 blob 走一次性 `git cat-file --batch`（见 `load_blkx_many_from_ref`），
    所以即使全量 639 个也只要 1~2 s，不再是 294.9 s。
    """
    repo = Path(datamine_root)
    if not (repo / ".git").exists():
        raise FileNotFoundError("不是 git 检出：%s" % repo)
    names = list_rockguns(repo, ref)
    if not names:
        raise FileNotFoundError("%s 里没有 %s/*.blkx" % (ref, ROCKGUNS))
    wanted = None if only is None else {str(x) for x in only}
    keep = [n for n in names if wanted is None or Path(n).stem in wanted]
    if not keep:
        raise FileNotFoundError("%s 里没有匹配 only 的 blkx：%s" % (ref, sorted(wanted or ())[:5]))
    blobs = load_blkx_many_from_ref(repo, ref, keep)
    profiles = {}
    for name in keep:
        native = Path(name).stem
        raw = blobs.get(name)
        if raw is None:
            continue                       # 这个 ref 里取不到：跳过，不猜
        try:
            profiles[native] = _rocket_of(raw, "%s:%s" % (ref, name))
        except (ValueError, json.JSONDecodeError):
            continue
    meta = None
    if aam_only:
        profiles, meta = _apply_aam_policy(profiles, version or ref, blacklist)
    return register_profiles(profiles, version or ref, timing_basis=timing_basis,
                             metadata=meta)


def unregister(version: str) -> bool:
    """把某一版登记撤掉（测试与"换一份上游快照"用）。内核自带那一版**不许**撤。

    返回是否真的撤掉了什么。撤销后 `resolve_version()` 会重新把它当"未登记"拒掉 ——
    这正是"未登记版本一律拒绝"那条纪律的另一面。
    """
    wt = solver.load_solver()
    base = str(getattr(wt, "VERSION", "2.59.0.28"))
    v = str(version)
    if v == base:
        raise ValueError("不能撤销内核自带的版本 %r" % v)
    hit = False
    for key in ("PROFILES_BY_VERSION", "TIMING_BASIS_BY_VERSION", "PROFILE_OVERRIDES",
                "ELF_BY_VERSION"):
        table = getattr(wt, key, None)
        if isinstance(table, dict) and v in table:
            table.pop(v)
            hit = True
    return hit
