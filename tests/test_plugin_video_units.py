# -*- coding: utf-8 -*-
"""视频插件离线单元测试：可灵、即梦、云端骨架（Vidu/海螺）、null/manual、Blender 占位。

为什么全部 mock 外部依赖：
    这些插件的关键价值是参数拼装、失败分类、产物落盘。真实调用既慢又花钱，
    还会让单测变成联网测试；所以 HTTP 用假响应、视频完整性校验用桩，
    只保留 tmp_path 里的落盘断言，不碰真实 projects/、assets/。
"""
import base64
import io
import json
import urllib.error
from types import SimpleNamespace

import pytest

from manju import config
from manju.plugins.base import ProviderError, VideoResult
from manju.plugins.video import cloud


# ============================================================ 公共替身
class _Resp:
    """最小假响应：json/bytes 都能当，支持 with 语句。"""

    def __init__(self, payload):
        if isinstance(payload, bytes):
            self._raw = payload
        else:
            self._raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    def read(self, *args):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _http_error(code, body='{"message":"boom"}'):
    """构造带响应体的 HTTPError，供被测代码读 body 判错误类型。"""
    return urllib.error.HTTPError(
        "https://example.invalid", code, "err", {}, io.BytesIO(body.encode("utf-8")))


class _Clock:
    """只前进的本地时钟，替代轮询里的 time.time/time.sleep。"""

    def __init__(self, step=1.0):
        self.now = 1000.0
        self.step = step

    def time(self):
        self.now += self.step
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def _freeze_time(monkeypatch, mod, step=1.0):
    """冻结模块里的 time：既不真睡 poll_interval，超时也能快速到达。"""
    clock = _Clock(step)
    monkeypatch.setattr(mod.time, "time", clock.time)
    monkeypatch.setattr(mod.time, "sleep", clock.sleep)
    return clock


def _image(tmp_path, name="first.png", data=b"fake-png-bytes"):
    path = tmp_path / name
    path.write_bytes(data)
    return path


@pytest.fixture(autouse=True)
def _no_acl_copy(monkeypatch):
    """挡掉 Windows 下 atomic 覆盖写时起的 PowerShell ACL 复制子进程。

    它不属于被测插件逻辑；不挡掉既会拖慢用例，也违背「子进程全部 mock」。
    """
    from manju.core import atomic

    monkeypatch.setattr(atomic, "_copy_acl", lambda src, dst: None)


# ============================================================ 可灵
def _kling(monkeypatch, **overrides):
    """按用例改 config 后返回 (模块, 插件实例)。"""
    from manju.plugins.video import kling

    values = {
        "KLING_API_KEY": "test-key",
        "KLING_BASE_URL": "https://kling.test",
        "KLING_MODEL": "kling-2.6",
        "KLING_DURATION": 0,
        "KLING_RESOLUTION": "720p",
        "KLING_AUDIO": "off",
        "KLING_IMAGE_FORMAT": "data_uri",
    }
    values.update(overrides)
    for name, value in values.items():
        monkeypatch.setattr(config, name, value, raising=False)
    return kling, kling.KlingVideo({})


class TestKlingBasics:
    def test_defaults_and_available(self, monkeypatch):
        _, p = _kling(monkeypatch, KLING_API_KEY="  test-key  ",
                      KLING_BASE_URL="", KLING_MODEL="",
                      KLING_RESOLUTION="", KLING_AUDIO="")
        assert p._base() == "https://api-singapore.klingai.com"
        assert p._model() == "kling-2.6"
        assert p._resolution() == "720p"
        assert p._audio() == "off"
        assert p._key() == "test-key"
        assert p.available() is True
        assert p.takes_seconds_async() is True
        assert p.supports_keyframes() is True

    def test_missing_key_unavailable(self, monkeypatch):
        _, p = _kling(monkeypatch, KLING_API_KEY="")
        assert p.available() is False

    def test_base_and_key_survive_whitespace(self, monkeypatch):
        _, p = _kling(monkeypatch, KLING_BASE_URL="https://kling.test///",
                      KLING_API_KEY="  abc  ")
        assert p._base() == "https://kling.test"
        assert p._key() == "abc"

    def test_audio_native_is_case_insensitive(self, monkeypatch):
        _, p = _kling(monkeypatch, KLING_AUDIO="Native")
        assert p._audio() == "native"

    @pytest.mark.parametrize(("model", "res", "want"), [
        ("kling-4.0-flash", "1080p", "720p"),   # flash 官方只给 720p
        ("kling-2.6", "1080p", "1080p"),
        ("kling-2.6", "1080", "1080p"),
        ("kling-2.6", "full", "1080p"),
        ("kling-2.6", "720p", "720p"),
        ("kling-2.6", "4k", "720p"),            # 非法分辨率退回 720p
    ])
    def test_resolution_aliases(self, monkeypatch, model, res, want):
        _, p = _kling(monkeypatch, KLING_MODEL=model, KLING_RESOLUTION=res)
        assert p._resolution() == want

    @pytest.mark.parametrize(
        ("model", "cfg_duration", "want", "expected"),
        [
            ("kling-2.6", 0, 3, 5),             # 老模型 5 秒起，3 秒被抬到 5
            ("kling-2.6", 0, 7, 10),            # 老模型只接受 5/10
            ("kling-2.6", 0, 10, 10),
            ("kling-2.6", 10, 3, 10),           # 配置优先于调用方 want
            ("kling-3.0", 0, 12, 10),
            ("kling-4.0", 0, 3, 3),
            ("kling-4.0", 0, 25, 20),
            ("kling-4.0", 12, 3, 12),
            ("kling-4.0-flash", 0, 1, 3),
            ("unknown-model", 0, 5, 5),
            ("unknown-model", 0, 7, 10),
        ],
    )
    def test_duration_clamps_to_model_range(self, monkeypatch, model,
                                            cfg_duration, want, expected):
        _, p = _kling(monkeypatch, KLING_MODEL=model,
                      KLING_DURATION=cfg_duration)
        assert p._duration(want) == expected

    @pytest.mark.parametrize(("model", "res", "duration", "expected_si"), [
        ("kling-2.6", "1080p", 5, 22500),       # 0.5 积分/秒 * 0.9 元 * 5 秒
        ("kling-2.6", "720p", 5, 13500),
        ("kling-4.0-flash", "1080p", 5, 27000),  # 强制 720p：0.6*0.9*5
        ("kling-4.0", "1080p", 3, 40500),        # 1.5*0.9*3
        ("kling-3.0", "1080p", 5, 36000),        # 0.8*0.9*5
        ("unknown-model", "720p", 5, 45000),     # 未知模型按 1 积分/秒兜底
    ])
    def test_cost_estimate_uses_price_table(self, monkeypatch, model, res,
                                            duration, expected_si):
        _, p = _kling(monkeypatch, KLING_MODEL=model, KLING_RESOLUTION=res)
        assert p.cost_estimate(duration) == expected_si


class TestKlingRequest:
    def test_request_posts_json_with_auth(self, monkeypatch):
        kling, p = _kling(monkeypatch)
        seen = {}

        def fake(req, timeout=None):
            seen["req"] = req
            seen["timeout"] = timeout
            return _Resp({"code": 0, "data": {"ok": True}})

        monkeypatch.setattr(kling.urllib.request, "urlopen", fake)
        data = p._request("POST", "/x", {"text": "中文"}, timeout=9)

        assert data == {"code": 0, "data": {"ok": True}}
        req = seen["req"]
        assert req.full_url == "https://kling.test/x"
        assert req.get_method() == "POST"
        assert seen["timeout"] == 9
        headers = {k.lower(): v for k, v in req.header_items()}
        assert headers["authorization"] == "Bearer test-key"
        assert headers["content-type"] == "application/json"
        # ensure_ascii=False：中文按 UTF-8 发，不转成 \u 转义
        assert json.loads(req.data.decode("utf-8")) == {"text": "中文"}

    def test_request_get_has_no_body(self, monkeypatch):
        kling, p = _kling(monkeypatch)
        seen = {}

        def fake(req, timeout=None):
            seen["req"] = req
            return _Resp({"code": 0})

        monkeypatch.setattr(kling.urllib.request, "urlopen", fake)
        assert p._request("GET", "/tasks") == {"code": 0}
        assert seen["req"].data is None
        assert seen["req"].get_method() == "GET"

    @pytest.mark.parametrize(("code", "retryable"), [
        (429, True), (500, True), (502, True), (503, True), (504, True),
        (400, False), (401, False), (403, False),
    ])
    def test_http_error_maps_retryable(self, monkeypatch, code, retryable):
        kling, p = _kling(monkeypatch)

        def fake(req, timeout=None):
            raise _http_error(code, "上游错误")

        monkeypatch.setattr(kling.urllib.request, "urlopen", fake)
        with pytest.raises(ProviderError) as ei:
            p._request("GET", "/x")
        assert ei.value.provider == "kling"
        assert ei.value.retryable is retryable
        assert f"可灵 HTTP {code}" in str(ei.value)
        assert "上游错误" in str(ei.value)

    def test_network_error_becomes_provider_error(self, monkeypatch):
        kling, p = _kling(monkeypatch)

        def fake(req, timeout=None):
            raise OSError("网络不可达")

        monkeypatch.setattr(kling.urllib.request, "urlopen", fake)
        with pytest.raises(ProviderError) as ei:
            p._request("GET", "/x")
        assert "可灵请求失败" in str(ei.value)
        assert "网络不可达" in str(ei.value)
        assert ei.value.provider == "kling"

    def test_unwrap_accepts_code_zero_or_missing(self):
        from manju.plugins.video.kling import KlingVideo

        assert KlingVideo._unwrap({"code": 0, "data": {"id": "t"}}) == {"id": "t"}
        assert KlingVideo._unwrap({"data": 1}) == 1

    def test_unwrap_business_code_raises(self):
        from manju.plugins.video.kling import KlingVideo

        with pytest.raises(ProviderError) as ei:
            KlingVideo._unwrap({"code": 1100, "message": "无额度"})
        assert ei.value.provider == "kling"
        assert "1100" in str(ei.value)
        assert "无额度" in str(ei.value)

    @pytest.mark.parametrize(("base", "expected"), [
        ("https://api-singapore.klingai.com",
         ["https://api-singapore.klingai.com", "https://api-beijing.klingai.com"]),
        ("https://api-beijing.klingai.com",
         ["https://api-beijing.klingai.com", "https://api-singapore.klingai.com"]),
        ("https://kling.test",
         ["https://kling.test", "https://api-beijing.klingai.com",
          "https://api-singapore.klingai.com"]),
    ])
    def test_bases_order_and_dedupe(self, monkeypatch, base, expected):
        _, p = _kling(monkeypatch, KLING_BASE_URL=base)
        assert p._bases() == expected


