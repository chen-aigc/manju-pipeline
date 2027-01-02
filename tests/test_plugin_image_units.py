# -*- coding: utf-8 -*-
"""图像插件离线单测：doubao / sdwebui / openai_image / comfyui / realistic / sdxl。

为什么单独成文件：
    这些模块都直接走 urllib 或 image_gen，测试里必须把所有出口 mock 掉，
    否则一次误调用就会真的花 API 额度或连上本机 ComfyUI。
    所有落盘一律写 tmp_path，绝不碰真实 assets/ 与 projects/。
"""
import base64
import io
import json
import urllib.error

import pytest

from manju import config, image_gen
from manju.core.cost import LocalCostAccumulator, to_si
from manju.plugins.base import ProviderError
from manju.plugins.image import comfyui as comfyui_mod
from manju.plugins.image.comfyui import ComfyUIImage
from manju.plugins.image.doubao import DoubaoImage
from manju.plugins.image.realistic import RealisticImage, SDXLImage
from manju.plugins.image.sdwebui import OpenAIImage, SDWebUIImage


# --------------------------------------------------------------------------- 公共替身
class _Resp:
    """urlopen 的最小替身：既能当上下文管理器，也能被直接 read()。"""

    def __init__(self, payload, status=200):
        if isinstance(payload, bytes):
            self._raw = payload
        else:
            self._raw = json.dumps(payload).encode("utf-8")
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self._raw


def _http_error(code, body):
    return urllib.error.HTTPError(
        "https://x.invalid", code, "err", {},
        io.BytesIO(body.encode("utf-8")))


def _png_bytes(w=16, h=16):
    """生成一张真正能被 integrity.validate_image 打开的小图。"""
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (w, h), (120, 80, 40)).save(buf, format="PNG")
    return buf.getvalue()


def _png_b64():
    return base64.b64encode(_png_bytes()).decode("ascii")


def _doubao(tmp_path, **conf):
    """默认把输出指到 tmp_path，避免任何测试写到真实数据目录。"""
    base = {"out_path": str(tmp_path / "out.png")}
    base.update(conf)
    return DoubaoImage(base)


# --------------------------------------------------------------------------- doubao
class TestDoubaoConfig:
    def test_key_base_model_strip_and_fallback(self, monkeypatch):
        monkeypatch.setattr(config, "ARK_API_KEY", "  sk-test  ")
        monkeypatch.setattr(config, "JIMENG_BASE_URL", "https://x.invalid/api/v3/")
        monkeypatch.setattr(config, "DOUBAO_IMAGE_MODEL", "")
        p = DoubaoImage({})
        assert p._key() == "sk-test"
        assert p._base() == "https://x.invalid/api/v3"
        # 模型配置为空时回落到内置默认，避免把空串发给方舟
        assert p._model() == "doubao-seedream-4-0-250828"
        assert p.available() is True

        monkeypatch.setattr(config, "ARK_API_KEY", "")
        assert p._key() == ""
        assert p.available() is False

        monkeypatch.setattr(config, "JIMENG_BASE_URL", "")
        assert p._base() == "https://ark.cn-beijing.volces.com/api/v3"

    def test_size_precedence_and_presets(self, monkeypatch):
        p = DoubaoImage({})
        monkeypatch.setattr(config, "DOUBAO_IMAGE_SIZE", "portrait_720")
        # 显式尺寸 > 调用方预设名 > 配置 > 默认
        assert p._size() == "720x1280"
        assert p._size("800x600") == "800x600"
        assert p._size("square") == "1024x1024"
        assert p._size((512, 768)) == "512x768"
        assert p._size([64, 128]) == "64x128"
        # 配置里写的是预设名时也要查表
        monkeypatch.setattr(config, "DOUBAO_IMAGE_SIZE", "landscape")
        assert p._size() == "1920x1080"
        # 配置里写的是非预设字符串时原样透传
        monkeypatch.setattr(config, "DOUBAO_IMAGE_SIZE", "1024x1536")
        assert p._size() == "1024x1536"
        # 非法调用参数不能把配置顶掉
        assert p._size(123) == "1024x1536"

    def test_price_matches_keyword_or_config(self, monkeypatch):
        p = DoubaoImage({})
        monkeypatch.setattr(config, "DOUBAO_IMAGE_MODEL", "doubao-seedream-4-5-261028")
        assert p._price() == 0.25
        assert p.cost_estimate() == to_si(0.25)
        monkeypatch.setattr(config, "DOUBAO_IMAGE_MODEL", "seedream-4-0-250828")
        assert p._price() == 0.20
        monkeypatch.setattr(config, "DOUBAO_IMAGE_MODEL", "custom-model")
        monkeypatch.setattr(config, "DOUBAO_IMAGE_PRICE", "0.33")
        assert p._price() == 0.33
        # 配置写坏了也不能抛异常，回到默认单价
        monkeypatch.setattr(config, "DOUBAO_IMAGE_PRICE", "not-a-number")
        assert p._price() == 0.20

    @pytest.mark.parametrize("value,expected", [
        ("on", True), ("true", True), ("1", True), ("YES", True),
        ("off", False), ("", False), (None, False), ("no", False),
    ])
    def test_watermark_truthy_values(self, monkeypatch, value, expected):
        monkeypatch.setattr(config, "DOUBAO_WATERMARK", value)
        assert DoubaoImage({})._watermark() is expected


