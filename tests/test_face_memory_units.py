# -*- coding: utf-8 -*-
"""补测：core.face_memory（人脸基准缓存与相似度校验）。

不安装/不加载 InsightFace 真模型：app、faces_in、_read_image 全部 mock。
"""
import sys
from types import SimpleNamespace

import pytest

from manju import config
from manju.core import face_memory


class TestConfigHelpers:
    def test_cache_dir_env_override(self, tmp_path, monkeypatch):
        monkeypatch.setenv("INSIGHTFACE_HOME", str(tmp_path))
        assert face_memory._cache_dir() == str(tmp_path)
        monkeypatch.delenv("INSIGHTFACE_HOME", raising=False)
        assert face_memory._cache_dir().endswith("models")

    def test_model_name_order(self, monkeypatch):
        monkeypatch.delenv("FACE_MODEL", raising=False)
        monkeypatch.setattr(config, "FACE_MODEL", "", raising=False)
        assert face_memory._model_name() == face_memory.DEFAULT_MODEL
        monkeypatch.setenv("FACE_MODEL", "buffalo_l")
        assert face_memory._model_name() == "buffalo_l"
        monkeypatch.setattr(config, "FACE_MODEL", "  buffalo_m ", raising=False)
        assert face_memory._model_name() == "buffalo_m"
        monkeypatch.setattr(config, "FACE_MODEL", "   ", raising=False)
        monkeypatch.delenv("FACE_MODEL", raising=False)
        assert face_memory._model_name() == face_memory.DEFAULT_MODEL

    def test_model_dir(self, tmp_path, monkeypatch):
        monkeypatch.setenv("INSIGHTFACE_HOME", str(tmp_path))
        assert face_memory._model_dir("buffalo_l") == tmp_path / "models" / "buffalo_l"
        monkeypatch.setattr(face_memory, "_model_name", lambda: "m1")
        assert face_memory._model_dir() == tmp_path / "models" / "m1"

    def test_available_and_downloaded_models(self, tmp_path, monkeypatch):
        monkeypatch.setenv("INSIGHTFACE_HOME", str(tmp_path))
        monkeypatch.delenv("FACE_MODEL", raising=False)
        monkeypatch.setattr(config, "FACE_MODEL", "buffalo_s", raising=False)
        # 没有模型目录 → False
        assert face_memory.available() is False
        base = tmp_path / "models"
        (base / "buffalo_s").mkdir(parents=True)
        (base / "buffalo_s" / "det.onnx").write_bytes(b"x")
        (base / "buffalo_l").mkdir()
        (base / "buffalo_l" / "a.onnx").write_bytes(b"x")
        (base / "empty").mkdir()
        (base / "stray.txt").write_text("x", encoding="utf-8")
        monkeypatch.setitem(sys.modules, "insightface", SimpleNamespace())
        monkeypatch.setitem(sys.modules, "onnxruntime", SimpleNamespace())
        assert face_memory.available() is True
        assert face_memory.downloaded_models() == ["buffalo_l", "buffalo_s"]
        # 目录不存在时 downloaded_models 返回 []
        monkeypatch.setenv("INSIGHTFACE_HOME", str(tmp_path / "nope"))
        assert face_memory.downloaded_models() == []