class TestKlingCheck:
    def test_check_without_key(self, monkeypatch):
        _, p = _kling(monkeypatch, KLING_API_KEY="")
        assert p.check() == (False, "KLING_API_KEY 未配置")

    def test_check_ok_on_first_base(self, monkeypatch):
        kling, p = _kling(monkeypatch)
        seen = []

        def fake(req, timeout=None):
            seen.append(req.full_url)
            return _Resp(b"{}")

        monkeypatch.setattr(kling.urllib.request, "urlopen", fake)
        ok, msg = p.check()
        assert ok is True
        assert "base=https://kling.test" in msg
        assert "model=kling-2.6" in msg
        assert seen == ["https://kling.test/tasks"]

    def test_check_401_then_400_on_fallback_suggests_base(self, monkeypatch):
        kling, p = _kling(monkeypatch)
        seen = []

        def fake(req, timeout=None):
            seen.append(req.full_url)
            if len(seen) == 1:
                raise _http_error(401, '{"message":"bad key"}')
            raise _http_error(400, '{"message":"missing task_ids"}')

        monkeypatch.setattr(kling.urllib.request, "urlopen", fake)
        ok, msg = p.check()
        assert ok is True
        assert "https://api-beijing.klingai.com" in msg
        assert "建议" in msg
        assert len(seen) == 2

    @pytest.mark.parametrize("code", [400, 404, 422])
    def test_check_auth_passed_codes(self, monkeypatch, code):
        kling, p = _kling(monkeypatch)

        def fake(req, timeout=None):
            raise _http_error(code, "参数不全")

        monkeypatch.setattr(kling.urllib.request, "urlopen", fake)
        ok, msg = p.check()
        assert ok is True
        assert "Key 可用" in msg

    def test_check_all_unauthorized(self, monkeypatch):
        kling, p = _kling(monkeypatch)
        seen = []

        def fake(req, timeout=None):
            seen.append(req.full_url)
            raise _http_error(401, "bad key")

        monkeypatch.setattr(kling.urllib.request, "urlopen", fake)
        ok, msg = p.check()
        assert ok is False
        assert msg == "HTTP 401：bad key"
        assert len(seen) == 3

    def test_check_network_failure(self, monkeypatch):
        kling, p = _kling(monkeypatch)

        def fake(req, timeout=None):
            raise OSError("离线")

        monkeypatch.setattr(kling.urllib.request, "urlopen", fake)
        ok, msg = p.check()
        assert ok is False
        assert "连接失败" in msg

    def test_check_other_http_code_continues_to_next_base(self, monkeypatch):
        kling, p = _kling(monkeypatch)
        seen = []

        def fake(req, timeout=None):
            seen.append(req.full_url)
            if len(seen) == 1:
                raise _http_error(500, "节点临时故障")
            return _Resp(b"{}")

        monkeypatch.setattr(kling.urllib.request, "urlopen", fake)
        ok, msg = p.check()
        assert ok is True
        assert "https://api-beijing.klingai.com" in msg
        assert len(seen) == 2


class TestKlingImagePayload:
    def test_png_becomes_data_uri(self, monkeypatch, tmp_path):
        _, p = _kling(monkeypatch)
        img = _image(tmp_path, "a.png", b"\x89PNG-bytes")
        payload = p._image_payload(img)
        prefix = "data:image/png;base64,"
        assert payload.startswith(prefix)
        assert base64.b64decode(payload[len(prefix):]) == b"\x89PNG-bytes"

    def test_jpg_maps_to_jpeg(self, monkeypatch, tmp_path):
        _, p = _kling(monkeypatch)
        img = _image(tmp_path, "a.jpg", b"jpeg-bytes")
        assert p._image_payload(img).startswith("data:image/jpeg;base64,")

    def test_base64_mode_returns_raw(self, monkeypatch, tmp_path):
        _, p = _kling(monkeypatch, KLING_IMAGE_FORMAT="base64")
        img = _image(tmp_path, "a.png", b"raw")
        assert p._image_payload(img) == base64.b64encode(b"raw").decode("ascii")

    def test_existing_url_passthrough(self, monkeypatch):
        _, p = _kling(monkeypatch)
        assert p._image_payload("https://cdn.test/a.png") == "https://cdn.test/a.png"


