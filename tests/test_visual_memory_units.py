# -*- coding: utf-8 -*-
"""视觉特征记忆（core/visual_memory.py）单元测试。

不加载真实 CLIP 模型：模型/处理器用假对象替代，图片用小 PNG，
向量文件只写 tmp_path。
"""
import contextlib
import json
import sys
import types
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from manju.core import visual_memory as vm


class _FakeTensor:
    """够用的假张量：norm / 除法 / 取下标 / tolist。"""

    def __init__(self, arr):
        self.arr = np.asarray(arr, dtype=np.float32)

    def norm(self, dim=-1, keepdim=True):
        if keepdim:
            return _FakeTensor(np.linalg.norm(self.arr, axis=dim, keepdims=True))
        return _FakeTensor(np.linalg.norm(self.arr, axis=dim))

    def __truediv__(self, other):
        return _FakeTensor(self.arr / other.arr)

    def __getitem__(self, idx):
        return _FakeTensor(self.arr[idx])

    def tolist(self):
        return self.arr.tolist()


class _FakeModel:
    def __init__(self, out):
        self.out = out
        self.calls = []
        self.eval_called = False

    def eval(self):
        self.eval_called = True
        return self

    def get_image_features(self, **inputs):
        self.calls.append(inputs)
        return self.out


class _FakeProc:
    def __init__(self):
        self.calls = []

    def __call__(self, **kw):
        self.calls.append(kw)
        return {"pixel_values": _FakeTensor([[1.0, 2.0]])}


def _fake_torch():
    return types.SimpleNamespace(no_grad=contextlib.nullcontext, Tensor=_FakeTensor)


class TestPaths:
    def test_cache_dir_env_override(self, monkeypatch, tmp_path):
        monkeypatch.setenv("ST_CACHE_DIR", str(tmp_path / "cache"))
        assert vm._cache_dir() == str(tmp_path / "cache")

    def test_cache_dir_default(self, monkeypatch):
        monkeypatch.delenv("ST_CACHE_DIR", raising=False)
        expected = str(Path(vm.__file__).resolve().parents[3] / "models")
        assert vm._cache_dir() == expected

    def test_local_model_path(self, monkeypatch, tmp_path):
        monkeypatch.setattr(vm, "_cache_dir", lambda: str(tmp_path))
        monkeypatch.setattr(vm, "_MODEL_NAME", "Org/SomeModel")
        assert vm._local_model_path() is None
        base = tmp_path / "models--Org--SomeModel" / "snapshots"
        (base / "aaa").mkdir(parents=True)
        (base / "aaa" / "config.json").write_text("{}", encoding="utf-8")   # 没有权重
        (base / "aaa" / "notdir").write_text("x", encoding="utf-8")
        assert vm._local_model_path() is None
        good = base / "bbb"
        good.mkdir()
        (good / "model.safetensors").write_bytes(b"0")
        assert vm._local_model_path() == good
        # 排序后取第一个有权重的快照
        (base / "aaa" / "pytorch_model.bin").write_bytes(b"0")
        assert vm._local_model_path() == base / "aaa"


class TestAvailableAndModel:
    def test_available(self, monkeypatch, tmp_path):
        # 缺 torch/transformers
        monkeypatch.setitem(sys.modules, "torch", None)
        monkeypatch.setitem(sys.modules, "transformers", None)
        assert vm.available() is False
        monkeypatch.setitem(sys.modules, "torch", types.ModuleType("torch"))
        monkeypatch.setitem(sys.modules, "transformers", types.ModuleType("transformers"))
        monkeypatch.setattr(vm, "_local_model_path", lambda: None)
        assert vm.available() is False
        monkeypatch.setattr(vm, "_local_model_path", lambda: tmp_path)
        assert vm.available() is True

    def test_load_model_cached(self, monkeypatch):
        fake = object()
        monkeypatch.setattr(vm, "_MODEL", fake)
        assert vm._load_model() is fake

    def test_load_model_not_cached(self, monkeypatch):
        monkeypatch.setattr(vm, "_MODEL", None)
        monkeypatch.setattr(vm, "_local_model_path", lambda: None)
        # CI 环境没有装 transformers：注入假模块，确保走到「模型未缓存」分支而不是 ImportError
        fake = types.ModuleType("transformers")
        fake.ChineseCLIPModel = None
        fake.ChineseCLIPProcessor = None
        monkeypatch.setitem(sys.modules, "transformers", fake)
        with pytest.raises(RuntimeError) as ei:
            vm._load_model()
        assert "未缓存" in str(ei.value)

    def test_load_model_loads_from_local_path(self, monkeypatch, tmp_path):
        monkeypatch.setattr(vm, "_MODEL", None)
        monkeypatch.setattr(vm, "_local_model_path", lambda: tmp_path)
        created = {}

        class FakeModel:
            @classmethod
            def from_pretrained(cls, path, local_files_only=False):
                created["model"] = (path, local_files_only)
                return _FakeModel(None)

        class FakeProc:
            @classmethod
            def from_pretrained(cls, path, local_files_only=False):
                created["proc"] = (path, local_files_only)
                return "proc"

        mod = types.ModuleType("transformers")
        mod.ChineseCLIPModel = FakeModel
        mod.ChineseCLIPProcessor = FakeProc
        monkeypatch.setitem(sys.modules, "transformers", mod)
        model, proc = vm._load_model()
        assert created["model"] == (str(tmp_path), True)
        assert created["proc"] == (str(tmp_path), True)
        assert proc == "proc" and model.eval_called is True
        assert vm._MODEL == (model, "proc")


