#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""素材索引入库：Python 负责 embedding + 建索引，Go 负责检索。

为什么要这个脚本：
    「素材入库」的操作是低频重活：读素材、算 embedding、归一化、建 IVF 索引、落盘；
    「检索」是高频轻活：top-k。分工后 —— Python 入库、Go 常驻内存检索。

用法：
    # 1) 起 Go 服务（可选：带 --vdb 指向索引，就不用手动 reload）
    go-service\\manju-service.exe -addr 127.0.0.1:8600 -workers 2 --vdb D:\\data\\assets.vdb

    # 2) 入库（重建索引并通知 Go reload）
    python tools\\ops\\素材索引入库.py --out D:\\data\\assets.vdb --n 5000 --dim 128
    #    真实数据：--vectors embeddings.npy  （(n, dim) float32，行号即素材 id）

说明：
    没有 embedding 模型时用 --demo 生成结构化随机向量（同一"角色"聚在一起），
    用来验证「入库 → 检索」整条链路；真实场景把 --vectors 指向 npy 即可。
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402

from manju.core.vectordb import VectorIndex, find_binary  # noqa: E402


def demo_vectors(n, dim, seed=0):
    """造有结构的向量：模拟「同一角色/场景的 embedding 聚在一起」。"""
    rng = np.random.default_rng(seed)
    n_clusters = max(8, int(n ** 0.5 / 2))
    centers = rng.normal(size=(n_clusters, dim)).astype(np.float32)
    centers /= np.linalg.norm(centers, axis=1, keepdims=True)
    pick = rng.integers(0, n_clusters, size=n)
    return centers[pick] + rng.normal(scale=0.08, size=(n, dim)).astype(np.float32)


def main():
    ap = argparse.ArgumentParser(description="素材入库：建向量索引 + 通知 Go reload")
    ap.add_argument("--out", required=True, help="索引输出路径（.vdb）")
    ap.add_argument("--vectors", help="可选：.npy 文件 (n, dim) float32；缺省用 --demo")
    ap.add_argument("--n", type=int, default=5000)
    ap.add_argument("--dim", type=int, default=128)
    ap.add_argument("--k", type=int, default=128)
    ap.add_argument("--no-reload", action="store_true", help="只建索引，不通知 Go")
    args = ap.parse_args()

    if find_binary() is None:
        print("  ❌ 没找到 native/bin/vdb.exe，先跑 native\\build.bat")
        return 1

    if args.vectors:
        vecs = np.load(args.vectors).astype(np.float32)
        print("  载入向量: %s  shape=%s" % (args.vectors, vecs.shape))
    else:
        vecs = demo_vectors(args.n, args.dim)
        print("  演示向量: %d × %d 维（结构化随机，仅验证链路）" % vecs.shape)

    t0 = time.time()
    idx = VectorIndex.build(vecs, k=args.k)
    path = idx.save(args.out)
    build_t = time.time() - t0
    size_mb = Path(path).stat().st_size / 1024 / 1024
    print("  ✅ 入库完成: %s  %.1f MB  用时 %.2f 秒  %s" % (
        path, size_mb, build_t, idx.stats()))

    if args.no_reload:
        print("  （跳过 reload：--no-reload）")
        return 0
    try:
        resp = idx.reload_go()
        print("  ✅ Go 已 reload:", json.dumps(resp.get("stats", {}), ensure_ascii=False))
    except Exception as exc:  # noqa: BLE001
        print("  ⚠️ Go 服务未就绪（索引已建好，服务起来时加 --vdb 或手动调 /vdb/reload）：%s" % exc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