class TestDoubaoRequest:
    def test_post_json_and_auth_headers(self, monkeypatch):
        captured = {}

        def fake_urlopen(req, timeout=None):
            captured["url"] = req.full_url
            captured["method"] = req.get_method()
            captured["ctype"] = req.get_header("Content-type")
            captured["auth"] = req.get_header("Authorization")
            captured["body"] = (
                json.loads(req.data.decode("utf-8")) if req.data is not None else None)
            captured["timeout"] = timeout
            return _Resp({"data": []})

        monkeypatch.setattr(config, "ARK_API_KEY", "sk-doubao")
        monkeypatch.setattr(config, "JIMENG_BASE_URL", "https://x.invalid/api/v3/")
        monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
        p = DoubaoImage({})
        assert p._request("POST", "/images/generations", {"prompt": "中文"}, timeout=7) == {
            "data": []}
        assert captured["url"] == "https://x.invalid/api/v3/images/generations"
        assert captured["method"] == "POST"
        assert captured["ctype"] == "application/json"
        assert captured["auth"] == "Bearer sk-doubao"
        assert captured["body"] == {"prompt": "中文"}
        assert captured["timeout"] == 7

        # GET 不带 body，仍然带鉴权头
        assert p._request("GET", "/models", timeout=30) == {"data": []}
        assert captured["method"] == "GET" and captured["auth"] == "Bearer sk-doubao"

    @pytest.mark.parametrize("code,retryable", [
        (400, False), (401, False), (429, True), (500, True), (502, True), (503, True),
    ])
    def test_http_error_maps_retryable(self, monkeypatch, code, retryable):
        monkeypatch.setattr(config, "ARK_API_KEY", "sk-test")
        monkeypatch.setattr(
            "urllib.request.urlopen",
            lambda *a, **k: (_ for _ in ()).throw(_http_error(code, "server bad")))
        with pytest.raises(ProviderError) as ei:
            DoubaoImage({})._request("POST", "/images/generations", {})
        assert ei.value.provider == "doubao"
        assert ei.value.retryable is retryable
        assert f"豆包 HTTP {code}" in str(ei.value)
        assert "server bad" in str(ei.value)

    def test_model_not_open_is_not_retryable(self, monkeypatch):
        monkeypatch.setattr(config, "ARK_API_KEY", "sk-test")
        monkeypatch.setattr(
            "urllib.request.urlopen",
            lambda *a, **k: (_ for _ in ()).throw(
                _http_error(400, '{"error":"ModelNotOpen: please open it"}')))
        with pytest.raises(ProviderError) as ei:
            DoubaoImage({})._request("POST", "/images/generations", {})
        assert ei.value.retryable is False
        assert "模型没开通" in str(ei.value)
        # 提示里要带上当前模型名，否则用户不知道该开通哪一个
        assert DoubaoImage({})._model() in str(ei.value)

    def test_invalid_watermark_retries_without_field(self, monkeypatch):
        monkeypatch.setattr(config, "ARK_API_KEY", "sk-test")
        calls = []

        def fake_urlopen(req, timeout=None):
            payload = json.loads(req.data.decode("utf-8"))
            calls.append(payload)
            if "watermark" in payload:
                raise _http_error(400, '{"error":"InvalidParameter: watermark"}')
            return _Resp({"data": [{"url": "https://cdn.invalid/a.png"}]})

        monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
        data = DoubaoImage({})._request(
            "POST", "/images/generations", {"prompt": "p", "watermark": False})
        assert len(calls) == 2
        assert calls[0]["watermark"] is False
        assert "watermark" not in calls[1]
        assert calls[1]["prompt"] == "p"
        assert data["data"][0]["url"] == "https://cdn.invalid/a.png"

    def test_transport_failure_and_bad_json_are_wrapped(self, monkeypatch):
        monkeypatch.setattr(config, "ARK_API_KEY", "sk-test")

        def timeout(*a, **k):
            raise TimeoutError("timed out")

        monkeypatch.setattr("urllib.request.urlopen", timeout)
        with pytest.raises(ProviderError) as ei:
            DoubaoImage({})._request("GET", "/models")
        assert "豆包请求失败" in str(ei.value)
        assert "timed out" in str(ei.value)
        assert ei.value.retryable is True

        # 200 但返回坏 JSON：不能把 ValueError 裸抛给编排层
        monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: _Resp(b"<html>oops"))
        with pytest.raises(ProviderError) as ei2:
            DoubaoImage({})._request("GET", "/models")
        assert "豆包请求失败" in str(ei2.value)