class TestKlingGenerate:
    def test_missing_key_raises_before_any_request(self, monkeypatch):
        kling, p = _kling(monkeypatch, KLING_API_KEY="")

        def fake(req, timeout=None):
            raise AssertionError("缺 Key 时不应该发请求")

        monkeypatch.setattr(kling.urllib.request, "urlopen", fake)
        with pytest.raises(ProviderError) as ei:
            p.generate("https://cdn.test/a.png", "p")
        assert "未配置 KLING_API_KEY" in str(ei.value)
        assert ei.value.retryable is False

    def test_success_posts_polls_downloads(self, monkeypatch, tmp_path):
        kling, p = _kling(monkeypatch)
        _freeze_time(monkeypatch, kling)
        monkeypatch.setattr(kling.integrity, "validate_video",
                            lambda path: (True, ""))
        out = tmp_path / "videos" / "shot.mp4"
        p.config["out_path"] = str(out)
        image = _image(tmp_path, "first.png")
        posted = {}
        calls = []
        download_headers = {}

        def fake(req, timeout=None):
            url = req.full_url
            calls.append((req.get_method(), url))
            if req.get_method() == "POST":
                posted.update(json.loads(req.data.decode("utf-8")))
                return _Resp({"code": 0, "data": {"id": "task-42"}})
            if "task_ids=task-42" in url:
                return _Resp({"code": 0, "data": [{
                    "status": "succeeded",
                    "outputs": [
                        {"type": "image", "url": "https://cdn.test/x.png"},
                        {"type": "video", "url": "https://cdn.test/v.mp4"},
                    ]}]})
            if url == "https://cdn.test/v.mp4":
                download_headers.update(
                    {k.lower(): v for k, v in req.header_items()})
                return _Resp(b"video-bytes")
            raise AssertionError("意外请求：" + url)

        monkeypatch.setattr(kling.urllib.request, "urlopen", fake)
        res = p.generate(image, "镜头运动")

        assert res.path == out
        assert out.read_bytes() == b"video-bytes"
        assert res.task_id == "task-42"
        assert res.pending is False
        assert res.duration == 5
        assert res.cost.amount_si > 0
        assert res.elapsed >= 0
        assert download_headers["user-agent"] == "Mozilla/5.0"
        assert posted["contents"] == [
            {"type": "prompt", "text": "镜头运动"},
            {"type": "first_frame",
             "url": "data:image/png;base64,"
                    + base64.b64encode(b"fake-png-bytes").decode("ascii")},
        ]
        assert posted["settings"] == {
            "resolution": "720p", "duration": 5, "audio": "off"}
        assert posted["options"] == {"watermark_info": {"enabled": False}}
        assert sum(1 for method, _ in calls if method == "POST") == 1

    def test_native_audio_forces_1080p_and_drops_last_frame(
            self, monkeypatch, tmp_path):
        kling, p = _kling(monkeypatch, KLING_AUDIO="native",
                          KLING_MODEL="kling-4.0")
        _freeze_time(monkeypatch, kling)
        image = _image(tmp_path, "first.png")
        last = _image(tmp_path, "last.png")
        posted = {}

        def fake(req, timeout=None):
            if req.get_method() == "POST":
                posted.update(json.loads(req.data.decode("utf-8")))
                return _Resp({"code": 0, "data": {"id": "t-1"}})
            return _Resp({"code": 0, "data": [{
                "status": "succeeded",
                "outputs": [{"type": "video",
                             "url": "https://cdn.test/v.mp4"}]}]})

        monkeypatch.setattr(kling.urllib.request, "urlopen", fake)
        res = p.generate(image, "长" * 3000, duration=8, last_frame=last)

        assert res.path is None          # 没配 out_path：只回报任务，不下载
        assert res.pending is False
        assert res.duration == 8
        assert res.task_id == "t-1"
        assert posted["settings"] == {
            "resolution": "1080p", "duration": 8, "audio": "native"}
        assert [c["type"] for c in posted["contents"]] == ["prompt", "first_frame"]
        assert len(posted["contents"][0]["text"]) == 2500

    def test_last_frame_sent_when_audio_off_and_prompt_empty(
            self, monkeypatch, tmp_path):
        kling, p = _kling(monkeypatch)
        _freeze_time(monkeypatch, kling)
        image = _image(tmp_path, "first.png")
        last = _image(tmp_path, "last.png")
        posted = {}

        def fake(req, timeout=None):
            if req.get_method() == "POST":
                posted.update(json.loads(req.data.decode("utf-8")))
                return _Resp({"code": 0, "data": {"id": "t-1"}})
            return _Resp({"code": 0, "data": [{
                "status": "succeeded",
                "outputs": [{"type": "video",
                             "url": "https://cdn.test/v.mp4"}]}]})

        monkeypatch.setattr(kling.urllib.request, "urlopen", fake)
        res = p.generate(image, "", duration=3, last_frame=last)

        assert [c["type"] for c in posted["contents"]] == [
            "first_frame", "last_frame"]
        assert posted["contents"][1]["url"].startswith("data:image/png;base64,")
        assert res.duration == 5
        assert res.path is None

    @pytest.mark.parametrize("created", [
        {"code": 0, "data": {}},
        {"code": 0, "data": {"task_id": ""}},
        {"code": 0},
    ])
    def test_missing_task_id_raises(self, monkeypatch, created):
        kling, p = _kling(monkeypatch)
        _freeze_time(monkeypatch, kling)
        monkeypatch.setattr(kling.urllib.request, "urlopen",
                            lambda req, timeout=None: _Resp(created))
        with pytest.raises(ProviderError) as ei:
            p.generate("https://cdn.test/a.png", "p")
        assert "没有返回 task id" in str(ei.value)
        assert ei.value.provider == "kling"

    @pytest.mark.parametrize(("item", "expected"), [
        ({"status": "failed", "message": "内容违规"}, "内容违规"),
        ({"status": "failed"}, "未知原因"),
    ])
    def test_failed_task_raises_with_estimate(self, monkeypatch, item, expected):
        kling, p = _kling(monkeypatch)
        _freeze_time(monkeypatch, kling)

        def fake(req, timeout=None):
            if req.get_method() == "POST":
                return _Resp({"code": 0, "data": {"id": "t"}})
            return _Resp({"code": 0, "data": [item]})

        monkeypatch.setattr(kling.urllib.request, "urlopen", fake)
        with pytest.raises(ProviderError) as ei:
            p.generate("https://cdn.test/a.png", "p")
        assert "可灵生成失败" in str(ei.value)
        assert expected in str(ei.value)
        assert ei.value.cost is not None

    def test_success_without_video_url_raises(self, monkeypatch):
        kling, p = _kling(monkeypatch)
        _freeze_time(monkeypatch, kling)

        def fake(req, timeout=None):
            if req.get_method() == "POST":
                return _Resp({"code": 0, "data": {"id": "t"}})
            return _Resp({"code": 0, "data": [{
                "status": "succeeded",
                "outputs": [{"type": "image", "url": "https://cdn.test/x.png"}],
            }]})

        monkeypatch.setattr(kling.urllib.request, "urlopen", fake)
        with pytest.raises(ProviderError) as ei:
            p.generate("https://cdn.test/a.png", "p")
        assert "没有视频地址" in str(ei.value)

    def test_polling_skips_empty_and_accepts_dict_data(self, monkeypatch):
        kling, p = _kling(monkeypatch)
        _freeze_time(monkeypatch, kling)
        polls = [
            {"code": 0, "data": []},
            {"code": 0, "data": {"status": "processing"}},
            {"code": 0, "data": {"status": "succeeded",
                                 "outputs": [{"type": "video",
                                              "url": "https://cdn.test/v.mp4"}]}},
        ]
        seen = []

        def fake(req, timeout=None):
            if req.get_method() == "POST":
                return _Resp({"code": 0, "data": {"id": "t-1"}})
            seen.append(req.full_url)
            return _Resp(polls.pop(0))

        monkeypatch.setattr(kling.urllib.request, "urlopen", fake)
        res = p.generate("https://cdn.test/a.png", "p")
        assert res.path is None
        assert res.task_id == "t-1"
        assert len(seen) == 3

    def test_timeout_exhausts_poll_budget(self, monkeypatch):
        kling, p = _kling(monkeypatch)
        _freeze_time(monkeypatch, kling)
        p.max_wait = 20

        def fake(req, timeout=None):
            if req.get_method() == "POST":
                return _Resp({"code": 0, "data": {"id": "t"}})
            return _Resp({"code": 0, "data": [{"status": "processing"}]})

        monkeypatch.setattr(kling.urllib.request, "urlopen", fake)
        with pytest.raises(ProviderError) as ei:
            p.generate("https://cdn.test/a.png", "p")
        assert "等待超时" in str(ei.value)
        assert ei.value.cost is not None

    @pytest.mark.parametrize(("billing", "expected_si", "expected_source"), [
        ([{"charge_type": "cash", "amount": "12.5", "currency": "CNY"}],
         125000, "api_return"),
        ([{"charge_type": "cash", "amount": "2", "currency": "USD"}],
         143000, "api_return"),
        ([{"charge_type": "gift", "amount": "99"}], 13500, "unit_price"),
        ([{"charge_type": "cash", "amount": "not-a-number"}],
         13500, "unit_price"),
        ([], 13500, "unit_price"),
    ])
    def test_billing_uses_api_return_or_keeps_estimate(
            self, monkeypatch, billing, expected_si, expected_source):
        kling, p = _kling(monkeypatch)
        _freeze_time(monkeypatch, kling)
        item = {"status": "succeeded",
                "outputs": [{"type": "video",
                             "url": "https://cdn.test/v.mp4"}],
                "billing": billing}

        def fake(req, timeout=None):
            if req.get_method() == "POST":
                return _Resp({"code": 0, "data": {"id": "t"}})
            return _Resp({"code": 0, "data": [item]})

        monkeypatch.setattr(kling.urllib.request, "urlopen", fake)
        res = p.generate("https://cdn.test/a.png", "p")
        assert res.path is None
        assert res.cost.amount_si == expected_si
        assert res.cost.source.value == expected_source

    def test_download_failure_raises(self, monkeypatch, tmp_path):
        kling, p = _kling(monkeypatch)
        _freeze_time(monkeypatch, kling)
        p.config["out_path"] = str(tmp_path / "v.mp4")

        def fake(req, timeout=None):
            if req.get_method() == "POST":
                return _Resp({"code": 0, "data": {"id": "t"}})
            if "task_ids" in req.full_url:
                return _Resp({"code": 0, "data": [{
                    "status": "succeeded",
                    "outputs": [{"type": "video",
                                 "url": "https://cdn.test/v.mp4"}]}]})
            raise OSError("下载断了")

        monkeypatch.setattr(kling.urllib.request, "urlopen", fake)
        with pytest.raises(ProviderError) as ei:
            p.generate("https://cdn.test/a.png", "p")
        assert "下载可灵视频失败" in str(ei.value)
        assert ei.value.provider == "kling"


# ============================================================ 即梦
def _jimeng(monkeypatch, **overrides):
    """按用例改 config 后返回 (模块, 插件实例)。"""
    from manju.plugins.video import jimeng

    values = {
        "ARK_API_KEY": "test-key",
        "JIMENG_BASE_URL": "https://jimeng.test/api/v3",
        "JIMENG_MODEL": "doubao-seedance-2-0-mini-260615",
        "JIMENG_RESOLUTION": "720p",
        "JIMENG_DURATION": 4,
        "JIMENG_AUDIO": "off",
        "JIMENG_PRICE_PER_SEC": "0.60",
    }
    values.update(overrides)
    for name, value in values.items():
        monkeypatch.setattr(config, name, value, raising=False)
    return jimeng, jimeng.JimengVideo({})


class TestJimengBasics:
    def test_defaults_and_available(self, monkeypatch):
        _, p = _jimeng(monkeypatch, ARK_API_KEY="  test-key  ",
                       JIMENG_BASE_URL="", JIMENG_MODEL="",
                       JIMENG_RESOLUTION="", JIMENG_AUDIO="")
        assert p._base() == "https://ark.cn-beijing.volces.com/api/v3"
        assert p._model() == "doubao-seedance-2-0-mini-260615"
        assert p._resolution() == "720p"
        assert p._key() == "test-key"
        assert p.available() is True
        assert p.takes_seconds_async() is True
        assert p.supports_keyframes() is True

    def test_missing_key_unavailable(self, monkeypatch):
        _, p = _jimeng(monkeypatch, ARK_API_KEY="")
        assert p.available() is False

    @pytest.mark.parametrize(("raw", "want"), [
        ("1080p", "1080p"), ("1080", "1080p"),
        ("720p", "720p"), ("", "720p"), ("4k", "720p"),
    ])
    def test_resolution_aliases(self, monkeypatch, raw, want):
        _, p = _jimeng(monkeypatch, JIMENG_RESOLUTION=raw)
        assert p._resolution() == want

    @pytest.mark.parametrize(("model", "res", "configured", "expected"), [
        ("doubao-seedance-2-0-mini-260615", "720p", "0.60", 0.26),
        ("doubao-seedance-2-0-mini-260615", "1080p", "0.60", 0.26),
        ("doubao-seedance-2-0-260615", "720p", "0.60", 0.99),
        ("doubao-seedance-2-0-260615", "1080p", "0.60", 2.48),
        ("doubao-seedance-2-5-260615", "1080p", "0.60", 3.74),
        ("my-custom-model", "720p", "0.77", 0.77),
        ("my-custom-model", "720p", "abc", 0.60),
        ("my-custom-model", "720p", "", 0.60),
    ])
    def test_price_table_and_fallback(self, monkeypatch, model, res,
                                      configured, expected):
        _, p = _jimeng(monkeypatch, JIMENG_MODEL=model,
                       JIMENG_RESOLUTION=res,
                       JIMENG_PRICE_PER_SEC=configured)
        assert p._price() == pytest.approx(expected)

    @pytest.mark.parametrize(
        ("model", "want", "configured", "expected"),
        [
            ("doubao-seedance-2-0-260615", 20, 4, 15),   # 2.0 上限 15
            ("doubao-seedance-2-0-260615", 1, 4, 4),     # 最短 4 秒
            ("doubao-seedance-2-0-mini-260615", 8, 4, 8),
            ("doubao-seedance-2-0-mini-260615", None, 10, 10),
            ("doubao-seedance-2-0-mini-260615", 0, 10, 10),
            ("doubao-seedance-2-0-mini-260615", None, 0, 4),
            ("doubao-seedance-2-5-260615", 99, 4, 30),   # 2.5 上限 30
            ("doubao-seedance-1-5-260615", 99, 4, 12),
            ("lite-i2v-260615", 99, 4, 10),
            ("my-custom-model", 99, 4, 15),
            ("doubao-seedance-2-0-mini-260615", None, 99, 15),
            ("doubao-seedance-2-0-mini-260615", "abc", 10, 10),  # 非法 want 回退配置
        ],
    )
    def test_duration_respects_model_cap(self, monkeypatch, model, want,
                                         configured, expected):
        _, p = _jimeng(monkeypatch, JIMENG_MODEL=model,
                       JIMENG_DURATION=configured)
        assert p._duration(want) == expected

    @pytest.mark.parametrize(("model", "res", "duration", "expected_si"), [
        ("doubao-seedance-2-0-mini-260615", "720p", 8, 20800),   # 0.26*8
        ("doubao-seedance-2-0-260615", "1080p", 10, 248000),     # 2.48*10
        ("doubao-seedance-2-0-mini-260615", "720p", 99, 39000),  # 夹到 15 秒
    ])
    def test_cost_estimate(self, monkeypatch, model, res, duration, expected_si):
        _, p = _jimeng(monkeypatch, JIMENG_MODEL=model, JIMENG_RESOLUTION=res)
        assert p.cost_estimate(duration) == expected_si