class TestMathAndImages:
    def test_cosine(self):
        assert face_memory.cosine([1, 0], [1, 0]) == pytest.approx(1.0)
        assert face_memory.cosine([1, 0], [0, 1]) == pytest.approx(0.0)
        assert face_memory.cosine([1, 0], [-1, 0]) == pytest.approx(-1.0)
        assert face_memory.cosine([], [1]) == 0.0
        assert face_memory.cosine([1], [1, 2]) == 0.0
        assert face_memory.cosine([0, 0], [1, 0]) == 0.0

    def test_read_image(self, tmp_path, monkeypatch):
        seen = {}
        fake_cv2 = SimpleNamespace(IMREAD_COLOR=1,
                                   imdecode=lambda buf, flag: seen.setdefault("decoded", (len(buf), flag)))
        monkeypatch.setitem(sys.modules, "cv2", fake_cv2)
        f = tmp_path / "a.png"
        f.write_bytes(b"12345")
        assert face_memory._read_image(f) == (5, 1)
        assert face_memory._read_image(tmp_path / "missing.png") is None

    def test_faces_in_empty_and_sorted(self, tmp_path, monkeypatch):
        monkeypatch.setattr(face_memory, "_read_image", lambda p: None)
        monkeypatch.setattr(face_memory, "_load_app", lambda: (_ for _ in ()).throw(AssertionError("不应加载模型")))
        assert face_memory.faces_in("x.png") == []

        monkeypatch.setattr(face_memory, "_read_image", lambda p: "IMG")
        faces = [
            SimpleNamespace(normed_embedding=[0.1, 0.2], bbox=[10, 20, 30, 50], det_score=0.91),   # 20x30=600
            SimpleNamespace(embedding=[0.3, 0.4], bbox=[0, 0, 100, 100], det_score=0.88),          # 10000 → 最大
            SimpleNamespace(bbox=[0, 0, 10, 10]),                                                 # 没 embedding → 跳过
            SimpleNamespace(normed_embedding=[0.5], bbox=[1, 2, 3, 4]),                           # 默认 det_score 0
        ]
        monkeypatch.setattr(face_memory, "_load_app", lambda: SimpleNamespace(get=lambda img: faces))
        out = face_memory.faces_in("x.png")
        assert len(out) == 3
        assert out[0]["bbox"] == [0, 0, 100, 100] and out[0]["area"] == 10000
        assert out[0]["vec"] == [0.3, 0.4] and out[0]["det_score"] == 0.88      # embedding 回退
        assert out[1]["vec"] == [0.1, 0.2] and out[1]["bbox"] == [10, 20, 20, 30]  # 转成 x,y,w,h
        assert out[2]["area"] == 4.0 and out[2]["det_score"] == 0.0
        assert [f["area"] for f in out] == sorted((f["area"] for f in out), reverse=True)

    def test_load_app_caches_by_model(self, monkeypatch):
        created = []

        class FaceAnalysis:
            def __init__(self, **kw):
                self.kw = kw
                created.append(self)

            def prepare(self, **kw):
                self.prepared = kw

        monkeypatch.setitem(sys.modules, "insightface", SimpleNamespace())
        monkeypatch.setitem(sys.modules, "insightface.app", SimpleNamespace(FaceAnalysis=FaceAnalysis))
        monkeypatch.setattr(face_memory, "_APP", None)
        monkeypatch.setattr(face_memory, "_APP_MODEL", None)
        monkeypatch.setattr(face_memory, "_cache_dir", lambda: "CACHE")
        monkeypatch.setattr(face_memory, "_model_name", lambda: "m1")
        app1 = face_memory._load_app()
        assert app1 is created[0] and app1.kw == {"name": "m1", "root": "CACHE",
                                                  "providers": ["CPUExecutionProvider"],
                                                  "allowed_modules": ["detection", "recognition"]}
        assert app1.prepared == {"ctx_id": -1, "det_size": (640, 640)}
        # 同模型命中缓存
        assert face_memory._load_app() is app1 and len(created) == 1
        # 切换模型 → 重新创建
        monkeypatch.setattr(face_memory, "_model_name", lambda: "m2")
        app2 = face_memory._load_app()
        assert app2 is not app1 and len(created) == 2 and app2.kw["name"] == "m2"


