# -*- coding: utf-8 -*-
"""补测：headlock.pipeline（骨架+ControlNet）与 headlock.pipeline_v2（区域条件）。

全部离线：post/get/upload_file/urlretrieve 与时间等待均 mock，不连 ComfyUI。
"""
import io
import json
from pathlib import Path

import pytest

from manju.headlock import pipeline as hp
from manju.headlock import pipeline_v2 as hp2
from manju.headlock import profile


class _Resp:
    def __init__(self, payload):
        self._raw = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self._raw


# --------------------------------------------------------------------------- common HTTP helpers
class TestHttpHelpers:
    def test_post_and_get(self, monkeypatch):
        captured = {}

        def fake_urlopen(req, timeout=None):
            captured["url"] = req.full_url
            captured["method"] = req.get_method()
            captured["ctype"] = req.get_header("Content-type")
            captured["body"] = json.loads(req.data.decode("utf-8"))
            captured["timeout"] = timeout
            return _Resp({"prompt_id": "p1"})

        monkeypatch.setattr(hp.urllib.request, "urlopen", fake_urlopen)
        assert hp.post("/prompt", {"x": 1}) == {"prompt_id": "p1"}
        assert captured["url"] == hp.HOST + "/prompt" and captured["method"] == "POST"
        assert captured["ctype"] == "application/json" and captured["body"] == {"x": 1}
        assert captured["timeout"] == 120

        def fake_get(url, timeout=None):
            captured["get_url"] = url
            captured["get_timeout"] = timeout
            return io.BytesIO(b'{"ok": 1}')

        monkeypatch.setattr(hp.urllib.request, "urlopen", fake_get)
        assert hp.get("/history/x") == {"ok": 1}
        assert captured["get_url"] == hp.HOST + "/history/x" and captured["get_timeout"] == 30

    def test_upload_file_multipart(self, tmp_path, monkeypatch):
        src = tmp_path / "a.png"
        src.write_bytes(b"PNGDATA")
        captured = {}

        def fake_urlopen(req, timeout=None):
            captured["url"] = req.full_url
            captured["ctype"] = req.get_header("Content-type")
            captured["body"] = req.data
            captured["timeout"] = timeout
            return _Resp({"name": "up_a.png"})

        monkeypatch.setattr(hp.urllib.request, "urlopen", fake_urlopen)
        assert hp.upload_file(str(src), "up_a.png") == {"name": "up_a.png"}
        assert captured["url"].endswith("/upload/image")
        assert captured["ctype"].startswith("multipart/form-data; boundary=")
        body = captured["body"]
        assert b'filename="up_a.png"' in body and b"PNGDATA" in body
        assert b'name="overwrite"' in body and b"true" in body
        assert captured["timeout"] == 120

    def test_v2_post_get_upload(self, tmp_path, monkeypatch):
        src = tmp_path / "v.png"
        src.write_bytes(b"IMG")
        seen = []

        def fake_urlopen(req, timeout=None):
            url = req.full_url if hasattr(req, "full_url") else req
            data = getattr(req, "data", None)
            seen.append((url, timeout, data))
            if data and b"IMG" in data:
                return _Resp({"name": "v.png"})
            if data:
                return _Resp({"prompt_id": "vpid"})
            return io.BytesIO(b'{"v": 2}')

        monkeypatch.setattr(hp2.urllib.request, "urlopen", fake_urlopen)
        assert hp2.post("/prompt", {"p": 1}) == {"prompt_id": "vpid"}
        assert hp2.get("/history/vpid") == {"v": 2}
        assert hp2.upload_file(str(src), "v.png") == {"name": "v.png"}
        assert seen[0][0] == hp2.HOST + "/prompt" and seen[1][0] == hp2.HOST + "/history/vpid"
        assert seen[2][0] == hp2.HOST + "/upload/image"
        assert b"Content-Disposition: form-data; name=\"image\"; filename=\"v.png\"" in seen[2][2]