class TestJimengRequest:
    def test_request_posts_json_with_auth(self, monkeypatch):
        jimeng, p = _jimeng(monkeypatch)
        seen = {}

        def fake(req, timeout=None):
            seen["req"] = req
            return _Resp({"id": "t-1"})

        monkeypatch.setattr(jimeng.urllib.request, "urlopen", fake)
        assert p._request("POST", "/contents/generations/tasks",
                          {"text": "中文"}) == {"id": "t-1"}
        req = seen["req"]
        assert req.full_url == "https://jimeng.test/api/v3/contents/generations/tasks"
        headers = {k.lower(): v for k, v in req.header_items()}
        assert headers["authorization"] == "Bearer test-key"
        assert headers["content-type"] == "application/json"
        assert json.loads(req.data.decode("utf-8")) == {"text": "中文"}

    def test_model_not_open_gives_actionable_error(self, monkeypatch):
        jimeng, p = _jimeng(monkeypatch)

        def fake(req, timeout=None):
            raise _http_error(400, '{"error":{"code":"ModelNotOpen"}}')

        monkeypatch.setattr(jimeng.urllib.request, "urlopen", fake)
        with pytest.raises(ProviderError) as ei:
            p._request("POST", "/contents/generations/tasks", {})
        assert "模型没开通" in str(ei.value)
        assert ei.value.provider == "jimeng"
        assert ei.value.retryable is False

    @pytest.mark.parametrize(("code", "retryable"), [
        (429, True), (500, True), (503, True),
        (400, False), (401, False), (403, False),
    ])
    def test_http_error_maps_retryable(self, monkeypatch, code, retryable):
        jimeng, p = _jimeng(monkeypatch)

        def fake(req, timeout=None):
            raise _http_error(code, "上游错误")

        monkeypatch.setattr(jimeng.urllib.request, "urlopen", fake)
        with pytest.raises(ProviderError) as ei:
            p._request("GET", "/models")
        assert ei.value.retryable is retryable
        assert f"即梦 HTTP {code}" in str(ei.value)

    def test_network_error_becomes_provider_error(self, monkeypatch):
        jimeng, p = _jimeng(monkeypatch)

        def fake(req, timeout=None):
            raise OSError("网络不可达")

        monkeypatch.setattr(jimeng.urllib.request, "urlopen", fake)
        with pytest.raises(ProviderError) as ei:
            p._request("GET", "/models")
        assert "即梦请求失败" in str(ei.value)
        assert "网络不可达" in str(ei.value)


class TestJimengCheck:
    def test_check_without_key(self, monkeypatch):
        _, p = _jimeng(monkeypatch, ARK_API_KEY="")
        assert p.check() == (False, "ARK_API_KEY 未配置")

    def test_check_404_points_at_base_url(self, monkeypatch):
        jimeng, p = _jimeng(monkeypatch)

        def fake(req, timeout=None):
            raise _http_error(404, "not found")

        monkeypatch.setattr(jimeng.urllib.request, "urlopen", fake)
        ok, msg = p.check()
        assert ok is False
        assert "接口 404" in msg
        assert "/api/v3" in msg

    def test_check_other_error_returns_message(self, monkeypatch):
        jimeng, p = _jimeng(monkeypatch)

        def fake(req, timeout=None):
            raise _http_error(500, "服务异常")

        monkeypatch.setattr(jimeng.urllib.request, "urlopen", fake)
        ok, msg = p.check()
        assert ok is False
        assert "HTTP 500" in msg

    def test_check_ok_reports_price_and_duration(self, monkeypatch):
        jimeng, p = _jimeng(monkeypatch)

        def fake(req, timeout=None):
            if "tasks?" in req.full_url:
                return _Resp({"data": []})
            return _Resp({"data": [
                {"id": "doubao-seedance-2-0-mini-260615"}]})

        monkeypatch.setattr(jimeng.urllib.request, "urlopen", fake)
        ok, msg = p.check()
        assert ok is True
        assert "Key 可用" in msg
        assert "单价 0.26 元/秒" in msg
        assert "最短 4 秒 / 最长 15 秒" in msg

    def test_check_model_not_in_account_lists_seedance_choices(self, monkeypatch):
        jimeng, p = _jimeng(monkeypatch)

        def fake(req, timeout=None):
            if "tasks?" in req.full_url:
                return _Resp({"data": []})
            return _Resp({"data": [{"id": "doubao-seedance-2-5-260615"},
                                   {"id": "ep-other"}]})

        monkeypatch.setattr(jimeng.urllib.request, "urlopen", fake)
        ok, msg = p.check()
        assert ok is False
        assert "不在账号可用列表" in msg
        assert "doubao-seedance-2-5-260615" in msg
        assert "ep-other" not in msg

    def test_check_no_seedance_model_only_warns(self, monkeypatch):
        jimeng, p = _jimeng(monkeypatch)

        def fake(req, timeout=None):
            if "tasks?" in req.full_url:
                return _Resp({"data": []})
            return _Resp({"data": [{"id": "ep-other"}]})

        monkeypatch.setattr(jimeng.urllib.request, "urlopen", fake)
        ok, msg = p.check()
        assert ok is True
        assert "未列出任何 seedance 模型" in msg

    def test_check_survives_models_endpoint_failure(self, monkeypatch):
        jimeng, p = _jimeng(monkeypatch)

        def fake(req, timeout=None):
            if "tasks?" in req.full_url:
                return _Resp({"data": []})
            raise _http_error(500, "模型列表挂了")

        monkeypatch.setattr(jimeng.urllib.request, "urlopen", fake)
        ok, msg = p.check()
        assert ok is True
        assert "Key 可用" in msg

    def test_list_models_filters_seedance_only(self, monkeypatch):
        jimeng, p = _jimeng(monkeypatch)

        def fake(req, timeout=None):
            return _Resp({"data": [
                {"id": "doubao-seedance-2-0"}, {"id": "ep-other"},
                {"id": "Seedance-2-5"}, {"id": ""}, {},
            ]})

        monkeypatch.setattr(jimeng.urllib.request, "urlopen", fake)
        assert p.list_models() == ["doubao-seedance-2-0", "Seedance-2-5"]

    def test_list_models_returns_empty_on_error(self, monkeypatch):
        jimeng, p = _jimeng(monkeypatch)

        def fake(req, timeout=None):
            raise _http_error(500, "挂了")

        monkeypatch.setattr(jimeng.urllib.request, "urlopen", fake)
        assert p.list_models() == []


class TestJimengImageUrl:
    def test_png_becomes_data_uri(self, monkeypatch, tmp_path):
        _, p = _jimeng(monkeypatch)
        img = _image(tmp_path, "a.png", b"img-bytes")
        payload = p._image_url(img)
        prefix = "data:image/png;base64,"
        assert payload.startswith(prefix)
        assert base64.b64decode(payload[len(prefix):]) == b"img-bytes"

    def test_jpg_maps_to_jpeg(self, monkeypatch, tmp_path):
        _, p = _jimeng(monkeypatch)
        img = _image(tmp_path, "a.jpg", b"jpeg-bytes")
        assert p._image_url(img).startswith("data:image/jpeg;base64,")

    def test_missing_path_treated_as_url(self, monkeypatch):
        _, p = _jimeng(monkeypatch)
        assert p._image_url("https://cdn.test/a.png") == "https://cdn.test/a.png"