class TestDoubaoCheck:
    def test_check_without_key(self, monkeypatch):
        monkeypatch.setattr(config, "ARK_API_KEY", "")
        assert DoubaoImage({}).check() == (False, "ARK_API_KEY 未配置")

    def test_check_success_and_uses_models_endpoint(self, monkeypatch):
        monkeypatch.setattr(config, "ARK_API_KEY", "sk-test")
        monkeypatch.setattr(config, "DOUBAO_IMAGE_MODEL", "doubao-seedream-4-0-250828")
        monkeypatch.setattr(config, "DOUBAO_IMAGE_SIZE", "portrait_1080")
        calls = []

        def fake_request(self, method, path, payload=None, timeout=120):
            calls.append((method, path, timeout))
            return {"data": [{"id": "doubao-seedream-4-0-250828"}, {"id": "other"}]}

        monkeypatch.setattr(DoubaoImage, "_request", fake_request)
        ok, msg = DoubaoImage({}).check()
        assert ok is True
        assert calls == [("GET", "/models", 30)]
        assert "doubao-seedream-4-0-250828" in msg and "1080x1920" in msg
        assert "0.20" in msg

    def test_check_404_hint_and_error_truncation(self, monkeypatch):
        monkeypatch.setattr(config, "ARK_API_KEY", "sk-test")

        def fake_request(self, method, path, payload=None, timeout=120):
            raise ProviderError("豆包 HTTP 404：not found", provider="doubao")

        monkeypatch.setattr(DoubaoImage, "_request", fake_request)
        ok, msg = DoubaoImage({}).check()
        assert ok is False and "接口 404" in msg and "/api/v3" in msg

        def fake_request2(self, method, path, payload=None, timeout=120):
            raise ProviderError("x" * 500, provider="doubao")

        monkeypatch.setattr(DoubaoImage, "_request", fake_request2)
        ok, msg = DoubaoImage({}).check()
        assert ok is False and len(msg) == 200

    def test_check_model_missing_lists_nearby_seedream(self, monkeypatch):
        monkeypatch.setattr(config, "ARK_API_KEY", "sk-test")
        monkeypatch.setattr(config, "DOUBAO_IMAGE_MODEL", "wanted-model")
        monkeypatch.setattr(
            DoubaoImage, "_request",
            lambda self, *a, **k: {
                "data": [{"id": "doubao-seedream-3-0"}, {"id": "deepseek-chat"}]})
        ok, msg = DoubaoImage({}).check()
        assert ok is False
        assert "wanted-model" in msg and "doubao-seedream-3-0" in msg
        assert "deepseek-chat" not in msg

    def test_check_no_seedream_at_all(self, monkeypatch):
        monkeypatch.setattr(config, "ARK_API_KEY", "sk-test")
        monkeypatch.setattr(
            DoubaoImage, "_request",
            lambda self, *a, **k: {"data": [{"id": "deepseek-chat"}, {"nope": 1}]})
        ok, msg = DoubaoImage({}).check()
        assert ok is False and "未列出任何 seedream" in msg

    def test_list_models_filters_and_failure_returns_empty(self, monkeypatch):
        monkeypatch.setattr(config, "ARK_API_KEY", "sk-test")
        seen = []

        def fake_request(self, method, path, payload=None, timeout=120):
            seen.append((method, path, timeout))
            return {"data": [{"id": "doubao-seedream-4-0"}, {"id": ""},
                             {"id": None}, {"id": "deepseek-chat"}]}

        monkeypatch.setattr(DoubaoImage, "_request", fake_request)
        assert DoubaoImage({}).list_models() == ["doubao-seedream-4-0"]
        assert seen == [("GET", "/models", 30)]

        def boom(self, *a, **k):
            raise ProviderError("down", provider="doubao")

        monkeypatch.setattr(DoubaoImage, "_request", boom)
        assert DoubaoImage({}).list_models() == []