# --------------------------------------------------------------------------- pipeline v1 graphs
class TestStageBuilders:
    def test_ipadapter_helper(self):
        wf = {}
        ref = hp._ipadapter(wf, "ref.png", 0.55)
        assert ref == ["13", 0]
        assert wf["10"]["class_type"] == "IPAdapterModelLoader"
        assert wf["11"]["class_type"] == "CLIPVisionLoader"
        assert wf["12"]["inputs"] == {"image": "ref.png", "upload": "image"}
        assert wf["13"]["inputs"]["weight"] == 0.55 and wf["13"]["inputs"]["model"] == ["4", 0]
        assert wf["13"]["inputs"]["image"] == ["12", 0] and wf["13"]["inputs"]["clip_vision"] == ["11", 0]

    def test_controlnet_helper(self):
        wf = {}
        pos, neg = hp._controlnet(wf, "pose.png", ["6", 0], ["7", 0], 1.0, 0.75)
        assert pos == ["22", 0] and neg == ["22", 1]
        assert wf["20"]["inputs"]["image"] == "pose.png"
        assert wf["21"]["inputs"]["control_net_name"] == hp.CN_MODEL
        ins = wf["22"]["inputs"]
        assert ins["strength"] == 1.0 and ins["end_percent"] == 0.75
        assert ins["positive"] == ["6", 0] and ins["negative"] == ["7", 0]

    def test_build_stage1_without_ref(self):
        wf = hp.build_stage1("a girl", "bad", 123, "pose.png")
        assert wf["4"]["inputs"]["ckpt_name"] == hp.CKPT
        assert wf["5"]["inputs"]["width"] == hp.W and wf["5"]["inputs"]["height"] == hp.H
        assert wf["6"]["inputs"]["text"] == "a girl" and wf["7"]["inputs"]["text"] == "bad"
        assert "13" not in wf and "10" not in wf
        ks = wf["3"]["inputs"]
        assert ks["seed"] == 123 and ks["model"] == ["4", 0] and ks["positive"] == ["22", 0]
        assert ks["negative"] == ["22", 1] and ks["latent_image"] == ["5", 0]
        assert ks["steps"] == hp.STEPS and ks["cfg"] == hp.CFG
        assert wf["8"]["inputs"] == {"samples": ["3", 0], "vae": ["4", 2]}
        assert wf["9"]["inputs"] == {"filename_prefix": "hl1", "images": ["8", 0]}

    def test_build_stage1_with_ref(self):
        wf = hp.build_stage1("p", "n", 1, "pose.png", ref_name="ref.png",
                             ipa_weight=0.7, cn_strength=0.9, cn_end=0.6)
        assert "13" in wf and wf["13"]["inputs"]["weight"] == 0.7
        assert wf["3"]["inputs"]["model"] == ["13", 0]
        assert wf["22"]["inputs"]["strength"] == 0.9 and wf["22"]["inputs"]["end_percent"] == 0.6

    def test_build_stage3(self):
        wf = hp.build_stage3("in.png", "mk.png", "p", "n", 9, "ref.png", ipa_weight=0.9, denoise=0.8, grow=12)
        assert wf["50"]["inputs"]["image"] == "in.png" and wf["51"]["inputs"]["image"] == "mk.png"
        assert wf["52"]["inputs"] == {"image": ["51", 0], "channel": "red"}
        assert wf["53"]["inputs"]["expand"] == 12 and wf["53"]["inputs"]["tapered_corners"] is True
        assert wf["54"]["inputs"]["pixels"] == ["50", 0] and wf["54"]["inputs"]["mask"] == ["53", 0]
        assert wf["12"]["inputs"]["image"] == "ref.png" and wf["13"]["inputs"]["weight"] == 0.9
        ks = wf["3"]["inputs"]
        assert ks["denoise"] == 0.8 and ks["model"] == ["13", 0] and ks["latent_image"] == ["54", 0]
        assert wf["9"]["inputs"] == {"filename_prefix": "hl3", "images": ["8", 0]}


