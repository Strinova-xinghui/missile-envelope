# -*- coding: utf-8 -*-
"""把当前版本的产物**归档**到 versions/<tag>/（按版本的历史，随站点发布）。

为什么：站点要能按"数据版本"选择，纯静态站不能现场重算 ⇒ 每个上游版本在构建/刷新时
把三份产物（三要素目录、机动包线+轨迹）快照成 compact JSON；历史版本一次性回填。
目录按 tag 只增不改（与上游的 tag 历史一一对应），站点同源 fetch：
  versions/<tag>/catalog.json / maneuver.json / meta.json
  versions/index.json（所有**有变化**的版本一行摘要 + 别名 + 每枚弹的变化版本）

P2.1（2026-12-17，用户口径「只展示实际有变化的版本；没变化的版本也没必要存档」）：
  * 每份产物算一个**内容指纹**（sha256）：忽略每次重算都变的生成时间 generated_utc、
    solver.data_version、以及行内随 tag 变的来源路径 resource 的 upstream/<tag>/ 段；
    列表按 key 排序后比较，纯顺序变化不算变化。
  * 新 tag 的内容指纹与某个已存版本相同 ⇒ **不再新建目录**，只在 index.json 的 aliases
    里记 "新 tag → 已存版本"（latest_tag 仍指向最新见过的上游 tag）。旧版本目录不动。
  * index.json schema=2：versions 只列**内容真的变过**的版本（canonical，最早出现的 tag）；
    aliases = 其余 tag → canonical；changes = {弹 key: [它实际有变化的版本 tag…]}，
    每次归档都从现有归档重新算（回填乱序也能得到正确结果）。
  * 遗留的重复目录（旧管线存下的同内容 tag）在下次归档时被识别为 alias 并清掉。

用法：
  python scripts/archive_version.py --tag 2.62.0.29 --out build/site-app/versions/2.62.0.29
  python scripts/archive_version.py --tag 2.62.0.29 --out "$GH/versions/2.62.0.29"
    （--out 的父目录就是版本根，index.json 写在父目录里）
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULT_CATALOG = ROOT / "results" / "missile_catalog.json"
RESULT_MANEUVER = ROOT / "results" / "maneuver_envelope.json"

INDEX_SCHEMA = 2


def _load(path: Path) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _compact_bytes(obj) -> bytes:
    return (json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _tag_key(tag: str) -> tuple:
    """版本号排序键：2.62.0.29 这种点分数字；不可解析的排最后。"""
    parts = []
    for p in str(tag).split("."):
        try:
            parts.append(int(p))
        except ValueError:
            parts.append(-1)
    return tuple(parts)


# ------------------------------------------------------------------ 内容指纹（忽略易变字段）

def _canon_bytes(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _norm_resource(res, tag: str):
    """来源路径 upstream/<tag>/<native> 里的 tag 段不算数据变化（换成 upstream/*）。"""
    if not isinstance(res, str):
        return res
    prefix = "upstream/" + str(tag) + "/"
    if res.startswith(prefix):
        return "upstream/*/" + res[len(prefix):]
    return res


def _norm_row(row, tag: str) -> dict:
    r = dict(row)
    if "resource" in r:
        r["resource"] = _norm_resource(r.get("resource"), tag)
    return r


def _solver_stable(solver, tag: str) -> dict:
    sv = dict(solver or {})
    dv = sv.get("data_version")
    if dv is None or str(dv) == str(tag):
        sv.pop("data_version", None)       # 数据版本号本身随之变；其余（模型/内核 sha…）都算内容
    return sv


def _norm_catalog(catalog: dict, tag: str) -> dict:
    out = {}
    for k, v in (catalog or {}).items():
        if k == "generated_utc":
            continue
        if k == "solver":
            out[k] = _solver_stable(v, tag)
        elif k in ("missiles", "unsupported"):
            rows = [_norm_row(x, tag) for x in (v or []) if isinstance(x, dict)]
            rows.sort(key=lambda x: str(x.get("key") or ""))
            out[k] = rows
        else:
            out[k] = v
    return out


def _norm_maneuver(maneuver: dict, tag: str) -> dict:
    out = {}
    for k, v in (maneuver or {}).items():
        if k == "generated_utc":
            continue
        if k == "solver":
            out[k] = _solver_stable(v, tag)
        elif k == "missiles":
            rows = [dict(x) for x in (v or []) if isinstance(x, dict)]
            rows.sort(key=lambda x: str(x.get("key") or ""))
            out[k] = rows
        elif k == "unmeasurable_missiles":
            rows = [dict(x) for x in (v or []) if isinstance(x, dict)]
            rows.sort(key=lambda x: str(x.get("key") or ""))
            out[k] = rows
        elif k == "tracks":
            rows = [dict(x) for x in (v or []) if isinstance(x, dict)]
            rows.sort(key=lambda x: (str(x.get("key") or ""), _num(x.get("alt_m")), _num(x.get("speed_ms"))))
            out[k] = rows
        else:
            out[k] = v
    return out


