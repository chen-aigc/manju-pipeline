# -*- coding: utf-8 -*-
"""素材指纹：优先用 C++ 原生工具，没有编译就用 Python 兜底。

为什么需要指纹：
    管线里同一张定妆照/同一段素材会被重复生成或重复拷贝。扫一遍内容指纹，
    就能回答「哪些文件是重复的」「这次比上次多了什么」——去重、增量上传、
    找重复出图都靠它。几万个文件时，Python 逐个 open/read 的开销明显，
    所以把「遍历 + 读取 + 哈希」交给 native/fingerprint（C++，多线程）。

契约（与 native/fingerprint/fp.cpp 一致）：
    fingerprint.exe --root <dir> [--jobs N] [--out file]
    每行一个 JSON：{"path": "...", "size": N, "hash": "16 位十六进制"}
"""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]


def find_binary():
    """找原生工具：环境变量优先，其次仓库内编译产物；没有返回 None。"""
    env = os.environ.get("MANJU_NATIVE_BIN")
    if env and Path(env).exists():
        return Path(env)
    for cand in (REPO_ROOT / "native" / "bin" / "fingerprint.exe",
                 REPO_ROOT / "native" / "bin" / "fingerprint"):
        if cand.exists():
            return cand
    return None


def python_fingerprint(root, algorithm="blake2b"):
    """纯 Python 兜底实现：同内容必然同 hash，与 C++ 版算法不同但用途一致。"""
    out = []
    for p in sorted(Path(root).rglob("*")):
        if not p.is_file():
            continue
        h = hashlib.new(algorithm)
        size = 0
        try:
            with p.open("rb") as f:
                while True:
                    chunk = f.read(1 << 20)
                    if not chunk:
                        break
                    size += len(chunk)
                    h.update(chunk)
        except OSError:
            continue
        out.append({"path": str(p), "size": size, "hash": h.hexdigest()[:16]})
    return out


def native_fingerprint(root, jobs=None, timeout=600):
    """调用原生工具，返回 [(path, size, hash)]；工具不存在/失败返回 None。"""
    exe = find_binary()
    if not exe:
        return None
    cmd = [str(exe), "--root", str(root)]
    if jobs:
        cmd += ["--jobs", str(int(jobs))]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    rows = []
    for line in proc.stdout.decode("utf-8", "replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
        except ValueError:
            continue
        rows.append({"path": d["path"], "size": int(d["size"]), "hash": d["hash"]})
    return rows


def fingerprint(root, jobs=None, prefer_native=True):
    """统一入口：原生优先，失败退回 Python；返回 [{"path","size","hash"}]。"""
    if prefer_native:
        rows = native_fingerprint(root, jobs=jobs)
        if rows is not None:
            return rows
    return python_fingerprint(root)


def duplicates(rows):
    """按 hash 分组，只返回重复项：{hash: [path, ...]}（≥2 个才算重复）。"""
    groups = {}
    for r in rows:
        groups.setdefault(r["hash"], []).append(r["path"])
    return {h: paths for h, paths in groups.items() if len(paths) > 1}


def report(root, jobs=None, prefer_native=True):
    """一次扫描的摘要：文件数 / 总大小 / 重复组数 / 可省字节数。"""
    rows = fingerprint(root, jobs=jobs, prefer_native=prefer_native)
    dups = duplicates(rows)
    total = sum(r["size"] for r in rows)
    wasted = 0
    for paths in dups.values():
        # 每组只留一份，其余都是可省的
        size = next((r["size"] for r in rows if r["path"] == paths[0]), 0)
        wasted += size * (len(paths) - 1)
    return {
        "engine": "native" if (prefer_native and find_binary()) else "python",
        "files": len(rows),
        "bytes": total,
        "dup_groups": len(dups),
        "wasted_bytes": wasted,
        "duplicates": dups,
    }


if __name__ == "__main__":
    # 直接跑：python -m manju.core.native <目录>
    if len(sys.argv) < 2:
        print("usage: python -m manju.core.native <dir>")
        raise SystemExit(2)
    print(json.dumps(report(sys.argv[1]), ensure_ascii=False, indent=2))
