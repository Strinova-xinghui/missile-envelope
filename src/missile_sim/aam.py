# -*- coding: utf-8 -*-
"""AAM 判据 + 黑名单：**默认放行、黑名单例外**（用户 2026-12-05 口径）。

背景：以前是**白名单**（configs/aam_candidates.json 手写 19 枚；内核预设表也是构建期冻结的
168 条）。测试服一更新大版本就冒出一堆新导弹，白名单永远不会自动长出来 —— 而且「没进名单」
看起来跟「这枚不存在」完全一样。

现在反过来：

1. **判据从数据来**：扫一个上游快照（Datamine 检出的某个 git ref 或目录），
   AAM = 火箭块的 bulletType 是 aam，或 iconType 里带 air_to_air。这是游戏自己的分类字段，
   不靠人记名单。
2. **默认放行**：判据命中的都进候选（站上现拉、Python 侧登记都用同一份判据）。
3. **黑名单唯一例外**：configs/aam_blacklist.json 里的条目（必须写 reason）被剔除。
   支持精确名与结尾星号的族匹配（如 su_r_60*）。

两条内置去重（不是黑名单，免得用户去手工维护）：
  * *_default 孪生条目：同一枚弹的变体文件，坐标与主文件同源，留着只是把请求数翻一倍；
  * 同一 native 只留一条。

**这里刻意不算任何物理量**：候选清单只带名字/引导头类型，不带参数（发出去也不含游戏数据）。
坐标由站上的 derive.js 现拉现算、或由 Python 侧的 mapping.blk_metrics() 算。
"""
from __future__ import annotations

import fnmatch
import json
from pathlib import Path

#: 判据里用到的两个字段（游戏自己的武器分类；见 2.59.0.28 presets.json 的 selection）。
BULLET_TYPE = "aam"
ICON_MARK = "air_to_air"

#: 黑名单默认文件名（相对仓库根的 configs/）。
BLACKLIST_NAME = "aam_blacklist.json"


def _rocket_of(doc):
    """blkx 文档 -> rocket 块（没有就 None）。"""
    if not isinstance(doc, dict):
        return None
    rocket = doc.get("rocket")
    return rocket if isinstance(rocket, dict) else None


def is_aam(rocket: dict) -> bool:
    """是不是对空弹 —— **只按游戏自己的分类字段判**（不看引导头）。

    为什么引导头不参与：站上的「远射性能表」只算 ΔV / BC / γ / ginv，这些量只取决于火箭块
    （质量、推力、阻力、口径），**与制导方式无关**。半主动雷达弹（AIM-7、R-27R、Super 530D）
    因此完全可以算 —— 它们以前被排除不是因为算不了，而是因为内核的**仿真**没有半主动照射模型。
    那是「能不能打弹道」的问题，不是「能不能算坐标」的问题，两件事分开。
    """
    if not isinstance(rocket, dict):
        return False
    if str(rocket.get("bulletType") or "") == BULLET_TYPE:
        return True
    icon = rocket.get("iconType")
    return isinstance(icon, str) and ICON_MARK in icon


def seeker_of(rocket: dict):
    """引导头类型：ARH（主动雷达）/ SARH（半主动雷达）/ IR（红外）/ None（识别不出）。

    **只用于显示与筛选**，不参与 is_aam()。判法对齐内核预设表的 selection：
    radarSeeker.active 为真 = ARH；radarSeeker 在但不是主动 = SARH；opticalSeeker 是块 = IR。
    """
    guidance = (rocket or {}).get("guidance")
    if not isinstance(guidance, dict):
        return None
    radar = guidance.get("radarSeeker")
    if isinstance(radar, dict):
        # ⚠ 两种编码都要认（2026-12-05 在 2.62.0.21 上撞到的）：
        #   2.59~2.61：radarSeeker.active = True 才是主动雷达；
        #   2.62 起  ：这个键没了，换成 radarSeeker.semiActive —— **False 才是主动**。
        #   只认其中一种就会把整代弹的引导头标反（2.62 全表一度被标成 0 枚 ARH）。
        if "semiActive" in radar:
            return "SARH" if radar.get("semiActive") is True else "ARH"
        if "active" in radar:
            return "ARH" if radar.get("active") is True else "SARH"
        return "SARH"                          # 有雷达头但没标 —— 保守当半主动
    if isinstance(guidance.get("opticalSeeker"), dict):
        return "IR"
    return None


def twin_of(native: str):
    """x_default 孪生条目的主名（不是孪生就返回 None）。"""
    s = str(native)
    return s[: -len("_default")] if s.endswith("_default") else None


# --------------------------------------------------------------------- 黑名单