class TestDoubaoGenerate:
    def test_generate_requires_key_and_out_path(self, tmp_path, monkeypatch):
        monkeypatch.setattr(config, "ARK_API_KEY", "")
        with pytest.raises(ProviderError) as ei:
            _doubao(tmp_path).generate("p", "", -1, None)
        assert ei.value.provider == "doubao" and ei.value.retryable is False

        monkeypatch.setattr(config, "ARK_API_KEY", "sk-test")
        with pytest.raises(ValueError, match="out_path"):
            DoubaoImage({}).generate("p", "", -1, None)

    def test_generate_payload_and_url_download(self, tmp_path, monkeypatch):
        monkeypatch.setattr(config, "ARK_API_KEY", "sk-test")
        monkeypatch.setattr(config, "JIMENG_BASE_URL", "https://x.invalid/api/v3")
        monkeypatch.setattr(config, "DOUBAO_IMAGE_MODEL", "doubao-seedream-4-0-250828")
        monkeypatch.setattr(config, "DOUBAO_WATERMARK", "off")
        captured = {}

        def fake_urlopen(req, timeout=None):
            captured["url"] = req.full_url
            captured["payload"] = json.loads(req.data.decode("utf-8"))
            return _Resp({"data": [{"url": "https://cdn.invalid/a.png", "seed": 42}]})

        monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
        p = _doubao(tmp_path)
        downloaded = []

        def fake_download(url, timeout=120):
            downloaded.append(url)
            return _png_bytes()

        monkeypatch.setattr(p, "_download", fake_download)
        res = p.generate("hello", negative="bad", seed=7, size=(64, 96))

        assert captured["url"] == "https://x.invalid/api/v3/images/generations"
        payload = captured["payload"]
        assert payload["model"] == "doubao-seedream-4-0-250828"
        assert payload["prompt"] == "hello\n\n【不要出现】bad"
        assert payload["size"] == "64x96"
        assert payload["response_format"] == "url"
        assert payload["seed"] == 7
        assert payload["watermark"] is False
        assert "image" not in payload

        assert downloaded == ["https://cdn.invalid/a.png"]
        assert res.path == tmp_path / "out.png"
        assert res.path.read_bytes() == _png_bytes()
        assert res.seed == 42 and res.attempts == 1
        assert res.cost.amount_si == to_si(0.20)
        assert res.cost.source.value == "unit_price"
        assert res.cost.detail == {
            "per_image": 0.20, "model": "doubao-seedream-4-0-250828", "size": "64x96"}
        assert res.elapsed >= 0

    def test_generate_b64_response_watermark_on_and_prompt_cap(self, tmp_path, monkeypatch):
        monkeypatch.setattr(config, "ARK_API_KEY", "sk-test")
        monkeypatch.setattr(config, "DOUBAO_WATERMARK", "on")
        captured = {}

        def fake_urlopen(req, timeout=None):
            captured["payload"] = json.loads(req.data.decode("utf-8"))
            return _Resp({"data": [{"b64_json": _png_b64()}]})

        monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
        p = _doubao(tmp_path)
        res = p.generate("x" * 9000, seed=5, size="square")
        payload = captured["payload"]
        # 提示词超长必须截断，否则方舟直接 400
        assert len(payload["prompt"]) == 8000
        # 水印打开时不传 watermark 字段，让服务端用默认值
        assert "watermark" not in payload
        assert payload["size"] == "1024x1024"
        assert payload["seed"] == 5
        assert res.seed == 5
        assert res.path.read_bytes() == _png_bytes()

    def test_generate_seed_random_omitted(self, tmp_path, monkeypatch):
        monkeypatch.setattr(config, "ARK_API_KEY", "sk-test")
        captured = {}

        def fake_urlopen(req, timeout=None):
            captured["payload"] = json.loads(req.data.decode("utf-8"))
            return _Resp({"data": [{"b64_json": _png_b64()}]})

        monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
        _doubao(tmp_path).generate("p", seed=-1)
        # seed=-1 表示随机，不能把 -1 当固定种子发给服务端
        assert "seed" not in captured["payload"]

    def test_generate_ref_image_single_and_multiple(self, tmp_path, monkeypatch):
        monkeypatch.setattr(config, "ARK_API_KEY", "sk-test")
        a = tmp_path / "a.png"
        a.write_bytes(b"AAA")
        b = tmp_path / "b.jpg"
        b.write_bytes(b"BBB")
        payloads = []

        def fake_urlopen(req, timeout=None):
            payloads.append(json.loads(req.data.decode("utf-8")))
            return _Resp({"data": [{"b64_json": _png_b64()}]})

        monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
        p = _doubao(tmp_path, out_path=str(tmp_path / "single.png"))
        p.generate("p", ref_image=a)
        expected_a = "data:image/png;base64," + base64.b64encode(b"AAA").decode("ascii")
        assert payloads[0]["image"] == expected_a

        p2 = _doubao(tmp_path, out_path=str(tmp_path / "multi.png"))
        p2.generate("p", ref_image=[a, b, ""])
        expected_b = "data:image/jpeg;base64," + base64.b64encode(b"BBB").decode("ascii")
        assert payloads[1]["image"] == [expected_a, expected_b]

    def test_image_data_url_url_passthrough_and_jpeg_mime(self, tmp_path):
        p = _doubao(tmp_path)
        assert p._image_data_url("https://cdn.invalid/x.png") == "https://cdn.invalid/x.png"
        jpg = tmp_path / "x.JPG"
        jpg.write_bytes(b"JPEG")
        assert p._image_data_url(jpg) == (
            "data:image/jpeg;base64," + base64.b64encode(b"JPEG").decode("ascii"))

    def test_generate_empty_and_missing_fields(self, tmp_path, monkeypatch):
        monkeypatch.setattr(config, "ARK_API_KEY", "sk-test")
        monkeypatch.setattr(
            "urllib.request.urlopen", lambda *a, **k: _Resp({"data": []}))
        with pytest.raises(ProviderError, match="没有返回图片数据"):
            _doubao(tmp_path).generate("p")

        monkeypatch.setattr(
            "urllib.request.urlopen", lambda *a, **k: _Resp({"data": [{"foo": 1}]}))
        with pytest.raises(ProviderError, match="既没有 url 也没有 b64_json"):
            _doubao(tmp_path).generate("p")

    def test_download_success_and_failure(self, monkeypatch):
        captured = {}

        def fake_urlopen(req, timeout=None):
            captured["url"] = req.full_url
            captured["ua"] = req.get_header("User-agent")
            captured["timeout"] = timeout
            return _Resp(b"IMGDATA")

        monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
        assert DoubaoImage({})._download("https://cdn.invalid/a.png", timeout=9) == b"IMGDATA"
        assert captured["url"] == "https://cdn.invalid/a.png"
        assert captured["ua"] == "Mozilla/5.0" and captured["timeout"] == 9

        def boom(*a, **k):
            raise OSError("dns failed")

        monkeypatch.setattr("urllib.request.urlopen", boom)
        with pytest.raises(ProviderError, match="下载豆包图片失败"):
            DoubaoImage({})._download("https://cdn.invalid/a.png")

    def test_head_ok_delegates_and_degrades(self, tmp_path, monkeypatch):
        p = _doubao(tmp_path)
        monkeypatch.setattr(image_gen, "head_is_cut", lambda path: (False, "ok"))
        assert p.head_ok("x") == (True, "ok")
        monkeypatch.setattr(image_gen, "head_is_cut", lambda path: (True, "cut"))
        assert p.head_ok("x") == (False, "cut")

        def boom(path):
            raise RuntimeError("no image_gen")

        monkeypatch.setattr(image_gen, "head_is_cut", boom)
        assert p.head_ok("x") == (True, "")


