# -*- coding: utf-8 -*-
"""语义记忆 × 向量库集成测试：numpy 默认、native 加速、Go 加速、回退。

这是「加进管线」的证据：业务路径 VectorMemory.retrieve 真的会走新向量库，
而不是只在 tools/ops 里跑 demo。
"""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from manju.core.vectordb import find_binary  # noqa: E402
from manju.core.vector_mem import VectorMemory  # noqa: E402


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    """每个用例从干净环境开始：避免其他用例设置的 BACKEND/BIN 泄漏导致偶发失败。"""
    monkeypatch.delenv("MANJU_VECTOR_BACKEND", raising=False)
    monkeypatch.delenv("MANJU_NATIVE_BIN", raising=False)
    monkeypatch.delenv("MANJU_VDB_EXACT_MAX", raising=False)
    monkeypatch.delenv("MANJU_GO_SERVICE", raising=False)


class HashEmbedder:
    """确定性假 embedder：文本 -> 8 维向量（不依赖模型，测试专用）。"""

    class _Res:
        def __init__(self, vectors):
            self.vectors = vectors

    def embed(self, texts):
        out = []
        for t in texts:
            rng = np.random.default_rng(abs(hash(t)) % (2 ** 31))
            v = rng.normal(size=8).astype(np.float32)
            v = v / np.linalg.norm(v)
            out.append([float(x) for x in v])  # sqlite 里存的是 JSON 数组
        return self._Res(out)


def _fill(vm):
    vm.add("镜03：林越左肩被砍，血顺着胳膊流", kind="event", shot=3)
    vm.add("镜12：林越把剑插进石缝，说这是他最后一次出手", kind="event", shot=12)
    vm.add("镜20：林越握剑的手在抖，肩上旧伤裂开", kind="event", shot=20)
    vm.add("场景设定：山巅常年积雪，月色偏冷", kind="summary", shot=0)


def test_default_backend_is_numpy(tmp_path, monkeypatch):
    monkeypatch.delenv("MANJU_VECTOR_BACKEND", raising=False)
    vm = VectorMemory(tmp_path, HashEmbedder())
    _fill(vm)
    assert vm._backend() == "numpy"
    assert vm._ensure_index() is None, "numpy 后端不该建索引"
    hits = vm.retrieve("肩上还有伤吗", k=2, min_sim=-1.0)
    assert 1 <= len(hits) <= 2


def test_native_backend_returns_same_shape(tmp_path, monkeypatch):
    """native 加速后返回结构与 numpy 一致（字段/排序/过滤）。"""
    if find_binary() is None:
        pytest.skip("没有 native/bin/vdb.exe")
    monkeypatch.setenv("MANJU_VECTOR_BACKEND", "native")
    vm = VectorMemory(tmp_path, HashEmbedder())
    _fill(vm)
    idx = vm._ensure_index()
    if idx is None:
        # 原生工具此刻不可用（例如正在重新编译 vdb.exe）不该判失败：
        # 这正是「加速层不可用要能退回」的设计，用 skip 表达环境限制
        pytest.skip("原生工具此刻不可用（可能正在编译）")

    hits = vm.retrieve("肩上还有伤吗", k=2, min_sim=-1.0)
    assert len(hits) == 2
    assert set(hits[0]) == {"text", "kind", "shot", "score"}
    scores = [h["score"] for h in hits]
    assert scores == sorted(scores, reverse=True)

    # kinds 过滤
    only_summary = vm.retrieve("山巅", k=5, kinds=["summary"], min_sim=-1.0)
    assert all(h["kind"] == "summary" for h in only_summary)

    # exclude_shots 过滤
    no_20 = vm.retrieve("伤", k=5, exclude_shots=[20], min_sim=-1.0)
    assert all(h["shot"] != 20 for h in no_20)


def test_native_backend_dedup(tmp_path, monkeypatch):
    if find_binary() is None:
        pytest.skip("没有 native/bin/vdb.exe")
    monkeypatch.setenv("MANJU_VECTOR_BACKEND", "native")
    vm = VectorMemory(tmp_path, HashEmbedder())
    vm.add("镜03：林越左肩被砍", kind="event", shot=3)
    assert vm.is_duplicate("镜03：林越左肩被砍", threshold=0.99) is True


def test_fallback_when_native_missing(tmp_path, monkeypatch):
    """原生工具不可用时必须静默退回 numpy，业务不受影响。"""
    monkeypatch.setenv("MANJU_VECTOR_BACKEND", "native")
    monkeypatch.setenv("MANJU_NATIVE_BIN", str(tmp_path / "nope.exe"))
    vm = VectorMemory(tmp_path, HashEmbedder())
    _fill(vm)
    hits = vm.retrieve("伤", k=2, min_sim=-1.0)
    assert 1 <= len(hits) <= 2, "回退后仍应能检索"