class BlacklistError(ValueError):
    """黑名单写坏了（形状不对、条目没写 reason、通配符写错之类）。"""


def load_blacklist(path=None) -> dict:
    """读黑名单 -> {模式: reason}。表不在就当空表（没有例外也是合法状态）。

    形状::

        {"schema": 1, "entries": [{"native": "cn_pl15", "reason": "..."}]}

    native 允许结尾一个星号（族匹配，如 su_r_60*）。**reason 必填** —— 没有理由的排除
    半年后没人知道为什么，等于把白名单换个名字又做一遍。
    """
    if path is None:
        from .spec import ROOT
        path = Path(ROOT) / "configs" / BLACKLIST_NAME
    path = Path(path)
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise BlacklistError("%s 不是合法 JSON：%s" % (path, exc)) from exc
    if not isinstance(raw, dict):
        raise BlacklistError("%s 顶层必须是对象" % path)
    if int(raw.get("schema") or 0) != 1:
        raise BlacklistError("%s 的 schema 必须是 1（收到 %r）" % (path, raw.get("schema")))
    entries = raw.get("entries")
    if not isinstance(entries, list):
        raise BlacklistError("%s 的 entries 必须是数组" % path)
    out = {}
    for i, item in enumerate(entries):
        if not isinstance(item, dict):
            raise BlacklistError("%s 第 %d 条不是对象" % (path, i))
        native = str(item.get("native") or "").strip()
        reason = str(item.get("reason") or "").strip()
        if not native:
            raise BlacklistError("%s 第 %d 条没有 native" % (path, i))
        if native.count("*") > 1 or ("*" in native and not native.endswith("*")):
            raise BlacklistError("%s 第 %d 条的通配符只支持结尾一个星号：%r" % (path, i, native))
        if not reason:
            raise BlacklistError("%s 第 %d 条（%s）没有 reason —— 黑名单必须说明为什么"
                                 % (path, i, native))
        if native in out:
            raise BlacklistError("%s 里 %s 重复了" % (path, native))
        out[native] = reason
    return out


def blacklisted_by(native: str, blacklist: dict):
    """这枚弹命中黑名单的哪一条（精确名优先于星号）；没命中返回 None。"""
    s = str(native)
    if s in blacklist:
        return s
    for pat in blacklist:
        if pat.endswith("*") and fnmatch.fnmatchcase(s, pat):
            return pat
    return None


def partition(rows, blacklist: dict):
    """把候选（{native: info}）劈成 (放行, 被黑名单挡住)。

    blocked 是 [(native, reason)]，reason 直接来自黑名单（里面已经写了为什么）。
    """
    allowed, blocked = {}, []
    for native, info in rows.items():
        pat = blacklisted_by(native, blacklist)
        if pat is None:
            allowed[native] = info
        else:
            blocked.append((native, blacklist[pat]))
    return allowed, blocked


# --------------------------------------------------------------------- 扫描


def rockets_from_blobs(blobs: dict) -> dict:
    """{文件名或 native: blkx 原始字节} -> 有序 {native: rocket 块}（解析不了的就跳过）。

    只做「读文件 -> 火箭块」，**不判 AAM、不挑孪生** —— 判与挑在 rows_from_rockets()。
    """
    out = {}
    for name, raw in blobs.items():
        native = Path(str(name)).stem
        try:
            doc = json.loads(bytes(raw).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            continue                                   # 不是合法 blkx：跳过，不猜
        rocket = _rocket_of(doc)
        if isinstance(rocket, dict):
            out[native] = rocket
    return out


def rows_from_rockets(rockets: dict) -> dict:
    """{native: rocket} -> 有序 {native: info}（只留 AAM，去 _default 孪生）。

    info 只含**清单需要的元信息**（native / seeker）。**不放任何参数** ——
    清单要能被公开、被页面读取，一旦捎带质量/阻力就变成了分发游戏数据。
    """
    seen, twins = {}, {}
    for native, rocket in rockets.items():
        if not is_aam(rocket):
            continue
        info = {"native": native, "seeker": seeker_of(rocket)}
        twin = twin_of(native)
        if twin is not None:
            twins[native] = (twin, info)
        else:
            seen[native] = info
    # 孪生：主名在就丢孪生；主名不在（只有孪生被算成 AAM）就保留孪生当代表
    for native, (base, info) in twins.items():
        if base not in seen:
            seen[native] = info
    return {k: seen[k] for k in sorted(seen)}


def rows_from_blobs(blobs: dict) -> dict:
    """便捷入口：原始字节 -> AAM 行（= rockets_from_blobs + rows_from_rockets）。"""
    return rows_from_rockets(rockets_from_blobs(blobs))