# --------------------------------------------------------------------------- sdwebui
class TestSDWebUI:
    def test_url_and_available(self, monkeypatch):
        monkeypatch.setattr(config, "SD_WEBUI_URL", "http://cfg.invalid:7860/")
        assert SDWebUIImage({})._url() == "http://cfg.invalid:7860"
        assert SDWebUIImage({"url": "http://inst.invalid:1/"})._url() == "http://inst.invalid:1"

        captured = {}

        def fake_urlopen(url, timeout=None):
            captured["url"] = url
            captured["timeout"] = timeout
            return _Resp({})

        monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
        assert SDWebUIImage({"url": "http://inst.invalid:1"}).available() is True
        assert captured == {"url": "http://inst.invalid:1/sdapi/v1/options", "timeout": 3}

        def boom(*a, **k):
            raise OSError("connection refused")

        monkeypatch.setattr("urllib.request.urlopen", boom)
        assert SDWebUIImage({"url": "http://inst.invalid:1"}).available() is False

    def test_cost_estimate(self):
        assert SDWebUIImage({}).cost_estimate() == to_si("0.03")

    def test_generate_requires_out_path(self):
        with pytest.raises(ValueError, match="out_path"):
            SDWebUIImage({}).generate("p", "", -1, (64, 64))

    def test_generate_builds_payload_and_writes_image(self, tmp_path, monkeypatch):
        monkeypatch.setattr(config, "SD_WEBUI_URL", "http://cfg.invalid:7860/")
        captured = {}
        b64 = _png_b64()

        def fake_urlopen(req, timeout=None):
            captured["url"] = req.full_url
            captured["method"] = req.get_method()
            captured["ctype"] = req.get_header("Content-type")
            captured["body"] = json.loads(req.data.decode("utf-8"))
            captured["timeout"] = timeout
            return _Resp({
                "images": ["data:image/png;base64," + b64],
                "info": json.dumps({"seed": 99}),
            })

        monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
        p = SDWebUIImage({
            "out_path": str(tmp_path / "out.png"), "steps": 10, "cfg": 5.5,
            "sampler": "Euler a", "url": "http://inst.invalid:1/",
        })
        res = p.generate("中文提示", "bad", 0, (512, 768))
        assert captured["url"] == "http://inst.invalid:1/sdapi/v1/txt2img"
        assert captured["method"] == "POST" and captured["ctype"] == "application/json"
        assert captured["timeout"] == 600
        assert captured["body"] == {
            "prompt": "中文提示", "negative_prompt": "bad",
            "width": 512, "height": 768, "steps": 10, "cfg_scale": 5.5,
            "sampler_name": "Euler a", "seed": -1, "batch_size": 1,
            "send_images": True, "save_images": False,
        }
        assert res.path == tmp_path / "out.png"
        assert res.path.read_bytes() == _png_bytes()
        assert res.seed == 99 and res.attempts == 1
        assert res.cost.amount_si == to_si("0.03")
        assert res.cost.source.value == "local_estimate"

    def test_generate_default_size_and_info_fallback(self, tmp_path, monkeypatch):
        monkeypatch.setattr(config, "IMAGE_DRAFT_W", 320)
        monkeypatch.setattr(config, "IMAGE_DRAFT_H", 640)
        captured = {}

        def fake_urlopen(req, timeout=None):
            captured["body"] = json.loads(req.data.decode("utf-8"))
            # info 不是合法 JSON 时不能把整次生成搞挂
            return _Resp({"images": [_png_b64()], "info": "not-json"})

        monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
        p = SDWebUIImage({"out_path": str(tmp_path / "out.png"),
                          "url": "http://inst.invalid:1"})
        res = p.generate("p", "", 7, None)
        assert captured["body"]["width"] == 320 and captured["body"]["height"] == 640
        assert captured["body"]["seed"] == 7
        assert captured["body"]["negative_prompt"] == ""
        # info 解析失败时用调用方给的 seed 兜底
        assert res.seed == 7

        res2 = p.generate("p", "", 0, None)
        assert res2.seed == 0

    def test_generate_no_images_http_error_and_transport_error(self, tmp_path, monkeypatch):
        monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: _Resp({"images": []}))
        with pytest.raises(ProviderError, match="没有返回图片"):
            SDWebUIImage({"out_path": str(tmp_path / "out.png")}).generate(
                "p", "", -1, (64, 64))

        monkeypatch.setattr(
            "urllib.request.urlopen",
            lambda *a, **k: (_ for _ in ()).throw(_http_error(500, "CUDA OOM")))
        with pytest.raises(ProviderError) as ei:
            SDWebUIImage({"out_path": str(tmp_path / "out.png")}).generate(
                "p", "", -1, (64, 64))
        assert "SD WebUI 返回 500" in str(ei.value) and "CUDA OOM" in str(ei.value)

        monkeypatch.setattr(
            "urllib.request.urlopen",
            lambda *a, **k: (_ for _ in ()).throw(TimeoutError("read timed out")))
        with pytest.raises(ProviderError, match="SD WebUI 调用失败"):
            SDWebUIImage({"out_path": str(tmp_path / "out.png")}).generate(
                "p", "", -1, (64, 64))

    def test_generate_bad_b64_wrapped(self, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "urllib.request.urlopen",
            lambda *a, **k: _Resp({"images": ["!!!!not-base64!!!!"], "info": "{}"}))
        with pytest.raises(ProviderError, match="图片解码失败"):
            SDWebUIImage({"out_path": str(tmp_path / "out.png")}).generate(
                "p", "", -1, (64, 64))

    def test_head_ok(self, tmp_path, monkeypatch):
        p = SDWebUIImage({"out_path": str(tmp_path / "out.png")})
        monkeypatch.setattr(image_gen, "head_is_cut", lambda path: (True, "cut"))
        assert p.head_ok("x") == (False, "cut")
        monkeypatch.setattr(
            image_gen, "head_is_cut",
            lambda path: (_ for _ in ()).throw(RuntimeError("boom")))
        assert p.head_ok("x") == (True, "")