class TestJimengGenerate:
    def test_missing_key_raises_before_any_request(self, monkeypatch):
        jimeng, p = _jimeng(monkeypatch, ARK_API_KEY="")

        def fake(req, timeout=None):
            raise AssertionError("缺 Key 时不应该发请求")

        monkeypatch.setattr(jimeng.urllib.request, "urlopen", fake)
        with pytest.raises(ProviderError) as ei:
            p.generate("https://cdn.test/a.png", "p")
        assert "未配置 ARK_API_KEY" in str(ei.value)
        assert ei.value.retryable is False

    def test_success_posts_polls_downloads(self, monkeypatch, tmp_path):
        jimeng, p = _jimeng(monkeypatch)
        _freeze_time(monkeypatch, jimeng)
        monkeypatch.setattr(jimeng.integrity, "validate_video",
                            lambda path: (True, ""))
        out = tmp_path / "videos" / "shot.mp4"
        p.config["out_path"] = str(out)
        image = _image(tmp_path, "first.png")
        posted = {}

        def fake(req, timeout=None):
            url = req.full_url
            if req.get_method() == "POST":
                posted.update(json.loads(req.data.decode("utf-8")))
                return _Resp({"id": "task-9"})
            if url.endswith("/contents/generations/tasks/task-9"):
                return _Resp({"status": "succeeded",
                              "content": {"video_url": "https://cdn.test/j.mp4"}})
            if url == "https://cdn.test/j.mp4":
                return _Resp(b"jimeng-video")
            raise AssertionError("意外请求：" + url)

        monkeypatch.setattr(jimeng.urllib.request, "urlopen", fake)
        res = p.generate(image, "镜头运动", duration=8)

        assert res.path == out
        assert out.read_bytes() == b"jimeng-video"
        assert res.task_id == "task-9"
        assert res.pending is False
        assert res.duration == 8
        assert res.cost.amount_si == 20800      # 0.26 * 8 秒
        assert res.cost.detail["model"] == "doubao-seedance-2-0-mini-260615"
        assert res.cost.detail["resolution"] == "720p"
        assert posted["model"] == "doubao-seedance-2-0-mini-260615"
        assert posted["ratio"] == "adaptive"
        assert posted["duration"] == 8
        assert posted["resolution"] == "720p"
        assert posted["generate_audio"] is False
        assert posted["content"][0] == {"type": "text", "text": "镜头运动"}
        assert posted["content"][1]["type"] == "image_url"
        assert posted["content"][1]["role"] == "first_frame"
        assert posted["content"][1]["image_url"]["url"].startswith(
            "data:image/png;base64,")

    def test_native_audio_last_frame_and_prompt_truncation(
            self, monkeypatch, tmp_path):
        jimeng, p = _jimeng(monkeypatch, JIMENG_AUDIO="native",
                            JIMENG_MODEL="doubao-seedance-2-5-260615")
        _freeze_time(monkeypatch, jimeng)
        image = _image(tmp_path, "first.png")
        last = _image(tmp_path, "last.png")
        posted = {}

        def fake(req, timeout=None):
            if req.get_method() == "POST":
                posted.update(json.loads(req.data.decode("utf-8")))
                return _Resp({"id": "t-1"})
            return _Resp({"status": "succeeded",
                          "content": {"video_url": "https://cdn.test/j.mp4"}})

        monkeypatch.setattr(jimeng.urllib.request, "urlopen", fake)
        res = p.generate(image, "长" * 3000, duration=20, last_frame=last)

        assert res.path is None
        assert res.pending is False
        assert res.duration == 20
        assert res.cost.amount_si > 0
        assert posted["generate_audio"] is True
        assert [c["role"] for c in posted["content"][1:]] == [
            "first_frame", "last_frame"]
        assert posted["content"][1]["image_url"]["url"].startswith(
            "data:image/png;base64,")
        assert posted["content"][2]["image_url"]["url"].startswith(
            "data:image/png;base64,")
        assert len(posted["content"][0]["text"]) == 2500

    def test_audio_off_string_is_false(self, monkeypatch):
        jimeng, p = _jimeng(monkeypatch, JIMENG_AUDIO="off")
        _freeze_time(monkeypatch, jimeng)
        posted = {}

        def fake(req, timeout=None):
            if req.get_method() == "POST":
                posted.update(json.loads(req.data.decode("utf-8")))
                return _Resp({"id": "t-1"})
            return _Resp({"status": "succeeded",
                          "content": {"video_url": "https://cdn.test/j.mp4"}})

        monkeypatch.setattr(jimeng.urllib.request, "urlopen", fake)
        p.generate("https://cdn.test/a.png", "p")
        assert posted["generate_audio"] is False

    @pytest.mark.parametrize("created", [{}, {"id": ""}, {"id": None}])
    def test_missing_task_id_raises(self, monkeypatch, created):
        jimeng, p = _jimeng(monkeypatch)
        _freeze_time(monkeypatch, jimeng)
        monkeypatch.setattr(jimeng.urllib.request, "urlopen",
                            lambda req, timeout=None: _Resp(created))
        with pytest.raises(ProviderError) as ei:
            p.generate("https://cdn.test/a.png", "p")
        assert "没有返回任务 id" in str(ei.value)
        assert ei.value.provider == "jimeng"

    @pytest.mark.parametrize(("item", "expected"), [
        ({"status": "failed", "error": "内容风控"}, "内容风控"),
        ({"status": "expired"}, "expired"),
        ({"status": "cancelled"}, "cancelled"),
    ])
    def test_failed_statuses_raise(self, monkeypatch, item, expected):
        jimeng, p = _jimeng(monkeypatch)
        _freeze_time(monkeypatch, jimeng)

        def fake(req, timeout=None):
            if req.get_method() == "POST":
                return _Resp({"id": "t-1"})
            return _Resp(item)

        monkeypatch.setattr(jimeng.urllib.request, "urlopen", fake)
        with pytest.raises(ProviderError) as ei:
            p.generate("https://cdn.test/a.png", "p")
        assert "即梦生成失败" in str(ei.value)
        assert expected in str(ei.value)
        assert ei.value.cost is not None

    @pytest.mark.parametrize("item", [
        {"status": "succeeded", "content": {"video_url": "https://cdn.test/v.mp4"}},
        {"status": "succeeded", "content": {"url": "https://cdn.test/v.mp4"}},
        {"status": "succeeded", "content": {}, "video_url": "https://cdn.test/v.mp4"},
        {"status": "succeeded", "content": {}, "url": "https://cdn.test/v.mp4"},
        {"status": "succeeded", "content": {}, "file_url": "https://cdn.test/v.mp4"},
    ])
    def test_success_url_lookup_order(self, monkeypatch, item):
        jimeng, p = _jimeng(monkeypatch)
        _freeze_time(monkeypatch, jimeng)
        polls = [{"status": "processing"}, item]
        seen = []

        def fake(req, timeout=None):
            if req.get_method() == "POST":
                return _Resp({"id": "t-1"})
            seen.append(req.full_url)
            return _Resp(polls.pop(0))

        monkeypatch.setattr(jimeng.urllib.request, "urlopen", fake)
        res = p.generate("https://cdn.test/a.png", "p")
        assert res.path is None
        assert res.task_id == "t-1"
        assert len(seen) == 2

    def test_success_without_url_raises(self, monkeypatch):
        jimeng, p = _jimeng(monkeypatch)
        _freeze_time(monkeypatch, jimeng)

        def fake(req, timeout=None):
            if req.get_method() == "POST":
                return _Resp({"id": "t-1"})
            return _Resp({"status": "succeeded", "content": {}})

        monkeypatch.setattr(jimeng.urllib.request, "urlopen", fake)
        with pytest.raises(ProviderError) as ei:
            p.generate("https://cdn.test/a.png", "p")
        assert "没找到视频地址" in str(ei.value)

    def test_timeout_exhausts_poll_budget(self, monkeypatch):
        jimeng, p = _jimeng(monkeypatch)
        _freeze_time(monkeypatch, jimeng)
        p.max_wait = 20

        def fake(req, timeout=None):
            if req.get_method() == "POST":
                return _Resp({"id": "t-1"})
            return _Resp({"status": "processing"})

        monkeypatch.setattr(jimeng.urllib.request, "urlopen", fake)
        with pytest.raises(ProviderError) as ei:
            p.generate("https://cdn.test/a.png", "p")
        assert "等待超时" in str(ei.value)
        assert ei.value.cost is not None

    def test_download_failure_raises(self, monkeypatch, tmp_path):
        jimeng, p = _jimeng(monkeypatch)
        _freeze_time(monkeypatch, jimeng)
        p.config["out_path"] = str(tmp_path / "v.mp4")

        def fake(req, timeout=None):
            if req.get_method() == "POST":
                return _Resp({"id": "t-1"})
            if "/contents/generations/tasks/t-1" in req.full_url:
                return _Resp({"status": "succeeded",
                              "content": {"video_url": "https://cdn.test/j.mp4"}})
            raise OSError("下载断了")

        monkeypatch.setattr(jimeng.urllib.request, "urlopen", fake)
        with pytest.raises(ProviderError) as ei:
            p.generate("https://cdn.test/a.png", "p")
        assert "下载即梦视频失败" in str(ei.value)
        assert ei.value.provider == "jimeng"


# ============================================================ 云端公共骨架
class _DummyCloud(cloud.CloudVideoBase):
    """测试用最小云端实现：只验证基类骨架，不发真实请求。"""

    name = "dummy"
    env_key = "DUMMY_API_KEY"

    def __init__(self, config=None, polls=None):
        super().__init__(config)
        self.polls = list(polls or [])
        self.submitted = []
        self.polled = []

    def _submit(self, image_path, prompt, duration):
        self.submitted.append((image_path, prompt, duration))
        return "task-1"

    def _poll(self, task_id):
        self.polled.append(task_id)
        if self.polls:
            return self.polls.pop(0)
        return False, None, None


def _cloud_conf(monkeypatch, **overrides):
    values = {
        "DUMMY_API_KEY": "",
        "VIDU_API_KEY": "",
        "HAILUO_API_KEY": "",
        "HAILUO_GROUP_ID": "",
    }
    values.update(overrides)
    for name, value in values.items():
        monkeypatch.setattr(config, name, value, raising=False)