# --------------------------------------------------------------------------- run loops
class TestRun:
    def _cfg(self, monkeypatch, mod):
        monkeypatch.setattr(mod.time, "sleep", lambda s: None)
        return mod

    def test_run_failures(self, monkeypatch):
        mod = self._cfg(monkeypatch, hp)
        monkeypatch.setattr(mod, "post", lambda path, payload: {"error": "bad"})
        out, info = mod.run("x", {"a": 1}, "out")
        assert out is None and info.startswith("提交失败") and "bad" in info

        monkeypatch.setattr(mod, "post", lambda path, payload: {"prompt_id": "p1"})
        # get 一直抛异常 → 最终超时（900 次）
        monkeypatch.setattr(mod, "get", lambda path: (_ for _ in ()).throw(OSError("down")))
        out, info = mod.run("x", {"a": 1}, "out")
        assert out is None and info == "超时"

    def test_run_error_status_and_no_output(self, monkeypatch):
        mod = self._cfg(monkeypatch, hp)
        monkeypatch.setattr(mod, "post", lambda path, payload: {"prompt_id": "p1"})
        err = {"p1": {"status": {"status_str": "error", "messages": [
            ["execution_error", {"node_type": "KSampler", "exception_message": "boom" * 50}],
            ["other", {}],
        ]}}}
        monkeypatch.setattr(mod, "get", lambda path: err)
        out, info = mod.run("x", {}, "out")
        assert out is None and info.startswith("KSampler: ") and "boom" in info

        monkeypatch.setattr(mod, "get", lambda path: {"p1": {"status": {}, "outputs": {}}})
        out, info = mod.run("x", {}, "out")
        assert out is None and info == "无输出"

    def test_run_success_downloads(self, monkeypatch, tmp_path):
        mod = self._cfg(monkeypatch, hp)
        monkeypatch.setattr(mod, "post", lambda path, payload: {"prompt_id": "p1"})
        monkeypatch.setattr(mod, "get", lambda path: {"p1": {"status": {"status_str": "success"},
                                                             "outputs": {"9": {"images": [
                                                                 {"filename": "a.png", "subfolder": "sub", "type": "temp"}]}}}})
        got = {}

        def fake_retrieve(url, dst):
            got["url"] = url
            Path(dst).parent.mkdir(parents=True, exist_ok=True)
            Path(dst).write_bytes(b"png")

        monkeypatch.setattr(mod.urllib.request, "urlretrieve", fake_retrieve)
        outdir = tmp_path / "nested" / "out"
        out, info = mod.run("name", {"a": 1}, str(outdir))
        assert out == str(outdir / "name.png") and Path(out).exists()
        assert isinstance(info, float) and info >= 0
        assert "/view?" in got["url"] and "filename=a.png" in got["url"]
        assert "subfolder=sub" in got["url"] and "type=temp" in got["url"]