# --------------------------------------------------------------------------- openai_image
class TestOpenAIImage:
    def test_key_base_model_precedence(self, monkeypatch):
        monkeypatch.setattr(config, "OPENAI_IMAGE_API_KEY", "")
        monkeypatch.setattr(config, "SILICONFLOW_API_KEY", "sf-key")
        monkeypatch.setattr(config, "OPENAI_IMAGE_BASE_URL", "https://cfg.invalid/v1/")
        monkeypatch.setattr(config, "OPENAI_IMAGE_MODEL", "")
        p = OpenAIImage({})
        # 专用 Key 没有时才回落到硅基流动的 Key
        assert p._key() == "sf-key" and p.available() is True
        assert p._base() == "https://cfg.invalid/v1"
        assert p._model() == "Kwai-Kolors/Kolors"

        monkeypatch.setattr(config, "OPENAI_IMAGE_API_KEY", "img-key")
        assert p._key() == "img-key"
        p2 = OpenAIImage({"base_url": "https://inst.invalid/v2/", "model": "m2"})
        assert p2._base() == "https://inst.invalid/v2" and p2._model() == "m2"

        monkeypatch.setattr(config, "OPENAI_IMAGE_API_KEY", "")
        monkeypatch.setattr(config, "SILICONFLOW_API_KEY", "")
        assert p.available() is False

    def test_cost_estimate_reads_config(self, monkeypatch):
        monkeypatch.setattr(config, "OPENAI_IMAGE_PRICE", "0.06")
        assert OpenAIImage({}).cost_estimate() == to_si("0.06")
        monkeypatch.setattr(config, "OPENAI_IMAGE_PRICE", "")
        assert OpenAIImage({}).cost_estimate() == to_si("0.05")

    def test_generate_requires_out_path(self):
        with pytest.raises(ValueError, match="out_path"):
            OpenAIImage({}).generate("p", "", -1, (64, 64))

    def test_generate_b64_payload_and_result(self, tmp_path, monkeypatch):
        monkeypatch.setattr(config, "OPENAI_IMAGE_API_KEY", "img-key")
        monkeypatch.setattr(config, "OPENAI_IMAGE_PRICE", "0.06")
        captured = {}

        def fake_urlopen(req, timeout=None):
            captured["url"] = req.full_url
            captured["method"] = req.get_method()
            captured["auth"] = req.get_header("Authorization")
            captured["ctype"] = req.get_header("Content-type")
            captured["body"] = json.loads(req.data.decode("utf-8"))
            captured["timeout"] = timeout
            return _Resp({"data": [{"b64_json": _png_b64()}]})

        monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
        p = OpenAIImage({"out_path": str(tmp_path / "out.png"),
                         "base_url": "https://api.invalid/v1/",
                         "model": "test-model"})
        res = p.generate("中文", "bad", 12, (320, 640))
        assert captured["url"] == "https://api.invalid/v1/images/generations"
        assert captured["method"] == "POST"
        assert captured["auth"] == "Bearer img-key"
        assert captured["ctype"] == "application/json"
        assert captured["timeout"] == 600
        assert captured["body"] == {
            "model": "test-model", "prompt": "中文\n（不要出现：bad）",
            "n": 1, "size": "320x640", "seed": 12,
        }
        assert res.path.read_bytes() == _png_bytes()
        assert res.seed == 12 and res.attempts == 1
        assert res.cost.amount_si == to_si("0.06")
        assert res.cost.source.value == "unit_price"
        assert res.cost.detail == {"model": "test-model"}

    def test_generate_seed_zero_omitted_and_url_download(self, tmp_path, monkeypatch):
        monkeypatch.setattr(config, "OPENAI_IMAGE_API_KEY", "img-key")
        captured = {}

        def fake_urlopen(req, timeout=None):
            # 字符串 URL 是下载图片，Request 是生成请求
            if isinstance(req, str):
                captured["download"] = (req, timeout)
                return _Resp(_png_bytes())
            captured["body"] = json.loads(req.data.decode("utf-8"))
            return _Resp({"data": [{"url": "https://cdn.invalid/a.png"}]})

        monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
        p = OpenAIImage({"out_path": str(tmp_path / "out.png"),
                         "base_url": "https://api.invalid/v1"})
        res = p.generate("p", "", 0, None)
        # seed=0 在旧代码里等同于“没传”，这里锁定该行为，避免无意改动请求体
        assert "seed" not in captured["body"]
        assert captured["download"] == ("https://cdn.invalid/a.png", 120)
        assert res.path.read_bytes() == _png_bytes()
        assert res.seed == 0

    def test_generate_errors(self, tmp_path, monkeypatch):
        monkeypatch.setattr(config, "OPENAI_IMAGE_API_KEY", "img-key")
        p = OpenAIImage({"out_path": str(tmp_path / "out.png"),
                         "base_url": "https://api.invalid/v1"})

        monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: _Resp({"data": []}))
        with pytest.raises(ProviderError, match="没有返回图片"):
            p.generate("p", "", -1, (64, 64))

        monkeypatch.setattr(
            "urllib.request.urlopen", lambda *a, **k: _Resp({"data": [{"foo": 1}]}))
        with pytest.raises(ProviderError, match="既没有 b64 也没有 url"):
            p.generate("p", "", -1, (64, 64))

        monkeypatch.setattr(
            "urllib.request.urlopen",
            lambda *a, **k: (_ for _ in ()).throw(_http_error(429, "rate limited")))
        with pytest.raises(ProviderError) as ei:
            p.generate("p", "", -1, (64, 64))
        assert "图像接口 429" in str(ei.value) and "rate limited" in str(ei.value)

        monkeypatch.setattr(
            "urllib.request.urlopen",
            lambda *a, **k: (_ for _ in ()).throw(TimeoutError("timed out")))
        with pytest.raises(ProviderError, match="图像接口调用失败"):
            p.generate("p", "", -1, (64, 64))

    def test_generate_download_failure_wrapped(self, tmp_path, monkeypatch):
        monkeypatch.setattr(config, "OPENAI_IMAGE_API_KEY", "img-key")

        def fake_urlopen(req, timeout=None):
            if isinstance(req, str):
                raise OSError("download broken")
            return _Resp({"data": [{"url": "https://cdn.invalid/a.png"}]})

        monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
        p = OpenAIImage({"out_path": str(tmp_path / "out.png"),
                         "base_url": "https://api.invalid/v1"})
        with pytest.raises(ProviderError, match="下载生成图失败"):
            p.generate("p", "", -1, (64, 64))

    def test_head_ok(self, tmp_path, monkeypatch):
        p = OpenAIImage({"out_path": str(tmp_path / "out.png")})
        monkeypatch.setattr(image_gen, "head_is_cut", lambda path: (False, ""))
        assert p.head_ok("x") == (True, "")
        monkeypatch.setattr(
            image_gen, "head_is_cut",
            lambda path: (_ for _ in ()).throw(RuntimeError("boom")))
        assert p.head_ok("x") == (True, "")


