#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""向量检索对比：C++ IVF-Flat vs numpy 暴力 —— 速度、召回、落盘大小。

为什么要有这个脚本：
    「自己写向量库」最容易自嗨。这里用可控数据（默认 100k × 64 维）证明三件事：
      1) 建索引多久、文件多大
      2) 检索快多少（同 nprobe 下的平均延迟）
      3) 快得是否合理（与暴力结果的 recall@k 对比，召回掉了就是调 nprobe）

用法：
    python tools\\ops\\向量检索对比.py            # 100k 向量
    python tools\\ops\\向量检索对比.py --n 20000 --dim 128 --queries 30
"""
import argparse
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402

from manju.core.vectordb import VectorIndex, find_binary  # noqa: E402


def make_data(n, dim, rng):
    """随机向量：分成若干簇，模拟「同一角色/场景的向量聚在一起」。"""
    n_clusters = max(8, int(n ** 0.5 / 2))
    centers = rng.normal(size=(n_clusters, dim)).astype(np.float32)
    centers /= np.linalg.norm(centers, axis=1, keepdims=True)
    pick = rng.integers(0, n_clusters, size=n)
    # 噪声别太大：0.35 会让簇几乎重叠，IVF 的召回自然低（真实 embedding 有结构）
    noise = rng.normal(scale=0.12, size=(n, dim)).astype(np.float32)
    return centers[pick] + noise


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=100000)
    ap.add_argument("--dim", type=int, default=64)
    ap.add_argument("--queries", type=int, default=30)
    ap.add_argument("--topk", type=int, default=10)
    ap.add_argument("--nprobe", type=int, default=8)
    ap.add_argument("--k", type=int, default=128)
    args = ap.parse_args()

    if find_binary() is None:
        print("  ❌ 没找到 native/bin/vdb.exe，先跑 native\\build.bat")
        return 1

    rng = np.random.default_rng(7)
    vecs = make_data(args.n, args.dim, rng)
    queries = make_data(args.queries, args.dim, rng)
    print("  数据: %d 向量 × %d 维，查询 %d 条" % (args.n, args.dim, args.queries))

    work = Path(tempfile.mkdtemp(prefix="vdb-bench-"))
    idx_path = work / "index.vdb"
    try:
        t0 = time.time()
        idx = VectorIndex.build(vecs, k=args.k)
        idx.save(idx_path)
        build_t = time.time() - t0
        size_mb = idx_path.stat().st_size / 1024 / 1024
        print("  建索引: %5.2f 秒  文件 %.1f MB  %s" % (build_t, size_mb, idx.stats()))

        loaded = VectorIndex.load(idx_path)
        # 归一化矩阵留着做暴力基准（原生索引文件里不保留内存向量）
        vnorm = vecs / np.linalg.norm(vecs, axis=1, keepdims=True)

        # 原生 IVF：一次进程批量算完（服务化时应常驻加载索引，这里用批量摊掉加载开销）
        t0 = time.time()
        timing = {}
        nat = loaded.search_many(queries, topk=args.topk, nprobe=args.nprobe, timing=timing)
        nat_total = time.time() - t0
        nat_t = nat_total / len(queries) * 1000

        # numpy 暴力（基准：结果的 ground truth 也来自它）
        t0 = time.time()
        brute = []
        for q in queries:
            qn = q / np.linalg.norm(q)
            scores = vnorm @ qn
            top = np.argpartition(-scores, args.topk - 1)[: args.topk]
            top = top[np.argsort(-scores[top])]
            brute.append([(int(i), float(scores[i])) for i in top])
        brute_total = time.time() - t0
        brute_t = brute_total / len(queries) * 1000

        hit = 0
        total = 0
        for got, want in zip(nat, brute):
            want_ids = {i for i, _ in want}
            hit += sum(1 for i, _ in got if i in want_ids)
            total += len(want_ids)
        recall = hit / max(total, 1)

        print("  检索延迟: IVF %.2f ms/条   暴力 %.2f ms/条   加速 %.1fx" % (
            nat_t, brute_t, brute_t / max(nat_t, 1e-9)))
        print("  总耗时  : IVF %.0f ms（含一次索引加载）  暴力 %.0f ms" % (
            nat_total * 1000, brute_total * 1000))
        if timing.get("scan_ms"):
            scan_per = timing["scan_ms"] / max(timing.get("queries", len(queries)), 1)
            print("  纯扫描  : %.2f ms/条（索引加载 %.0f ms 是一次性成本）  → 相对暴力 %.1fx" % (
                scan_per, timing.get("load_ms", 0), brute_t / max(scan_per, 1e-9)))
        print("  recall@%d = %.3f（nprobe=%d，提高 nprobe 可逼近 1.0）" % (
            args.topk, recall, args.nprobe))
        ok = nat_t < brute_t and recall > 0.8
        print("  %s" % ("✅ 更快且召回可接受" if ok else "❌ 需要复核"))
        return 0 if ok else 1
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