class TestCloudBase:
    def test_submit_and_poll_stubs_raise(self):
        class _Stub(cloud.CloudVideoBase):
            name = "stub"

        p = _Stub({})
        with pytest.raises(NotImplementedError):
            p._submit("a.png", "p", 3)
        with pytest.raises(NotImplementedError):
            p._poll("t")

    def test_key_available_cost_and_flag(self, monkeypatch):
        _cloud_conf(monkeypatch, DUMMY_API_KEY="")
        p = _DummyCloud({})
        assert p.available() is False
        assert p.takes_seconds_async() is True
        monkeypatch.setattr(config, "DUMMY_API_KEY", "k", raising=False)
        assert p.available() is True
        assert p._key() == "k"
        assert p.cost_estimate(3) == 12000       # 0.4 元/秒 * 3 秒
        assert p.cost_estimate() == 12000        # 默认 3 秒

    def test_generate_without_key_raises(self, monkeypatch):
        _cloud_conf(monkeypatch)
        p = _DummyCloud({})
        with pytest.raises(ProviderError) as ei:
            p.generate("a.png", "p")
        assert ei.value.retryable is False
        assert "DUMMY_API_KEY" in str(ei.value)
        assert p.submitted == []

    def test_generate_success_downloads(self, monkeypatch, tmp_path):
        _cloud_conf(monkeypatch, DUMMY_API_KEY="k")
        _freeze_time(monkeypatch, cloud)
        monkeypatch.setattr(cloud.integrity, "validate_video",
                            lambda path: (True, ""))
        p = _DummyCloud({"out_path": str(tmp_path / "v.mp4")},
                        polls=[(False, None, None),
                               (True, "https://cdn.test/v.mp4", None)])
        seen = []

        def fake(url, timeout=None):
            seen.append(getattr(url, "full_url", str(url)))
            return _Resp(b"cloud-video")

        monkeypatch.setattr(cloud.urllib.request, "urlopen", fake)
        res = p.generate("a.png", "p", duration=3)

        assert res.path == tmp_path / "v.mp4"
        assert res.path.read_bytes() == b"cloud-video"
        assert res.task_id == "task-1"
        assert res.pending is False
        assert res.duration == 3
        assert res.cost.amount_si == 12000
        assert res.cost.source.value == "unit_price"
        assert res.cost.detail["per_sec"] == 0.4
        assert p.submitted == [("a.png", "p", 3)]
        assert p.polled == ["task-1", "task-1"]
        assert seen == ["https://cdn.test/v.mp4"]

    def test_generate_without_out_skips_download_but_returns_cost_object(
            self, monkeypatch):
        """没配 out_path 时只回报任务；cost 仍必须是 Cost（回归：曾是裸 int）。"""
        _cloud_conf(monkeypatch, DUMMY_API_KEY="k")
        _freeze_time(monkeypatch, cloud)
        p = _DummyCloud({}, polls=[(True, "https://cdn.test/v.mp4", None)])

        def fake(url, timeout=None):
            raise AssertionError("没有 out_path 不应该下载")

        monkeypatch.setattr(cloud.urllib.request, "urlopen", fake)
        res = p.generate("a.png", "p", duration=3)

        assert res.path is None
        assert res.pending is False
        assert res.task_id == "task-1"
        assert isinstance(res.cost, type(cloud.Cost.zero()))
        assert res.cost.amount_si == 12000

    def test_generate_poll_error_raises_with_cost(self, monkeypatch):
        _cloud_conf(monkeypatch, DUMMY_API_KEY="k")
        _freeze_time(monkeypatch, cloud)
        p = _DummyCloud({}, polls=[(False, None, "审核不通过")])
        with pytest.raises(ProviderError) as ei:
            p.generate("a.png", "p", duration=3)
        assert "dummy 生成失败：审核不通过" in str(ei.value)
        assert ei.value.provider == "dummy"
        assert ei.value.cost is not None

    def test_generate_timeout(self, monkeypatch):
        _cloud_conf(monkeypatch, DUMMY_API_KEY="k")
        monkeypatch.setattr(cloud, "time", _Clock(1.0))
        p = _DummyCloud({})
        p.max_wait = 20
        with pytest.raises(ProviderError) as ei:
            p.generate("a.png", "p", duration=3)
        assert "等待超时" in str(ei.value)
        assert ei.value.cost is not None
        assert len(p.polled) >= 1

    def test_download_success_and_failure(self, monkeypatch, tmp_path):
        _cloud_conf(monkeypatch)
        monkeypatch.setattr(cloud.integrity, "validate_video",
                            lambda path: (True, ""))
        p = _DummyCloud({})
        out = tmp_path / "d.mp4"
        monkeypatch.setattr(cloud.urllib.request, "urlopen",
                            lambda url, timeout=None: _Resp(b"media-bytes"))
        assert p._download("https://cdn.test/v.mp4", out) == out
        assert out.read_bytes() == b"media-bytes"

        def fake(url, timeout=None):
            raise OSError("下载断了")

        monkeypatch.setattr(cloud.urllib.request, "urlopen", fake)
        with pytest.raises(ProviderError) as ei:
            p._download("https://cdn.test/v.mp4", tmp_path / "d2.mp4")
        assert "下载视频失败" in str(ei.value)
        assert ei.value.provider == "dummy"

    def test_post_and_get_serialize_and_forward_headers(self, monkeypatch):
        _cloud_conf(monkeypatch)
        p = _DummyCloud({})
        seen = []

        def fake(req, timeout=None):
            seen.append((req, timeout))
            return _Resp({"ok": True})

        monkeypatch.setattr(cloud.urllib.request, "urlopen", fake)
        assert p._post("https://x.test/api", {"text": "中文"},
                       headers={"Authorization": "Bearer k"}, timeout=7) == {
            "ok": True}
        req, timeout = seen[-1]
        assert req.full_url == "https://x.test/api"
        assert req.get_method() == "POST"
        assert timeout == 7
        headers = {k.lower(): v for k, v in req.header_items()}
        assert headers["authorization"] == "Bearer k"
        assert headers["content-type"] == "application/json"
        assert json.loads(req.data.decode("utf-8")) == {"text": "中文"}

        assert p._get("https://x.test/api?q=1",
                      headers={"X-Test": "1"}, timeout=8) == {"ok": True}
        req, timeout = seen[-1]
        assert req.full_url == "https://x.test/api?q=1"
        assert req.get_method() == "GET"
        assert timeout == 8
        assert {k.lower(): v for k, v in req.header_items()}["x-test"] == "1"

    @pytest.mark.parametrize(("code", "verb"), [(500, "post"), (404, "get")])
    def test_post_and_get_http_errors(self, monkeypatch, code, verb):
        _cloud_conf(monkeypatch)
        p = _DummyCloud({})

        def fake(req, timeout=None):
            raise _http_error(code, "上游错误")

        monkeypatch.setattr(cloud.urllib.request, "urlopen", fake)
        with pytest.raises(ProviderError) as ei:
            if verb == "post":
                p._post("https://x.test/api", {})
            else:
                p._get("https://x.test/api")
        assert f"dummy HTTP {code}" in str(ei.value)
        assert "上游错误" in str(ei.value)

    @pytest.mark.parametrize("verb", ["post", "get"])
    def test_post_and_get_network_errors(self, monkeypatch, verb):
        _cloud_conf(monkeypatch)
        p = _DummyCloud({})

        def fake(req, timeout=None):
            raise OSError("网络不可达")

        monkeypatch.setattr(cloud.urllib.request, "urlopen", fake)
        with pytest.raises(ProviderError) as ei:
            if verb == "post":
                p._post("https://x.test/api", {})
            else:
                p._get("https://x.test/api")
        assert "请求失败" in str(ei.value)
        assert "网络不可达" in str(ei.value)

    def test_image_b64_reads_file(self, monkeypatch, tmp_path):
        _cloud_conf(monkeypatch)
        p = _DummyCloud({})
        img = _image(tmp_path, "a.png", b"b64-bytes")
        assert p._image_b64(img) == base64.b64encode(b"b64-bytes").decode("ascii")