# --------------------------------------------------------------------------- comfyui
class TestComfyUI:
    def test_available_and_cost(self, monkeypatch):
        monkeypatch.setattr(image_gen, "is_alive", lambda: True)
        assert ComfyUIImage({}).available() is True
        monkeypatch.setattr(image_gen, "is_alive", lambda: False)
        assert ComfyUIImage({}).available() is False
        monkeypatch.setattr(
            image_gen, "is_alive", lambda: (_ for _ in ()).throw(RuntimeError("boom")))
        assert ComfyUIImage({}).available() is False
        assert ComfyUIImage({}).cost_estimate() == to_si(comfyui_mod._PER_IMAGE_YUAN)

    def test_generate_requires_out_path(self):
        with pytest.raises(ValueError, match="out_path"):
            ComfyUIImage({}).generate("p", "", -1, None)

    def test_generate_passes_arguments_and_builds_result(self, tmp_path, monkeypatch):
        captured = {}

        def fake_generate_one(prompt, **kwargs):
            captured["prompt"] = prompt
            captured.update(kwargs)
            return tmp_path / "out.png", 321, 3

        monkeypatch.setattr(image_gen, "generate_one", fake_generate_one)
        monkeypatch.setattr(comfyui_mod, "_LOCAL_ACC", LocalCostAccumulator())
        p = ComfyUIImage({
            "out_path": str(tmp_path / "out.png"), "max_retry": 4,
            "use_ref": False, "require_head": False,
        })
        res = p.generate("p", negative="neg", seed=7, size=(64, 96),
                         ref_image="ref.png", keep_seed_on_retry=True)
        assert captured == {
            "prompt": "p", "negative_prompt": "neg", "seed": 7, "size": (64, 96),
            "out_path": str(tmp_path / "out.png"), "max_retry": 4,
            # 传了参考图就强制开 use_ref，不能被配置关掉
            "use_ref": True, "require_head": False, "keep_seed_on_retry": True,
        }
        assert res.path == tmp_path / "out.png"
        assert res.seed == 321 and res.attempts == 3
        assert res.cost.source.value == "local_estimate"
        assert res.cost.detail == {"per_image_yuan": comfyui_mod._PER_IMAGE_YUAN}
        assert res.cost.amount_si == to_si(comfyui_mod._PER_IMAGE_YUAN)

    def test_generate_default_flags_and_failure_wrapped(self, tmp_path, monkeypatch):
        captured = {}

        def fake_generate_one(prompt, **kwargs):
            captured.update(kwargs)
            return tmp_path / "out.png", 1, 1

        monkeypatch.setattr(image_gen, "generate_one", fake_generate_one)
        monkeypatch.setattr(comfyui_mod, "_LOCAL_ACC", LocalCostAccumulator())
        p = ComfyUIImage({"out_path": str(tmp_path / "out.png")})
        p.generate("p", "", -1, None)
        # 没传参考图时默认沿用配置（默认开启参考图）
        assert captured["use_ref"] is True and captured["require_head"] is True
        assert captured["keep_seed_on_retry"] is False
        assert captured["max_retry"] is None

        def boom(*a, **k):
            raise RuntimeError("ComfyUI down")

        monkeypatch.setattr(image_gen, "generate_one", boom)
        with pytest.raises(ProviderError, match="出图失败"):
            p.generate("p", "", -1, None)

    def test_local_cost_accumulator_keeps_residual(self, tmp_path, monkeypatch):
        # 低于 1 丝的余数必须保留：连续两张不能因为四舍五入每张都少记
        monkeypatch.setattr(image_gen, "generate_one",
                            lambda prompt, **kw: (tmp_path / "out.png", 1, 1))
        monkeypatch.setattr(comfyui_mod, "_LOCAL_ACC", LocalCostAccumulator())
        monkeypatch.setattr(comfyui_mod, "_PER_IMAGE_YUAN", "0.03255")
        p = ComfyUIImage({"out_path": str(tmp_path / "out.png")})
        first = p.generate("p", "", 1, None)
        second = p.generate("p", "", 1, None)
        assert first.cost.amount_si == 325
        assert second.cost.amount_si == 326

    def test_head_ok(self, tmp_path, monkeypatch):
        p = ComfyUIImage({"out_path": str(tmp_path / "out.png")})
        monkeypatch.setattr(image_gen, "head_is_cut", lambda path: (True, "cut"))
        assert p.head_ok("x") == (False, "cut")
        monkeypatch.setattr(
            image_gen, "head_is_cut",
            lambda path: (_ for _ in ()).throw(RuntimeError("boom")))
        assert p.head_ok("x") == (True, "")