class TestFaceIdentityMemory:
    def _mem(self, tmp_path, monkeypatch, model="m1"):
        monkeypatch.setattr(face_memory, "_model_name", lambda: model)
        return face_memory.FaceIdentityMemory(tmp_path / "chars")

    def test_vec_path_sanitizes(self, tmp_path, monkeypatch):
        mem = self._mem(tmp_path, monkeypatch)
        assert mem._vec_path("月白") == tmp_path / "chars" / "月白.face.json"
        assert mem._vec_path("a/b:c*?") == tmp_path / "chars" / "abc.face.json"
        assert mem._vec_path("  ") == tmp_path / "chars" / "unknown.face.json"
        assert mem._vec_path("///") == tmp_path / "chars" / "unknown.face.json"

    def test_get_or_build_cache_and_model_switch(self, tmp_path, monkeypatch):
        mem = self._mem(tmp_path, monkeypatch)
        calls = []

        def fake_faces(path):
            calls.append(path)
            return [{"vec": [1.0, 0.0], "det_score": 0.91234}]

        monkeypatch.setattr(face_memory, "faces_in", fake_faces)
        data = mem.get_or_build("月白", "p1.png")
        assert data["model"] == "m1" and data["vector"] == [1.0, 0.0]
        assert data["source"] == "p1.png" and data["det_score"] == 0.9123 and data["built_at"]
        assert (tmp_path / "chars" / "月白.face.json").exists()
        # 第二次命中缓存，不再检测
        data2 = mem.get_or_build("月白", "p2.png")
        assert data2 == data and len(calls) == 1
        # 换模型 → 旧向量不可比，重算
        monkeypatch.setattr(face_memory, "_model_name", lambda: "m2")
        calls.clear()
        data3 = mem.get_or_build("月白", "p3.png")
        assert data3["model"] == "m2" and len(calls) == 1
        # 缓存坏了也能重建
        (tmp_path / "chars" / "月白.face.json").write_text("{bad", encoding="utf-8")
        data4 = mem.get_or_build("月白", "p4.png")
        assert data4["model"] == "m2"
        # 检不出人脸 → None，不写缓存
        monkeypatch.setattr(face_memory, "faces_in", lambda p: [])
        assert mem.get_or_build("新人", "p.png") is None
        assert not (tmp_path / "chars" / "新人.face.json").exists()

    def test_check_levels(self, tmp_path, monkeypatch):
        mem = self._mem(tmp_path, monkeypatch)
        assert mem.check("shot.png", {}) == ([], 0)
        monkeypatch.setattr(face_memory, "faces_in", lambda p: [])
        assert mem.check("shot.png", {"A": "a.png"}) == ([], 0)

        bases = {
            "A": {"vector": [1.0, 0.0]},
            "B": {"vector": [0.0, 1.0]},
            "C": {"vector": [1.0, 0.0]},
            "None": None,
        }
        monkeypatch.setattr(mem, "get_or_build", lambda name, portrait: bases.get(name))
        monkeypatch.setattr(face_memory, "faces_in", lambda p: [
            {"vec": [1.0, 0.0], "det_score": 0.9}, {"vec": [0.6, 0.8], "det_score": 0.8}])
        # A best=1.0 OK; B best=0.8 OK (warn=0.45, fail=0.32); 设置 B 向量让 best=0.4→WARN；None 被跳过
        bases["B"] = {"vector": [-1.0, 0.0]}       # cos vs [1,0]=-1; vs [0.6,0.8]=-0.6 → fail
        res, count = mem.check("shot.png", {"A": "a.png", "B": "b.png", "C": "c.png", "None": "n.png"},
                               warn=0.45, fail=0.32)
        assert count == 2
        by = {r["character"]: r for r in res}
        assert set(by) == {"A", "B", "C"}
        assert by["A"]["level"] == "OK" and by["A"]["sim"] == 1.0
        assert by["B"]["level"] == "FAIL"
        # 0.32 <= sim < 0.45 → WARN
        monkeypatch.setattr(face_memory, "faces_in", lambda p: [{"vec": [1.0, 0.0], "det_score": 0.9}])
        bases["C"] = {"vector": [0.4, 0.9165]}     # cos with [1,0]=0.4
        res2, _ = mem.check("shot.png", {"C": "c.png"}, warn=0.45, fail=0.32)
        assert res2[0]["level"] == "WARN" and 0.32 <= res2[0]["sim"] < 0.45
        bases["C"] = {"vector": [0.31225, 0.95]}   # cos ≈ 0.312 → 略小于 fail
        res3, _ = mem.check("shot.png", {"C": "c.png"}, warn=0.45, fail=0.32)
        assert res3[0]["level"] == "FAIL"