# ============================================================ Vidu / 海螺
class TestVidu:
    def test_headers_use_token_scheme(self, monkeypatch):
        _cloud_conf(monkeypatch, VIDU_API_KEY="vk")
        p = cloud.ViduVideo({})
        assert p.available() is True
        assert p._headers() == {"Authorization": "Token vk"}

    @pytest.mark.parametrize(("duration", "want"), [
        (1, 4), (3, 4), (6, 6), (99, 8),
    ])
    def test_submit_clamps_duration_and_encodes_image(
            self, monkeypatch, tmp_path, duration, want):
        _cloud_conf(monkeypatch, VIDU_API_KEY="vk")
        p = cloud.ViduVideo({})
        image = _image(tmp_path, "a.png", b"vidu-image")
        seen = {}

        def fake(req, timeout=None):
            seen["req"] = req
            return _Resp({"task_id": "v-1"})

        monkeypatch.setattr(cloud.urllib.request, "urlopen", fake)
        assert p._submit(image, None, duration) == "v-1"
        req = seen["req"]
        body = json.loads(req.data.decode("utf-8"))
        assert req.full_url == "https://api.vidu.cn/ent/v2/img2video"
        assert body["model"] == "vidu2.0"
        assert body["prompt"] == ""
        assert body["duration"] == want
        assert body["resolution"] == "720p"
        assert body["images"] == [
            "data:image/png;base64,"
            + base64.b64encode(b"vidu-image").decode("ascii")]
        headers = {k.lower(): v for k, v in req.header_items()}
        assert headers["authorization"] == "Token vk"

    @pytest.mark.parametrize(("response", "expected"), [
        ({"id": "v-2"}, "v-2"),
        ({}, ""),
    ])
    def test_submit_task_id_fallbacks(self, monkeypatch, tmp_path,
                                      response, expected):
        _cloud_conf(monkeypatch, VIDU_API_KEY="vk")
        p = cloud.ViduVideo({})
        image = _image(tmp_path, "a.png")
        monkeypatch.setattr(cloud.urllib.request, "urlopen",
                            lambda req, timeout=None: _Resp(response))
        assert p._submit(image, "p", 5) == expected

    def test_poll_success_returns_url(self, monkeypatch):
        _cloud_conf(monkeypatch, VIDU_API_KEY="vk")
        p = cloud.ViduVideo({})
        seen = []

        def fake(req, timeout=None):
            seen.append(req)
            return _Resp({"state": "success",
                          "creations": [{"url": "https://cdn.test/v.mp4"}]})

        monkeypatch.setattr(cloud.urllib.request, "urlopen", fake)
        assert p._poll("v-1") == (True, "https://cdn.test/v.mp4", None)
        req = seen[0]
        assert req.full_url == "https://api.vidu.cn/ent/v2/tasks/v-1"
        assert {k.lower(): v for k, v in req.header_items()}["authorization"] \
            == "Token vk"

    @pytest.mark.parametrize(("response", "expected"), [
        ({"state": "success", "creations": []}, "没有视频地址"),
        ({"state": "success", "creations": [{}]}, "没有视频地址"),
        ({"state": "failed", "err_code": "E-1"}, "E-1"),
        ({"state": "failed"}, "失败"),
        ({"state": "processing"}, None),
        ({"state": "queued"}, None),
        ({}, None),
    ])
    def test_poll_states(self, monkeypatch, response, expected):
        _cloud_conf(monkeypatch, VIDU_API_KEY="vk")
        p = cloud.ViduVideo({})
        monkeypatch.setattr(cloud.urllib.request, "urlopen",
                            lambda req, timeout=None: _Resp(response))
        done, url, err = p._poll("v-1")
        assert (done, url, err) == (False, None, expected)

    def test_full_generate_end_to_end(self, monkeypatch, tmp_path):
        _cloud_conf(monkeypatch, VIDU_API_KEY="vk")
        monkeypatch.setattr(cloud, "time", _Clock(1.0))
        monkeypatch.setattr(cloud.integrity, "validate_video",
                            lambda path: (True, ""))
        p = cloud.ViduVideo({"out_path": str(tmp_path / "v.mp4")})
        image = _image(tmp_path, "a.png", b"vidu-image")
        posted = {}

        def fake(req, timeout=None):
            url = getattr(req, "full_url", str(req))
            if url.endswith("/ent/v2/img2video"):
                posted.update(json.loads(req.data.decode("utf-8")))
                return _Resp({"task_id": "v-1"})
            if url.endswith("/ent/v2/tasks/v-1"):
                return _Resp({"state": "success",
                              "creations": [{"url": "https://cdn.test/v.mp4"}]})
            if url == "https://cdn.test/v.mp4":
                return _Resp(b"vidu-video")
            raise AssertionError("意外请求：" + url)

        monkeypatch.setattr(cloud.urllib.request, "urlopen", fake)
        res = p.generate(image, "动作", duration=3)

        assert res.path == tmp_path / "v.mp4"
        assert res.path.read_bytes() == b"vidu-video"
        assert res.task_id == "v-1"
        assert res.duration == 3
        assert res.cost.amount_si == 12000
        assert posted["duration"] == 4        # 入参 3 秒被抬到 Vidu 下限 4 秒
        assert posted["prompt"] == "动作"


class TestHailuo:
    def test_available_requires_key_and_group(self, monkeypatch):
        _cloud_conf(monkeypatch, HAILUO_API_KEY="hk", HAILUO_GROUP_ID="")
        assert cloud.HailuoVideo({}).available() is False
        monkeypatch.setattr(config, "HAILUO_GROUP_ID", "grp", raising=False)
        assert cloud.HailuoVideo({}).available() is True
        monkeypatch.setattr(config, "HAILUO_API_KEY", "", raising=False)
        assert cloud.HailuoVideo({}).available() is False

    def test_submit_uses_group_id_and_bearer(self, monkeypatch, tmp_path):
        _cloud_conf(monkeypatch, HAILUO_API_KEY="hk", HAILUO_GROUP_ID="grp")
        p = cloud.HailuoVideo({})
        image = _image(tmp_path, "a.png", b"hailuo-image")
        seen = {}

        def fake(req, timeout=None):
            seen["req"] = req
            return _Resp({"task_id": "h-1"})

        monkeypatch.setattr(cloud.urllib.request, "urlopen", fake)
        assert p._submit(image, None, 5) == "h-1"
        req = seen["req"]
        assert req.full_url == (
            "https://api.minimax.chat/v1/video_generation?GroupId=grp")
        headers = {k.lower(): v for k, v in req.header_items()}
        assert headers["authorization"] == "Bearer hk"
        body = json.loads(req.data.decode("utf-8"))
        assert body["model"] == "video-01"
        assert body["prompt"] == ""
        assert body["first_frame_image"].startswith("data:image/png;base64,")
        assert base64.b64decode(body["first_frame_image"].split(",", 1)[1]) \
            == b"hailuo-image"

    def test_submit_missing_task_id_returns_empty(self, monkeypatch, tmp_path):
        _cloud_conf(monkeypatch, HAILUO_API_KEY="hk", HAILUO_GROUP_ID="grp")
        p = cloud.HailuoVideo({})
        image = _image(tmp_path, "a.png")
        monkeypatch.setattr(cloud.urllib.request, "urlopen",
                            lambda req, timeout=None: _Resp({}))
        assert p._submit(image, "p", 5) == ""

    def test_poll_success_fetches_file_download_url(self, monkeypatch):
        _cloud_conf(monkeypatch, HAILUO_API_KEY="hk", HAILUO_GROUP_ID="grp")
        p = cloud.HailuoVideo({})
        seen = []

        def fake(req, timeout=None):
            seen.append(req.full_url)
            if "query/video_generation" in req.full_url:
                return _Resp({"status": "Success", "file_id": "f-1"})
            return _Resp({"file": {"download_url": "https://cdn.test/h.mp4"}})

        monkeypatch.setattr(cloud.urllib.request, "urlopen", fake)
        done, url, err = p._poll("h-1")
        assert (done, url, err) == (True, "https://cdn.test/h.mp4", None)
        assert seen[0] == (
            "https://api.minimax.chat/v1/query/video_generation?task_id=h-1")
        assert seen[1] == (
            "https://api.minimax.chat/v1/files/retrieve"
            "?GroupId=grp&file_id=f-1")

    def test_poll_success_without_file_id_errors(self, monkeypatch):
        _cloud_conf(monkeypatch, HAILUO_API_KEY="hk", HAILUO_GROUP_ID="grp")
        p = cloud.HailuoVideo({})
        monkeypatch.setattr(cloud.urllib.request, "urlopen",
                            lambda req, timeout=None: _Resp(
                                {"status": "Success"}))
        assert p._poll("h-1") == (False, None, "没有 file_id")

    def test_poll_success_without_download_url_errors(self, monkeypatch):
        _cloud_conf(monkeypatch, HAILUO_API_KEY="hk", HAILUO_GROUP_ID="grp")
        p = cloud.HailuoVideo({})
        calls = []

        def fake(req, timeout=None):
            calls.append(req.full_url)
            if len(calls) == 1:
                return _Resp({"status": "Success", "file_id": "f-1"})
            return _Resp({"file": {}})

        monkeypatch.setattr(cloud.urllib.request, "urlopen", fake)
        assert p._poll("h-1") == (False, None, "没有下载地址")

    @pytest.mark.parametrize(("response", "expected"), [
        ({"status": "Fail"}, "生成失败"),
        ({"status": "Processing"}, None),
        ({}, None),
    ])
    def test_poll_other_states(self, monkeypatch, response, expected):
        _cloud_conf(monkeypatch, HAILUO_API_KEY="hk", HAILUO_GROUP_ID="grp")
        p = cloud.HailuoVideo({})
        monkeypatch.setattr(cloud.urllib.request, "urlopen",
                            lambda req, timeout=None: _Resp(response))
        assert p._poll("h-1") == (False, None, expected)


# ============================================================ null / manual
class TestNullVideo:
    def test_is_declared_zero_cost_degrade(self):
        from manju.plugins.video.null import NullVideo

        p = NullVideo({})
        assert p.available() is True
        assert p.cost_estimate() == 0
        res = p.generate("img.png", "prompt", duration=4.5)
        assert res.path is None
        assert res.pending is False
        assert res.task_id == ""
        assert res.duration == 4.5
        assert res.cost.amount_si == 0
        assert res.elapsed == 0.0


