# -*- coding: utf-8 -*-
"""把当前版本的产物**归档**到 versions/<tag>/（按版本的历史，随站点发布）。

为什么：站点要能按"数据版本"选择，纯静态站不能现场重算 ⇒ 每个上游版本在构建/刷新时
把三份产物（三要素目录、机动包线+轨迹）快照成 compact JSON；历史版本一次性回填。
目录按 tag 只增不改（与上游的 tag 历史一一对应），站点同源 fetch：
  versions/<tag>/catalog.json / maneuver.json / meta.json
  versions/index.json（所有版本一行摘要，给前端版本下拉用）

用法：
  python scripts/archive_version.py --tag 2.62.0.29 --out build/site-app/versions/2.62.0.29
  python scripts/archive_version.py --tag 2.62.0.29 --out "$GH/versions/2.62.0.29"
    （--out 的父目录就是版本根，index.json 写在父目录里）
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULT_CATALOG = ROOT / "results" / "missile_catalog.json"
RESULT_MANEUVER = ROOT / "results" / "maneuver_envelope.json"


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
    out.mkdir(parents=True, exist_ok=True)
    cat_bytes = _compact_bytes(catalog)
    man_bytes = _compact_bytes(maneuver)
    meta = {
        "tag": tag,
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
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
    written = {}
    for name, data in (("catalog.json", cat_bytes), ("maneuver.json", man_bytes),
                       ("meta.json", _compact_bytes(meta))):
        path = out / name
        old = path.read_bytes() if path.is_file() else None
        if old == data:
            written[name] = "kept"
        else:
            path.write_bytes(data)
            written[name] = "written"

    # index：父目录一份，按版本号倒序；同 tag 覆盖。
    index_path = out.parent / "index.json"
    entries = []
    if index_path.is_file():
        try:
            entries = list(_load(index_path).get("versions") or [])
        except (OSError, ValueError):
            entries = []
    row = {
        "tag": tag,
        "generated_utc": meta["generated_utc"],
        "catalog_count": meta["catalog"]["count"],
        "computable": meta["catalog"]["computable"],
        "maneuver_missiles": meta["maneuver"]["missiles"],
        "tracks": meta["maneuver"]["tracks"],
        "bytes": meta["catalog"]["bytes"] + meta["maneuver"]["bytes"],
    }
    entries = [e for e in entries if str(e.get("tag")) != tag]
    entries.append(row)
    entries.sort(key=lambda e: _tag_key(str(e.get("tag"))), reverse=True)
    index = {"schema": 1,
             "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "versions": entries}
    index_bytes = _compact_bytes(index)
    old_index = index_path.read_bytes() if index_path.is_file() else None
    if old_index != index_bytes:
        index_path.write_bytes(index_bytes)
        index_written = "written"
    else:
        index_written = "kept"

    if not quiet:
        print("  归档 %s -> %s（catalog %d/%d，机动 %d 型/%d 轨；%s）"
              % (tag, out, meta["catalog"]["computable"], meta["catalog"]["count"],
                 meta["maneuver"]["missiles"], meta["maneuver"]["tracks"],
                 ", ".join("%s=%s" % (k, v) for k, v in sorted(written.items()))))
        print("  索引 %s（%d 个版本，%s）" % (index_path, len(entries), index_written))
    meta["index"] = {"path": str(index_path), "versions": len(entries),
                     "written": index_written}
    meta["written"] = written
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="把当前版本的产物归档到 versions/<tag>/")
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