def _num(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def content_digest(catalog: dict, maneuver: dict, tag: str) -> str:
    """整份归档（三要素目录 + 机动包线/轨迹）的内容指纹，忽略易变字段。"""
    h = hashlib.sha256()
    h.update(_canon_bytes(_norm_catalog(catalog, tag)))
    h.update(b"\n--maneuver--\n")
    h.update(_canon_bytes(_norm_maneuver(maneuver, tag)))
    return h.hexdigest()


def key_signatures(catalog: dict, maneuver: dict, tag: str) -> dict:
    """每枚弹的数据签名 {key: sha256}（目录行 + 不可算行 + 机动行 + 不可测行 + 该弹全部轨迹）。

    用于算 changes：某弹的签名相对上一个归档版本变了 ⇒ 那个版本记进 changes[该弹]。
    """
    c = _norm_catalog(catalog, tag)
    m = _norm_maneuver(maneuver, tag)
    cm = {str(x.get("key")): x for x in (c.get("missiles") or []) if x.get("key") is not None}
    cu = {str(x.get("key")): x for x in (c.get("unsupported") or []) if x.get("key") is not None}
    mm = {str(x.get("key")): x for x in (m.get("missiles") or []) if x.get("key") is not None}
    mu = {str(x.get("key")): x for x in (m.get("unmeasurable_missiles") or []) if x.get("key") is not None}
    tm = {}
    for tr in (m.get("tracks") or []):
        tm.setdefault(str(tr.get("key")), []).append(tr)
    keys = sorted(set(cm) | set(cu) | set(mm) | set(mu) | set(tm))
    out = {}
    for k in keys:
        sig = {"c": cm.get(k), "u": cu.get(k), "m": mm.get(k), "mu": mu.get(k), "t": tm.get(k)}
        out[k] = hashlib.sha256(_canon_bytes(sig)).hexdigest()
    return out


def _row_from_meta(meta: dict) -> dict:
    return {
        "tag": str(meta.get("tag") or ""),
        "generated_utc": str(meta.get("generated_utc") or ""),
        "catalog_count": int((meta.get("catalog") or {}).get("count") or 0),
        "computable": int((meta.get("catalog") or {}).get("computable") or 0),
        "maneuver_missiles": int((meta.get("maneuver") or {}).get("missiles") or 0),
        "tracks": int((meta.get("maneuver") or {}).get("tracks") or 0),
        "bytes": int((meta.get("catalog") or {}).get("bytes") or 0) + int((meta.get("maneuver") or {}).get("bytes") or 0),
    }


def _row_from_data(tag: str, catalog: dict, maneuver: dict, generated_utc: str, cat_bytes: bytes, man_bytes: bytes) -> dict:
    return {
        "tag": tag,
        "generated_utc": generated_utc,
        "catalog_count": int(catalog.get("count") or 0),
        "computable": int(catalog.get("computable") or 0),
        "maneuver_missiles": len(maneuver.get("missiles") or []),
        "tracks": len(maneuver.get("tracks") or []),
        "bytes": len(cat_bytes) + len(man_bytes),
    }


def _read_artifact(root: Path, tag: str):
    d = root / tag
    cp, mp = d / "catalog.json", d / "maneuver.json"
    if not (cp.is_file() and mp.is_file()):
        return None
    try:
        return _load(cp), _load(mp)
    except (OSError, ValueError):
        return None


def _index_from_state(rows_by_tag: dict, artifacts: dict, aliases: dict, tag_key) -> dict:
    """从 canonical 状态算 index（schema 2）：重排 rows、重算 changes、latest_tag。"""
    canon = sorted(artifacts.keys(), key=tag_key)
    changes = {}
    prev = {}
    for t in canon:
        c, m = artifacts[t]
        sigs = key_signatures(c, m, t)
        for k, h in sigs.items():
            if prev.get(k) != h:
                changes.setdefault(k, []).append(t)
        prev = sigs
    aliases_sorted = {a: aliases[a] for a in sorted(aliases, key=tag_key)}
    all_tags = list(canon) + list(aliases_sorted.keys())
    latest_tag = max(all_tags, key=tag_key) if all_tags else ""
    rows = [rows_by_tag[t] for t in sorted(rows_by_tag.keys(), key=tag_key, reverse=True) if t in artifacts]
    return {
        "schema": INDEX_SCHEMA,
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "latest_tag": latest_tag,
        "versions": rows,
        "aliases": aliases_sorted,
        "changes": {k: changes[k] for k in sorted(changes)},
    }


def archive(tag: str, out: Path, *, catalog_path: Path = RESULT_CATALOG,
            maneuver_path: Path = RESULT_MANEUVER, quiet: bool = False) -> dict:
    tag = str(tag).strip()
    catalog = _load(catalog_path)
    maneuver = _load(maneuver_path)
    data_version = str((catalog.get("solver") or {}).get("data_version") or "")
    if data_version != tag:
        raise SystemExit(
            "归档版本对不上：tag=%r，但 results/missile_catalog.json 的 data_version=%r"
            % (tag, data_version))
    m_version = str((maneuver.get("solver") or {}).get("data_version") or "")
    if m_version and m_version != tag:
        raise SystemExit(
            "机动产物的 data_version=%r 与 tag=%r 对不上（两个产物不是同一轮算的？）"
            % (m_version, tag))

    out = Path(out)
    root = out.parent
    root.mkdir(parents=True, exist_ok=True)
    idx_path = root / "index.json"

    # ---- ① 读现有版本根：目录扫描（按版本号从旧到新），同内容只留最早那个 ----
    old_index = None
    if idx_path.is_file():
        try:
            old_index = _load(idx_path)
        except (OSError, ValueError):
            old_index = None
    old_aliases = {}
    if isinstance(old_index, dict) and old_index.get("schema") == INDEX_SCHEMA:
        old_aliases = dict(old_index.get("aliases") or {})

    out_resolved = out.resolve()
    artifacts = {}          # canonical tag -> (catalog, maneuver)
    rows_by_tag = {}        # canonical tag -> index row
    aliases = {}
    digest_to_tag = {}
    dirs = []
    for d in root.iterdir():
        if not d.is_dir() or not (d / "catalog.json").is_file() or not (d / "maneuver.json").is_file():
            continue
        if d.resolve() == out_resolved:
            continue        # 本次要归档的 tag 单独处理（可重入：已存在就原位覆盖/保留）
        dirs.append(d)
    for d in sorted(dirs, key=lambda p: _tag_key(p.name)):
        t = d.name
        got = _read_artifact(root, t)
        if not got:
            continue
        c, m = got
        fp = content_digest(c, m, t)
        if fp in digest_to_tag:
            aliases[t] = digest_to_tag[fp]        # 旧管线存下的重复目录：记成别名，后面清掉
            continue
        digest_to_tag[fp] = t
        artifacts[t] = (c, m)
        meta_p = d / "meta.json"
        meta_ok = None
        if meta_p.is_file():
            try:
                meta_ok = _load(meta_p)
            except (OSError, ValueError):
                meta_ok = None
        if isinstance(meta_ok, dict) and str(meta_ok.get("tag") or "") == t:
            row = _row_from_meta(meta_ok)
            # 以实际文件字节校准 bytes（旧 meta 可能与文件略有出入时仍自洽）
            row["bytes"] = (d / "catalog.json").stat().st_size + (d / "maneuver.json").stat().st_size
            rows_by_tag[t] = row
        else:
            rows_by_tag[t] = _row_from_data(
                t, c, m, datetime.fromtimestamp(d.stat().st_mtime, timezone.utc).isoformat(timespec="seconds"),
                (d / "catalog.json").read_bytes(), (d / "maneuver.json").read_bytes())

    # ---- ② 本次归档的 tag：与已有内容比指纹 ----
    fp_new = content_digest(catalog, maneuver, tag)
    cat_bytes = _compact_bytes(catalog)
    man_bytes = _compact_bytes(maneuver)
    stored = fp_new not in digest_to_tag
    alias_of = None
    written = {}
    meta = None
    if stored:
        canonical_tag = tag
        digest_to_tag[fp_new] = tag
        artifacts[tag] = (catalog, maneuver)
        out.mkdir(parents=True, exist_ok=True)
        # 幂等：同一 tag 已存过且内容（指纹）没变 ⇒ 沿用旧 meta 的 generated_utc，不产生无意义的新字节
        prev_meta = None
        if (out / "meta.json").is_file():
            try:
                prev_meta = _load(out / "meta.json")
            except (OSError, ValueError):
                prev_meta = None
        keep_utc = ""
        if isinstance(prev_meta, dict) and str(prev_meta.get("tag") or "") == tag:
            pc, pm = _read_artifact(out.parent, out.name) or (None, None)
            if pc is not None and content_digest(pc, pm, tag) == fp_new:
                keep_utc = str(prev_meta.get("generated_utc") or "")
        meta = {
            "tag": tag,
            "generated_utc": keep_utc or datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "data_version": data_version,
            "catalog": {
                "count": int(catalog.get("count") or 0),
                "computable": int(catalog.get("computable") or 0),
                "unsupported": len(catalog.get("unsupported") or []),
                "bytes": len(cat_bytes),
                "sha256": _sha(cat_bytes),
            },
            "maneuver": {
                "missiles": len(maneuver.get("missiles") or []),
                "tracks": len(maneuver.get("tracks") or []),
                "unmeasurable": len(maneuver.get("unmeasurable_missiles") or []),
                "schema": maneuver.get("schema"),
                "bytes": len(man_bytes),
                "sha256": _sha(man_bytes),
            },
        }
        for name, data in (("catalog.json", cat_bytes), ("maneuver.json", man_bytes),
                           ("meta.json", _compact_bytes(meta))):
            path = out / name
            old = path.read_bytes() if path.is_file() else None
            if old == data:
                written[name] = "kept"
            else:
                path.write_bytes(data)
                written[name] = "written"
        rows_by_tag[tag] = _row_from_meta(meta)
    else:
        canonical_tag = digest_to_tag[fp_new]
        alias_of = canonical_tag
        aliases[tag] = canonical_tag
        rows_by_tag.pop(tag, None)        # 万一旧 index 把同 tag 当过独立版本（内容变了），以新判定为准

    # ---- ③ 历史别名（目录已清理，只活在 index 里）继续保留 ----
    for a, canon in old_aliases.items():
        a = str(a)
        if a == tag or a in artifacts or a in aliases:
            continue
        target = str(canon)
        if target not in artifacts:
            target = aliases.get(target, "")
        if target in artifacts:
            aliases[a] = target

    # ---- ④ 重算 index（只收 canonical 行；changes 每枚弹实际有变化的版本） ----
    index = _index_from_state(rows_by_tag, artifacts, aliases, _tag_key)
    # 只有 generated_utc 变了 ⇒ 保留旧时间戳，保持幂等（force 重算不产生无意义的新 index/JS）
    if isinstance(old_index, dict) and old_index.get("schema") == INDEX_SCHEMA:
        old_wo = {k: v for k, v in old_index.items() if k != "generated_utc"}
        new_wo = {k: v for k, v in index.items() if k != "generated_utc"}
        if old_wo == new_wo:
            index["generated_utc"] = str(old_index.get("generated_utc") or index["generated_utc"])
    index_bytes = _compact_bytes(index)
    old_index_bytes = idx_path.read_bytes() if idx_path.is_file() else None
    if old_index_bytes != index_bytes:
        idx_path.write_bytes(index_bytes)
        index_written = "written"
    else:
        index_written = "kept"

    # ---- ⑤ 清掉遗留的重复目录（内容已并入 canonical；别名留在 index.aliases） ----
    pruned = []
    canonical_set = set(artifacts.keys())
    for d in list(root.iterdir()):
        if not d.is_dir() or d.name in canonical_set:
            continue
        if d.name in aliases and (d / "catalog.json").is_file():
            shutil.rmtree(d)
            pruned.append(d.name)

    if not quiet:
        if stored:
            print("  归档 %s -> %s（catalog %d/%d，机动 %d 型/%d 轨；%s）"
                  % (tag, out, meta["catalog"]["computable"], meta["catalog"]["count"],
                     meta["maneuver"]["missiles"], meta["maneuver"]["tracks"],
                     ", ".join("%s=%s" % (k, v) for k, v in sorted(written.items()))))
        else:
            print("  内容未变 %s == %s：不新建存档目录，只记别名（alias）" % (tag, alias_of))
        print("  索引 %s（%d 个有变化的版本，%d 个别名；%s）"
              % (idx_path, len(index["versions"]), len(index["aliases"]), index_written))
        if pruned:
            print("  清理重复目录：%s" % ", ".join(sorted(pruned, key=_tag_key)))
    if meta is None:
        meta = {"tag": tag, "generated_utc": index["generated_utc"], "data_version": data_version}
    meta["stored"] = stored
    meta["alias_of"] = alias_of
    meta["canonical_tag"] = canonical_tag
    meta["written"] = written
    meta["index"] = {"path": str(idx_path), "versions": len(index["versions"]),
                     "aliases": len(index["aliases"]), "latest_tag": index["latest_tag"],
                     "written": index_written}
    meta["pruned"] = sorted(pruned, key=_tag_key)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="把当前版本的产物归档到 versions/<tag>/（内容未变只记别名，不重复存档）")
    ap.add_argument("--tag", required=True, help="数据版本（= 上游 tag，如 2.62.0.29）")
    ap.add_argument("--out", required=True, help="输出目录（versions/<tag>）")
    ap.add_argument("--catalog", default=str(RESULT_CATALOG))
    ap.add_argument("--maneuver", default=str(RESULT_MANEUVER))
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)
    archive(args.tag, Path(args.out), catalog_path=Path(args.catalog),
            maneuver_path=Path(args.maneuver), quiet=args.quiet)
    return 0


if __name__ == "__main__":
    sys.exit(main())