class TestManualVideo:
    def _bound(self, tmp_path, **kwargs):
        from manju.plugins.video.null import ManualVideo

        chapter = tmp_path / "chapter_001"
        videos = chapter / "manual" / "videos_ok"
        videos.mkdir(parents=True)
        p = ManualVideo({})
        p.bind(videos, **kwargs)
        return p, chapter, videos

    def test_available_requires_bind(self, tmp_path):
        from manju.plugins.video.null import ManualVideo

        p = ManualVideo({})
        assert p.available() is False
        p.bind(tmp_path / "videos_ok")
        assert p.available() is True

    def test_bind_derives_todo_path_beside_manual(self, tmp_path):
        p, chapter, videos = self._bound(tmp_path)
        assert p.videos_dir == videos
        assert p.todo_path == chapter / "manual_todo" / "videos.json"

    def test_todo_file_prefers_mp4_then_mov(self, tmp_path):
        p, _chapter, videos = self._bound(tmp_path)
        (videos / "shot_01.mp4").write_bytes(b"mp4")
        (videos / "shot_01.mov").write_bytes(b"mov")
        (videos / "shot_02.mov").write_bytes(b"mov")
        assert p._todo_file(1) == videos / "shot_01.mp4"
        assert p._todo_file(2) == videos / "shot_02.mov"
        assert p._todo_file(3) is None

    def test_todo_file_without_todo_path_returns_none(self, tmp_path):
        from manju.plugins.video.null import ManualVideo

        p = ManualVideo({})
        p.videos_dir = tmp_path
        p.todo_path = None
        (tmp_path / "shot_01.mp4").write_bytes(b"mp4")
        assert p._todo_file(1) is None

    def test_adopt_with_out_copies_manual_video(self, tmp_path):
        p, _chapter, videos = self._bound(tmp_path)
        hit = videos / "shot_03.mp4"
        hit.write_bytes(b"manual-video")
        out = tmp_path / "videos" / "shot_03.mp4"
        p.config.update({"shot_index": 3, "out_path": str(out)})

        res = p.generate("img.png", "动作", duration=6)

        assert res.path == out
        assert out.read_bytes() == b"manual-video"
        assert hit.exists()
        assert res.pending is False
        assert res.duration == 6
        assert res.cost.amount_si == 0

    def test_adopt_without_out_path_returns_hit(self, tmp_path):
        """回归：旧代码无 out_path 时 Path(None) 直接 TypeError。"""
        p, _chapter, videos = self._bound(tmp_path)
        hit = videos / "shot_03.mp4"
        hit.write_bytes(b"manual-video")
        p.config.update({"shot_index": 3})

        res = p.generate("img.png", "动作", duration=6)

        assert res.path == hit
        assert res.pending is False
        assert res.duration == 6

    def test_missing_video_records_todo_and_stays_pending(self, tmp_path):
        p, chapter, _videos = self._bound(tmp_path)
        out = tmp_path / "videos" / "shot_05.mp4"
        p.config.update({"shot_index": 5, "out_path": str(out)})

        res = p.generate("images/shot_05.png", "动作", duration=3.5)

        assert res.path is None
        assert res.pending is True
        assert res.task_id == ""
        assert res.duration == 3.5
        todo = json.loads((chapter / "manual_todo" / "videos.json")
                          .read_text(encoding="utf-8"))
        assert len(todo) == 1
        assert todo[0]["shot"] == 5
        assert todo[0]["prompt"] == "动作"
        assert todo[0]["image"] == "images/shot_05.png"
        assert todo[0]["duration"] == 3.5
        assert todo[0]["out_path"] == str(out)
        assert todo[0]["created_at"]

    def test_todo_uses_empty_strings_for_missing_image_and_out(self, tmp_path):
        p, chapter, _videos = self._bound(tmp_path)
        p.config.update({"shot_index": None})

        res = p.generate(None, "动作", duration=3)

        assert res.pending is True
        todo = json.loads((chapter / "manual_todo" / "videos.json")
                          .read_text(encoding="utf-8"))
        assert todo[0]["image"] == ""
        assert todo[0]["out_path"] == ""
        assert todo[0]["shot"] is None

    def test_todo_appends_to_existing_list(self, tmp_path):
        p, chapter, _videos = self._bound(tmp_path)
        todo_path = chapter / "manual_todo" / "videos.json"
        todo_path.parent.mkdir(parents=True)
        todo_path.write_text(json.dumps([{"shot": 0}]), encoding="utf-8")
        p.config.update({"shot_index": 1})

        p.generate("a.png", "p")
        p.generate("b.png", "p")

        todo = json.loads(todo_path.read_text(encoding="utf-8"))
        assert len(todo) == 3
        assert todo[0] == {"shot": 0}

    @pytest.mark.parametrize("bad", ["{broken", json.dumps({"not": "a list"})])
    def test_todo_recovers_from_bad_file(self, tmp_path, bad):
        p, chapter, _videos = self._bound(tmp_path)
        todo_path = chapter / "manual_todo" / "videos.json"
        todo_path.parent.mkdir(parents=True)
        todo_path.write_text(bad, encoding="utf-8")
        p.config.update({"shot_index": 1})

        p.generate("a.png", "p")

        todo = json.loads(todo_path.read_text(encoding="utf-8"))
        assert len(todo) == 1
        assert todo[0]["shot"] == 1

    def test_fallback_is_used_after_recording_todo(self, tmp_path):
        calls = []
        sentinel = VideoResult(path=None, pending=False)

        class _Fallback:
            def generate(self, image, prompt, duration,
                         first_frame=None, last_frame=None):
                calls.append((image, prompt, duration, first_frame, last_frame))
                return sentinel

        p, chapter, _videos = self._bound(tmp_path, fallback=_Fallback())
        p.config.update({"shot_index": 2, "out_path": str(tmp_path / "o.mp4")})

        res = p.generate("img.png", "p", duration=7,
                         first_frame="f", last_frame="l")

        assert res is sentinel
        assert calls == [("img.png", "p", 7, "f", "l")]
        assert (chapter / "manual_todo" / "videos.json").exists()

    def test_append_todo_without_path_is_noop(self):
        from manju.plugins.video.null import ManualVideo

        p = ManualVideo({})
        p.todo_path = None
        assert p._append_todo({"shot": 1}) is None

    def test_query_reports_finished(self):
        from manju.plugins.video.null import ManualVideo

        res = ManualVideo({}).query("anything")
        assert res.pending is False
        assert res.path is None


# ============================================================ Blender 占位
class TestBlender:
    def test_available_depends_on_existing_exe(self, monkeypatch, tmp_path):
        from manju.plugins.video import blender

        monkeypatch.setattr(config, "BLENDER_EXE", "", raising=False)
        assert blender.BlenderRender({}).available() is False
        monkeypatch.setattr(config, "BLENDER_EXE", str(tmp_path / "nope.exe"),
                            raising=False)
        assert blender.BlenderRender({}).available() is False
        exe = tmp_path / "blender.exe"
        exe.write_bytes(b"")
        monkeypatch.setattr(config, "BLENDER_EXE", str(exe), raising=False)
        assert blender.BlenderRender({}).available() is True

    def test_cost_and_flags(self):
        from manju.plugins.video import blender

        p = blender.BlenderRender({})
        assert p.cost_estimate(99) == 200          # 0.02 元 = 200 丝
        assert p.takes_seconds_async() is True
        assert p.supports_keyframes() is True

    def test_generate_is_explicitly_unimplemented(self, monkeypatch):
        from manju.plugins.video import blender

        monkeypatch.setattr(config, "BLENDER_EXE", "", raising=False)
        with pytest.raises(ProviderError) as ei:
            blender.BlenderRender({}).generate("img.png", "prompt")
        assert "还没实现" in str(ei.value)
        assert ei.value.provider == "blender"
        assert ei.value.retryable is False

    def test_render_requires_existing_exe(self, monkeypatch, tmp_path):
        from manju.plugins.video import blender

        monkeypatch.setattr(config, "BLENDER_EXE", "", raising=False)
        with pytest.raises(ProviderError) as ei:
            blender.BlenderRender._render(tmp_path / "s.blend",
                                          tmp_path / "frames")
        assert "BLENDER_EXE" in str(ei.value)
        assert ei.value.retryable is False

    def test_render_builds_command_and_sorts_frames(self, monkeypatch, tmp_path):
        from manju.plugins.video import blender

        exe = tmp_path / "blender.exe"
        exe.write_bytes(b"")
        monkeypatch.setattr(config, "BLENDER_EXE", str(exe), raising=False)
        blend = tmp_path / "scene.blend"
        blend.write_bytes(b"blend")
        out_dir = tmp_path / "frames"
        calls = {}

        def fake_run(cmd, **kwargs):
            calls["cmd"] = cmd
            calls["kwargs"] = kwargs
            calls["out_dir_existed"] = out_dir.is_dir()
            (out_dir / "f_0002.png").write_bytes(b"2")
            (out_dir / "f_0001.png").write_bytes(b"1")
            (out_dir / "other.txt").write_bytes(b"x")
            return SimpleNamespace(returncode=0, stderr="")

        monkeypatch.setattr(blender.subprocess, "run", fake_run)
        frames = blender.BlenderRender._render(
            blend, out_dir, frame_start=3, frame_end=8, timeout=5)

        assert [f.name for f in frames] == ["f_0001.png", "f_0002.png"]
        assert calls["out_dir_existed"] is True    # 渲染前先建目录
        cmd = calls["cmd"]
        assert cmd[0] == str(exe)
        assert "-b" in cmd
        assert str(blend) in cmd
        assert str(out_dir / "f_####") in cmd
        assert cmd[cmd.index("-s") + 1] == "3"
        assert cmd[cmd.index("-e") + 1] == "8"
        assert calls["kwargs"]["timeout"] == 5
        assert calls["kwargs"]["capture_output"] is True
        assert calls["kwargs"]["text"] is True

    def test_render_failure_reports_stderr_tail(self, monkeypatch, tmp_path):
        from manju.plugins.video import blender

        exe = tmp_path / "blender.exe"
        exe.write_bytes(b"")
        monkeypatch.setattr(config, "BLENDER_EXE", str(exe), raising=False)
        monkeypatch.setattr(
            blender.subprocess, "run",
            lambda cmd, **kwargs: SimpleNamespace(
                returncode=1, stderr="渲染崩了" + "x" * 500))
        with pytest.raises(ProviderError) as ei:
            blender.BlenderRender._render(tmp_path / "scene.blend",
                                          tmp_path / "frames")
        assert "Blender 渲染失败" in str(ei.value)
        assert ei.value.provider == "blender"
        assert str(ei.value).endswith("x" * 300)
