# -*- coding: utf-8 -*-
"""向量库测试：构建/落盘/检索一致性、numpy 兜底、nprobe 精确性。"""
import sys
from pathlib import Path

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from manju.core.vectordb import VectorIndex, find_binary  # noqa: E402


def _data(n=200, dim=16, seed=0):
    rng = np.random.default_rng(seed)
    centers = rng.normal(size=(8, dim))
    pick = rng.integers(0, 8, size=n)
    return (centers[pick] + rng.normal(scale=0.05, size=(n, dim))).astype(np.float32)


def test_numpy_index_search(tmp_path):
    vecs = _data()
    idx = VectorIndex.build(vecs)
    # 没有原生工具时应该明确是 numpy 引擎
    if find_binary() is None:
        assert idx.engine == "numpy"
    res = idx.search(vecs[0], topk=5)
    assert len(res) == 5
    assert res[0][0] == 0, "查自己应排第一"
    scores = [s for _, s in res]
    assert scores == sorted(scores, reverse=True)


def test_native_roundtrip_and_recall(tmp_path):
    """原生可用时：落盘再加载，nprobe=k 时结果应与暴力完全一致。"""
    if find_binary() is None:
        return
    vecs = _data(n=300, dim=16)
    idx = VectorIndex.build(vecs, k=16)
    path = tmp_path / "t.vdb"
    idx.save(path)
    loaded = VectorIndex.load(path)
    assert loaded.stats()["n"] == 300

    exact = loaded.search(vecs[3], topk=10, nprobe=16)  # 全探测 = 精确
    # 暴力基准自己算（原生索引文件不保留内存矩阵）
    v = vecs / np.linalg.norm(vecs, axis=1, keepdims=True)
    q = v[3]
    scores = v @ q
    top = np.argsort(-scores)[:10]
    assert [i for i, _ in exact] == [int(i) for i in top]


def test_nprobe_tradeoff(tmp_path):
    """nprobe 越小越快但召回可能下降：这里只验证 nprobe 参数被接受且结果合法。"""
    if find_binary() is None:
        return
    vecs = _data(n=300, dim=16)
    idx = VectorIndex.build(vecs, k=16)
    path = tmp_path / "t.vdb"
    idx.save(path)
    loaded = VectorIndex.load(path)
    for probe in (1, 4, 16):
        res = loaded.search(vecs[7], topk=5, nprobe=probe)
        assert 1 <= len(res) <= 5


def test_search_many_matches_single(tmp_path):
    if find_binary() is None:
        return
    vecs = _data(n=120, dim=8)
    idx = VectorIndex.build(vecs, k=8)
    path = tmp_path / "t.vdb"
    idx.save(path)
    loaded = VectorIndex.load(path)
    many = loaded.search_many(vecs[:3], topk=3, nprobe=8)
    singles = [loaded.search(vecs[i], topk=3, nprobe=8) for i in range(3)]
    assert [x for x in many] == [x for x in singles]


def test_stats_fields(tmp_path):
    vecs = _data(n=50, dim=8)
    idx = VectorIndex.build(vecs, k=4)
    st = idx.stats()
    assert st["dim"] == 8
