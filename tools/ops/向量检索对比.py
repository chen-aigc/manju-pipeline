#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""向量检索三方对比：C++ 起进程 / numpy 同进程 / Go 常驻 HTTP —— 诚实版。

红队指出的问题：旧版拿「每次起进程 30ms」当基线，得出「Go 快 8x」；
公平对照应该是同进程 numpy。这里把三方放在同一张表里，谁慢谁快一目了然。

用法：
    python tools\\ops\\向量检索对比.py              # 默认 10 万 × 64
    python tools\\ops\\向量检索对比.py --n 300000 --dim 128 --queries 200
"""
import argparse
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402

from manju.core.vectordb import VectorIndex, find_binary  # noqa: E402

GO_EXE = ROOT / "go-service" / "manju-service.exe"


def make_data(n, dim, rng):
    """有结构的向量：真实 embedding 有簇结构，纯随机会让 IVF 召回失真。"""
    n_clusters = max(8, int(n ** 0.5 / 2))
    centers = rng.normal(size=(n_clusters, dim)).astype(np.float32)
    centers /= np.linalg.norm(centers, axis=1, keepdims=True)
    pick = rng.integers(0, n_clusters, size=n)
    return centers[pick] + rng.normal(scale=0.12, size=(n, dim)).astype(np.float32)


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def wait_health(base, timeout=15):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(base + "/health", timeout=1) as r:
                if json.loads(r.read().decode())["ok"]:
                    return True
        except Exception:  # noqa: BLE001
            time.sleep(0.2)
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=100000)
    ap.add_argument("--dim", type=int, default=64)
    ap.add_argument("--queries", type=int, default=30)
    ap.add_argument("--topk", type=int, default=10)
    ap.add_argument("--nprobe", type=int, default=16)
    ap.add_argument("--k", type=int, default=128)
    args = ap.parse_args()

    if find_binary() is None:
        print("  ❌ 没找到 native/bin/vdb.exe，先跑 native\\build.bat")
        return 1

    rng = np.random.default_rng(7)
    vecs = make_data(args.n, args.dim, rng)
    queries = make_data(args.queries, args.dim, rng)
    print("  数据: %d 向量 × %d 维，查询 %d 条，nprobe=%d" % (
        args.n, args.dim, args.queries, args.nprobe))

    work = Path(tempfile.mkdtemp(prefix="vdb-bench-"))
    idx_path = work / "index.vdb"
    proc = None
    try:
        t0 = time.time()
        idx = VectorIndex.build(vecs, k=args.k)
        idx.save(idx_path)
        print("  建索引: %.2f 秒  %.1f MB  %s" % (
            time.time() - t0, idx_path.stat().st_size / 1024 / 1024, idx.stats()))

        vnorm = vecs / np.linalg.norm(vecs, axis=1, keepdims=True)

        # ① numpy 同进程（精确基准，同时提供 ground truth）
        t0 = time.time()
        brute = []
        for q in queries:
            qn = q / np.linalg.norm(q)
            scores = vnorm @ qn
            top = np.argpartition(-scores, args.topk - 1)[: args.topk]
            brute.append({int(i) for i in top})
        brute_ms = (time.time() - t0) / len(queries) * 1000

        # ② C++ 起进程（每次重新读索引）
        loaded = VectorIndex.load(idx_path)
        t0 = time.time()
        cli = [loaded.search(q, topk=args.topk, nprobe=args.nprobe) for q in queries[:10]]
        cli_ms = (time.time() - t0) / 10 * 1000
        cli_recall = sum(len({i for i, _ in c} & gt)
                         for c, gt in zip(cli, brute[:10])) / (10 * args.topk)

        # ③ Go 常驻（批量一次 HTTP；服务不存在则跳过）
        go_ms = None
        go_recall = None
        if GO_EXE.exists():
            port = free_port()
            base = "http://127.0.0.1:%d" % port
            proc = subprocess.Popen(
                [str(GO_EXE), "-addr", "127.0.0.1:%d" % port, "-workers", "1",
                 "-state", str(work / "state.json"), "--vdb", str(idx_path)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if wait_health(base):
                t0 = time.time()
                go_out = idx.search_via_go(queries, topk=args.topk,
                                           nprobe=args.nprobe, base_url=base)
                go_ms = (time.time() - t0) / len(queries) * 1000
                go_recall = sum(len({i for i, _ in g} & gt)
                                for g, gt in zip(go_out, brute)) / (len(queries) * args.topk)
            else:
                print("  ⚠️ Go 服务没起来，跳过该列")

        print("\n  %-22s %10s %10s" % ("方式", "ms/条", "recall@%d" % args.topk))
        print("  %-22s %10.2f %10.2f" % ("numpy 同进程（精确）", brute_ms, 1.0))
        print("  %-22s %10.1f %10.2f" % ("C++ 每次起进程", cli_ms, cli_recall))
        if go_ms is not None:
            print("  %-22s %10.2f %10.2f" % ("Go 常驻（批量HTTP）", go_ms, go_recall))

        print("\n  结论（按 ms/条 排序）:")
        first = "numpy 同进程" if brute_ms <= min(cli_ms, go_ms or 1e9) else (
            "Go 常驻" if (go_ms or 1e9) < cli_ms else "C++ 起进程")
        print("   最快: %s" % first)
        if go_ms is not None:
            print("   Go vs numpy: %.0f%%（numpy 更快时为正值）" % ((go_ms - brute_ms) / brute_ms * 100))
        print("   说明: Go 的价值在并发与进程隔离；单条查询本机 HTTP 往返 1~3ms，")
        print("         数据量小时同进程 numpy 直接算往往更快 —— 不要拿「起进程」当基线。")
        ok = (go_ms is None or go_recall > 0.8) and cli_recall > 0.8
        print("\n  %s" % ("✅ 召回可接受（>0.8）" if ok else "⚠️ 召回偏低，请调大 nprobe"))
        return 0 if ok else 1
    finally:
        if proc is not None:
            proc.kill()
            proc.wait(timeout=10)
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