class TestImageVector:
    def _png(self, tmp_path):
        p = tmp_path / "x.png"
        Image.new("RGB", (4, 4), (10, 20, 30)).save(p)
        return p

    def test_missing_file(self, tmp_path):
        assert vm.image_vector(tmp_path / "nope.png") is None

    def test_tensor_output_normalized(self, monkeypatch, tmp_path):
        p = self._png(tmp_path)
        model = _FakeModel(_FakeTensor([[3.0, 4.0]]))
        proc = _FakeProc()
        monkeypatch.setitem(sys.modules, "torch", _fake_torch())
        monkeypatch.setattr(vm, "_load_model", lambda: (model, proc))
        vec = vm.image_vector(p)
        assert vec == pytest.approx([0.6, 0.8])
        assert len(proc.calls) == 1 and proc.calls[0]["return_tensors"] == "pt"
        assert "pixel_values" in model.calls[0]

    def test_pooler_output_and_tuple_output(self, monkeypatch, tmp_path):
        p = self._png(tmp_path)
        monkeypatch.setitem(sys.modules, "torch", _fake_torch())
        # 新版返回对象：取 pooler_output
        out_obj = types.SimpleNamespace(pooler_output=_FakeTensor([[6.0, 8.0]]))
        model = _FakeModel(out_obj)
        monkeypatch.setattr(vm, "_load_model", lambda: (model, _FakeProc()))
        assert vm.image_vector(p) == pytest.approx([0.6, 0.8])
        # tuple/list：取 out[0]
        model2 = _FakeModel((_FakeTensor([[0.0, 5.0]]),))
        monkeypatch.setattr(vm, "_load_model", lambda: (model2, _FakeProc()))
        assert vm.image_vector(p) == pytest.approx([0.0, 1.0])
        # 只有 last_hidden_state：取 [:, 0]
        hs = _FakeTensor(np.array([[[0.0, 5.0]], [[9.0, 9.0]]], np.float32))   # (2,1,2)
        out3 = types.SimpleNamespace(last_hidden_state=hs)
        model3 = _FakeModel(out3)
        monkeypatch.setattr(vm, "_load_model", lambda: (model3, _FakeProc()))
        assert vm.image_vector(p) == pytest.approx([0.0, 1.0])