# --------------------------------------------------------------------------- pipeline_v2 graphs
class TestPipelineV2:
    def test_area_for_head(self):
        prof = {"cx": 0.5, "cy": 0.5, "size": 0.1}
        x, y, fw, fh = hp2.area_for_head(prof)
        assert fw == pytest.approx(0.1 * 0.78 * 3.2) and fh == pytest.approx(0.3)
        assert x == pytest.approx(0.5 - fw / 2) and y == pytest.approx(0.5 - 0.055)
        # 大头部：宽高封顶 1.0，x/y 夹在 [0, 1-fh]
        big = {"cx": 0.2, "cy": 0.2, "size": 0.6}
        x, y, fw, fh = hp2.area_for_head(big)
        assert fw == 1.0 and fh == 1.0 and x == 0.0 and y == 0.0
        # cy 偏下时 y 不超过 1-fh
        low = {"cx": 0.5, "cy": 0.95, "size": 0.2}
        x, y, fw, fh = hp2.area_for_head(low)
        assert y == pytest.approx(1.0 - fh) and y + fh <= 1.0 + 1e-9

    def test_build_headlock_without_and_with_ref(self):
        prof = profile.get_profile("中景", 1)
        wf, area = hp2.build_headlock("1girl", "bad", 42, prof)
        x, y, fw, fh = area
        assert wf["tB"]["class_type"] == "CLIPTextEncode" and "no people" in wf["tB"]["inputs"]["text"]
        assert wf["aB"]["inputs"]["width"] == 1.0 and wf["aB"]["inputs"]["height"] == 1.0
        assert wf["aB"]["inputs"]["strength"] == 0.85
        assert wf["tH"]["inputs"]["text"].endswith("1girl")
        assert wf["aH"]["inputs"]["x"] == x and wf["aH"]["inputs"]["y"] == y
        assert wf["aH"]["inputs"]["width"] == fw and wf["aH"]["inputs"]["height"] == fh
        assert wf["aH"]["inputs"]["strength"] == 1.25
        assert wf["m1"]["inputs"] == {"conditioning_1": ["aB", 0], "conditioning_2": ["aH", 0]}
        ks = wf["3"]["inputs"]
        assert ks["seed"] == 42 and ks["positive"] == ["m1", 0] and ks["negative"] == ["7", 0]
        assert ks["model"] == ["4", 0] and "13" not in wf
        assert wf["9"]["inputs"] == {"filename_prefix": "hlk", "images": ["8", 0]}

        wf2, area2 = hp2.build_headlock("p", "n", 1, prof, ref_name="ref.png", ipa_weight=0.7,
                                        bg_strength=0.5, head_strength=1.5)
        assert wf2["13"]["inputs"]["weight"] == 0.7 and wf2["3"]["inputs"]["model"] == ["13", 0]
        assert wf2["aB"]["inputs"]["strength"] == 0.5 and wf2["aH"]["inputs"]["strength"] == 1.5
        assert wf2["12"]["inputs"]["image"] == "ref.png"

    def test_build_redraw(self):
        wf = hp2.build_redraw("in.png", "mk.png", "p", "n", 7, "ref.png", ipa_weight=0.85, denoise=0.75, grow=10)
        assert wf["50"]["inputs"]["image"] == "in.png" and wf["51"]["inputs"]["image"] == "mk.png"
        assert wf["53"]["inputs"]["expand"] == 10 and wf["54"]["inputs"]["mask"] == ["53", 0]
        assert wf["13"]["inputs"]["weight"] == 0.85 and wf["12"]["inputs"]["image"] == "ref.png"
        ks = wf["3"]["inputs"]
        assert ks["denoise"] == 0.75 and ks["model"] == ["13", 0] and ks["seed"] == 7
        assert wf["9"]["inputs"] == {"filename_prefix": "hlk2", "images": ["8", 0]}

    def test_v2_run_success_and_error(self, monkeypatch, tmp_path):
        monkeypatch.setattr(hp2.time, "sleep", lambda s: None)
        monkeypatch.setattr(hp2, "post", lambda path, payload: {"prompt_id": "p2"})
        monkeypatch.setattr(hp2, "get", lambda path: {"p2": {"status": {"status_str": "success"},
                                                             "outputs": {"9": {"images": [{"filename": "b.png"}]}}}})
        got = {}

        def fake_retrieve(url, dst):
            got["url"] = url
            Path(dst).parent.mkdir(parents=True, exist_ok=True)
            Path(dst).write_bytes(b"png")

        monkeypatch.setattr(hp2.urllib.request, "urlretrieve", fake_retrieve)
        out, info = hp2.run("n2", {}, str(tmp_path / "out2"))
        assert out == str(tmp_path / "out2" / "n2.png") and Path(out).exists()
        assert "filename=b.png" in got["url"] and isinstance(info, float)
        # error status
        monkeypatch.setattr(hp2, "get", lambda path: {"p2": {"status": {"status_str": "error", "messages": [
            ["execution_error", {"node_type": "VAEDecode", "exception_message": "x" * 10}]]}}})
        out2, info2 = hp2.run("n2", {}, str(tmp_path))
        assert out2 is None and info2.startswith("VAEDecode: ")
