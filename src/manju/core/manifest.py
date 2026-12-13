# -*- coding: utf-8 -*-
"""素材清单（manifest）：把「素材仓」和「代码仓」解耦的关键。

为什么需要清单：
    素材（图/视频/音频，GB 级）不该进代码仓；但「这一集用过了哪些素材、
    有没有被换过」必须可追溯。做法是：素材本体留在素材仓/对象存储，
    代码仓只存一份 KB 级的清单（路径 + 大小 + 内容指纹）。

能力：
    build_manifest(root)      扫一个目录，产出 {files: [{path, size, hash}], ...}
    diff_manifest(old, new)   对比两份清单：新增 / 删除 / 变更
    manifest_summary(m)       给结果加统计（文件数 / 总大小 / 重复组）

约定：
    清单里 path 一律存相对路径（换机器/换根目录仍可用）；
    指纹由 core/native 提供（原生可用则用 C++，否则 Python 兜底）。
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List

MANIFEST_VERSION = 1


def _rel(path: str, root: Path) -> str:
    """转成相对路径；不在 root 下就保留原样（防御性）。"""
    try:
        return str(Path(path).resolve().relative_to(Path(root).resolve())).replace("\\", "/")
    except Exception:  # noqa: BLE001
        return str(path).replace("\\", "/")


def build_manifest(root, prefer_native=True) -> Dict[str, Any]:
    """扫描 root，返回清单。

    返回：
        {version, root, created, files, total_bytes,
         files_by_hash（可能多对一，表示重复）}
    """
    from . import native  # 延迟导入：清单工具不该拖慢管线启动

    root_p = Path(root)
    rows = native.fingerprint(root_p, prefer_native=prefer_native)
    files: List[Dict[str, Any]] = []
    for r in rows:
        files.append({"path": _rel(r["path"], root_p),
                      "size": int(r["size"]), "hash": r["hash"]})
    files.sort(key=lambda x: x["path"])
    by_hash: Dict[str, List[str]] = {}
    for f in files:
        by_hash.setdefault(f["hash"], []).append(f["path"])
    return {
        "version": MANIFEST_VERSION,
        "root": str(root_p),
        "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "files": files,
        "total_bytes": sum(f["size"] for f in files),
        "files_by_hash": by_hash,
    }


def diff_manifest(old, new) -> Dict[str, List[str]]:
    """对比两份清单，返回 {added, removed, changed, same_count}。

    changed 用「同路径不同 hash」判定；added/removed 只看路径集合。
    """
    old_map = {f["path"]: f["hash"] for f in (old or {}).get("files", [])}
    new_map = {f["path"]: f["hash"] for f in (new or {}).get("files", [])}
    added = sorted(set(new_map) - set(old_map))
    removed = sorted(set(old_map) - set(new_map))
    changed = sorted(p for p in (set(old_map) & set(new_map))
                     if old_map[p] != new_map[p])
    return {"added": added, "removed": removed, "changed": changed,
            "same_count": len(set(old_map) & set(new_map)) - len(changed)}


def manifest_summary(m) -> Dict[str, Any]:
    """清单摘要：给日志/界面看的几个数。"""
    files = (m or {}).get("files") or []
    dups = {h: ps for h, ps in ((m or {}).get("files_by_hash") or {}).items()
            if len(ps) > 1}
    wasted = 0
    size_by_path = {f["path"]: f["size"] for f in files}
    for paths in dups.values():
        wasted += size_by_path.get(paths[0], 0) * (len(paths) - 1)
    return {
        "files": len(files),
        "total_bytes": (m or {}).get("total_bytes", 0),
        "dup_groups": len(dups),
        "wasted_bytes": wasted,
    }


def manifest_from_dir(root, out_path, prefer_native=True) -> Dict[str, Any]:
    """扫目录 → 写清单文件（原子写），返回摘要。"""
    import json
    import os

    m = build_manifest(root, prefer_native=prefer_native)
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, out)
    return manifest_summary(m)


def read_manifest(path) -> Dict[str, Any]:
    """读清单；不存在或坏文件返回空清单（调用方按「首次生成」处理）。"""
    import json

    p = Path(path)
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}
