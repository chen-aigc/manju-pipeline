#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""素材检索演示：Python 入库 → Go 常驻检索 → 与朴素检索对结果、量延迟。

验证三件事：
    1) 入库链路：npy/演示向量 → IVF 索引（.vdb）+ 通知 Go reload
    2) 检索一致性：Go 返回的 top-k 与 C++/numpy 全量探测一致
    3) 延迟差距：Go 常驻（亚毫秒）vs 每次起 vdb.exe（含索引加载）

用法：
    # 先起服务
    go-service\\manju-service.exe -addr 127.0.0.1:8600 -workers 2 --vdb D:\\tmp\\assets.vdb
    python tools\\ops\\素材检索演示.py
"""
import sys
import tempfile
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402

from manju.core.vectordb import VectorIndex, find_binary  # noqa: E402

N, DIM, K = 20000, 64, 128
QUERIES = 50


def make_vectors(n, dim, seed=0):
    rng = np.random.default_rng(seed)
    centers = rng.normal(size=(max(8, int(n ** 0.5 / 2)), dim)).astype(np.float32)
    centers /= np.linalg.norm(centers, axis=1, keepdims=True)
    pick = rng.integers(0, len(centers), size=n)
    return centers[pick] + rng.normal(scale=0.08, size=(n, dim)).astype(np.float32)


def main():
    if find_binary() is None:
        print("  ❌ 没找到 native/bin/vdb.exe，先跑 native\\build.bat")
        return 1
    base = "http://127.0.0.1:8600"
    work = Path(tempfile.mkdtemp(prefix="vdb-demo-"))
    vec_path = work / "assets.vdb"

    print("\n  ── 1) Python 入库 ──")
    vecs = make_vectors(N, DIM)
    idx = VectorIndex.build(vecs, k=K)
    idx.save(vec_path)
    print("  索引: %s  %.1f MB  %s" % (vec_path, vec_path.stat().st_size / 1024 / 1024,
                                       idx.stats()))

    print("\n  ── 2) 通知 Go reload ──")
    try:
        print("  Go stats:", idx.reload_go(base_url=base))
    except Exception as exc:  # noqa: BLE001
        print("  ❌ Go 服务不可用：%s" % exc)
        print("     先起：go-service\\manju-service.exe -addr 127.0.0.1:8600 --vdb", vec_path)
        return 1

    print("\n  ── 3) 检索：Go 常驻 vs 每次起进程 ──")
    queries = make_vectors(QUERIES, DIM, seed=1)

    t0 = time.time()
    go_res = idx.search_via_go(queries, topk=10, nprobe=16, base_url=base)
    go_ms = (time.time() - t0) / QUERIES * 1000

    t0 = time.time()
    for q in queries[:10]:
        idx.search(q, topk=10, nprobe=16)
    cli_ms = (time.time() - t0) / 10 * 1000

    print("  Go 常驻 : %.3f ms/条（含 HTTP 往返）" % go_ms)
    print("  起进程  : %.1f ms/条（含读索引，只测 10 条）" % cli_ms)
    print("  提速    : %.0fx" % (cli_ms / max(go_ms, 1e-6)))

    # 与「全探测 = 精确」的结果对照：Go 用 nprobe=16 的召回
    exact = [idx.search(q, topk=10, nprobe=K) for q in queries[:10]]
    hit = sum(len({i for i, _ in a} & {i for i, _ in b}) for a, b in zip(go_res[:10], exact))
    recall = hit / 100
    print("  recall@10（nprobe=16 vs 全探测）: %.2f" % recall)
    ok = recall > 0.8 and go_ms < cli_ms
    print("\n  %s" % ("✅ 检索走 Go：常驻内存，快于每次起进程" if ok else "⚠️ 需要复核"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