# --------------------------------------------------------------------------- realistic / sdxl
class TestPlaceholders:
    def test_realistic_available_and_cost(self, monkeypatch):
        monkeypatch.setattr(config, "REALISTIC_MODEL", "")
        assert RealisticImage({}).available() is False
        monkeypatch.setattr(config, "REALISTIC_MODEL", "realistic.safetensors")
        assert RealisticImage({}).available() is True
        assert RealisticImage({}).cost_estimate() == to_si("0.05")

    def test_realistic_generate_is_explicit_failure(self, monkeypatch):
        monkeypatch.setattr(config, "REALISTIC_MODEL", "realistic.safetensors")
        with pytest.raises(ProviderError) as ei:
            RealisticImage({}).generate("p", "", -1, None)
        assert ei.value.provider == "realistic" and ei.value.retryable is False
        assert "还没实现" in str(ei.value)
        # 报错要告诉用户当前配置，否则不知道是没配模型还是没实现
        assert "realistic.safetensors" in str(ei.value)

    def test_realistic_head_ok(self, tmp_path, monkeypatch):
        p = RealisticImage({})
        monkeypatch.setattr(image_gen, "head_is_cut", lambda path: (False, ""))
        assert p.head_ok("x") == (True, "")
        monkeypatch.setattr(
            image_gen, "head_is_cut",
            lambda path: (_ for _ in ()).throw(RuntimeError("boom")))
        assert p.head_ok("x") == (True, "")

    def test_sdxl_available_cost_generate_head(self, monkeypatch):
        monkeypatch.setattr(config, "SDXL_MODEL", "")
        assert SDXLImage({}).available() is False
        monkeypatch.setattr(config, "SDXL_MODEL", "sdxl.safetensors")
        assert SDXLImage({}).available() is True
        assert SDXLImage({}).cost_estimate() == to_si("0.08")
        with pytest.raises(ProviderError) as ei:
            SDXLImage({}).generate("p", "", -1, None)
        assert ei.value.provider == "sdxl" and ei.value.retryable is False
        assert "sdxl.safetensors" in str(ei.value)
        assert SDXLImage({}).head_ok("x") == (True, "")
