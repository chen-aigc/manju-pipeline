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


class _FakeResp:
    def __init__(self, payload):
        import json
        self._body = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_search_via_go(monkeypatch):
    """检索走 Go：请求体/返回解析正确（不启真服务）。"""
    calls = []

    def fake(req, timeout=None):
        import json
        body = json.loads(req.data.decode("utf-8"))
        calls.append({"url": req.full_url, "body": body})
        return _FakeResp({"results": [{"id": 7, "score": 0.9}, {"id": 3, "score": 0.8}],
                          "n": 100})

    monkeypatch.setattr("manju.core.vectordb.urllib.request.urlopen", fake)
    idx = VectorIndex(4)
    out = idx.search_via_go([[1, 0, 0, 0]], topk=2, nprobe=8,
                            base_url="http://127.0.0.1:8600")
    assert out[0][0] == (7, 0.9)
    assert calls[0]["url"].endswith("/vdb/search")
    assert calls[0]["body"]["topk"] == 2 and calls[0]["body"]["nprobe"] == 8


def test_go_stats_and_reload(monkeypatch):
    urls = []

    def fake(req, timeout=None):
        urls.append(getattr(req, "full_url", req))
        return _FakeResp({"ok": True, "stats": {"n": 10}})

    monkeypatch.setattr("manju.core.vectordb.urllib.request.urlopen", fake)
    idx = VectorIndex(4, path=Path("x.vdb"))
    assert idx.go_stats(base_url="http://127.0.0.1:8600")["stats"]["n"] == 10
    assert idx.reload_go(base_url="http://127.0.0.1:8600")["ok"] is True
    assert urls[0].endswith("/vdb/stats") and urls[1].endswith("/vdb/reload")


def test_exact_fallback_for_small_index(tmp_path):
    """小索引默认全探测（=精确）：召回兜底比调 nprobe 更省事。"""
    if find_binary() is None:
        return
    vecs = _data(n=200, dim=16)
    idx = VectorIndex.build(vecs, k=8)
    path = tmp_path / "e.vdb"
    idx.save(path)
    loaded = VectorIndex.load(path)
    got = loaded.search(vecs[5], topk=5, nprobe=1)  # 故意给很小的 nprobe
    v = vecs / np.linalg.norm(vecs, axis=1, keepdims=True)
    exact = np.argsort(-(v @ v[5]))[:5]
    assert [i for i, _ in got] == [int(i) for i in exact]


def test_add_and_delete(tmp_path):
    """增量维护：加进去能搜到，删掉搜不到，且不需要重训聚类。"""
    if find_binary() is None:
        return
    rng = np.random.default_rng(11)
    base = rng.normal(size=(100, 8)).astype(np.float32)
    idx = VectorIndex.build(base, k=8)
    path = tmp_path / "inc.vdb"
    idx.save(path)
    loaded = VectorIndex.load(path)
    assert loaded.n == 100

    extra = np.array([[9.0] * 8], dtype=np.float32)  # 明显独立的方向
    stats = loaded.add(extra)
    assert stats["n"] == 101

    # 新向量应能被搜到（id 默认从现有最大 id+1 开始 = 100）
    hits = loaded.search(extra[0], topk=1, nprobe=loaded.k)
    assert hits[0][0] == 100, hits

    stats2 = loaded.delete([100])
    assert stats2["n"] == 100
    hits2 = loaded.search(extra[0], topk=1, nprobe=loaded.k)
    assert all(i != 100 for i, _ in hits2)