class TestCosine:
    def test_edge_cases(self):
        assert vm.cosine([], [1.0]) == 0.0
        assert vm.cosine(None, [1.0]) == 0.0
        assert vm.cosine([1.0, 2.0], [1.0]) == 0.0
        assert vm.cosine([0.0, 0.0], [1.0, 2.0]) == 0.0
        assert vm.cosine([0.0, 0.0], [0.0, 0.0]) == 0.0

    def test_values(self):
        assert vm.cosine([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
        assert vm.cosine([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)
        assert vm.cosine([1.0, 0.0], [-1.0, 0.0]) == pytest.approx(-1.0)
        assert vm.cosine([3.0, 4.0], [6.0, 8.0]) == pytest.approx(1.0)

    def test_pure_python_fallback(self, monkeypatch):
        monkeypatch.setattr(vm, "np", None)
        assert vm.cosine([3.0, 4.0], [3.0, 4.0]) == pytest.approx(1.0)
        assert vm.cosine([0.0, 0.0], [1.0, 0.0]) == 0.0
        assert vm.cosine([1.0, 2.0], [3.0, 4.0]) == pytest.approx(11.0 / (5 ** 0.5 * 25 ** 0.5))


class TestCharacterVisualMemory:
    def test_vec_path_sanitizes(self, tmp_path):
        m = vm.CharacterVisualMemory(tmp_path / "chars")
        assert (tmp_path / "chars").is_dir()
        assert m._vec_path("小明").name == "小明.vec.json"
        assert m._vec_path("a/b:c*?<>|").name == "abc.vec.json"
        assert m._vec_path("  /  ").name == "unknown.vec.json"

    def test_get_or_build_uses_cache(self, tmp_path, monkeypatch):
        m = vm.CharacterVisualMemory(tmp_path)
        p = m._vec_path("甲")
        p.write_text(json.dumps({"model": vm._MODEL_NAME, "vector": [0.1, 0.2]}), encoding="utf-8")
        called = []
        monkeypatch.setattr(vm, "image_vector", lambda path: called.append(path) or [9.0])
        assert m.get_or_build("甲", "portrait.png") == [0.1, 0.2]
        assert called == []

    def test_get_or_build_rebuilds_on_model_or_bad_cache(self, tmp_path, monkeypatch):
        m = vm.CharacterVisualMemory(tmp_path)
        p = m._vec_path("乙")
        p.write_text(json.dumps({"model": "old-model", "vector": [9.0]}), encoding="utf-8")
        monkeypatch.setattr(vm, "image_vector", lambda path: [0.5, 0.5])
        assert m.get_or_build("乙", "p.png") == [0.5, 0.5]
        data = json.loads(p.read_text(encoding="utf-8"))
        assert data["model"] == vm._MODEL_NAME and data["dim"] == 2 and data["vector"] == [0.5, 0.5]
        assert data["source"] == "p.png" and "built_at" in data
        # 坏 JSON 也走重建
        p.write_text("{坏", encoding="utf-8")
        monkeypatch.setattr(vm, "image_vector", lambda path: [0.7])
        assert m.get_or_build("乙", "p.png") == [0.7]

    def test_get_or_build_none_and_write_failure(self, tmp_path, monkeypatch):
        m = vm.CharacterVisualMemory(tmp_path)
        monkeypatch.setattr(vm, "image_vector", lambda path: None)
        assert m.get_or_build("丙", "p.png") is None
        assert not m._vec_path("丙").exists()
        monkeypatch.setattr(vm, "image_vector", lambda path: [1.0])
        monkeypatch.setattr(Path, "write_text", lambda self, *a, **k: (_ for _ in ()).throw(OSError("磁盘满")))
        assert m.get_or_build("丙", "p.png") == [1.0]

    def test_check_levels_and_filters(self, tmp_path, monkeypatch):
        m = vm.CharacterVisualMemory(tmp_path / "chars")
        vecs = {
            "shot.png": [1.0, 0.0],
            "ok.png": [0.9, 0.1],
            "warn.png": [0.7, 0.7],
            "fail.png": [0.0, 1.0],
            "none.png": None,
        }
        monkeypatch.setattr(vm, "image_vector", lambda path: vecs[str(path)])

        assert m.check("shot.png", {}) == []
        assert m.check("none.png", {"甲": "ok.png"}) == []

        exp = {"好": "ok.png", "警": "warn.png", "差": "fail.png", "无": "none.png"}
        rows = m.check("shot.png", exp)
        by = {r["character"]: r for r in rows}
        assert set(by) == {"好", "警", "差"}      # 基准建不出来的角色被跳过
        assert by["好"]["level"] == "OK"
        assert by["警"]["level"] == "WARN"
        assert by["差"]["level"] == "FAIL"
        assert by["好"]["sim"] == pytest.approx(0.9 / (0.9 ** 2 + 0.1 ** 2) ** 0.5, abs=1e-3)
        # 自定义阈值
        rows2 = m.check("shot.png", {"警": "warn.png"}, warn=0.99, fail=0.5)
        assert rows2[0]["level"] == "WARN"
        rows3 = m.check("shot.png", {"警": "warn.png"}, warn=0.4, fail=0.99)
        assert rows3[0]["level"] == "FAIL"
        rows4 = m.check("shot.png", {"警": "warn.png"}, warn=0.1, fail=0.05)
        assert rows4[0]["level"] == "OK"
