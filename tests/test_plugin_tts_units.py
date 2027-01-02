# -*- coding: utf-8 -*-
"""TTS 插件离线单元测试：火山方舟 SSE（ark）、火山引擎一次性接口（volc）、edge-tts。

为什么全部 mock 外部依赖：
    TTS 的测试重点在「请求体/鉴权头拼得对、SSE 解析得对、错误分得清、音频落盘」。
    HTTP 一律假响应，音频完整性校验、时长探测、edge_tts 调用都换成桩，
    只写 tmp_path，不联网、不依赖本机 ffprobe。
"""
import base64
import io
import json
import shutil
import subprocess
import sys
import types
import urllib.error
from types import SimpleNamespace

import pytest

from manju import config
from manju.plugins.base import ProviderError


# ============================================================ 公共替身
class _Resp:
    """最小假响应：支持 with 语句与一次性 read。"""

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


def _sse(*chunks):
    """按火山 v3 协议拼一段 SSE：每行 data: {"code":0,"data":"<base64>"}。"""
    lines = []
    for chunk in chunks:
        lines.append("data: " + json.dumps(
            {"code": 0, "data": base64.b64encode(chunk).decode("ascii")},
            ensure_ascii=False))
    lines.append("data: [DONE]")
    return ("\n".join(lines) + "\n").encode("utf-8")


# ============================================================ 火山方舟 ark
def _ark(monkeypatch, **overrides):
    """按用例改 config 后返回 (模块, 插件实例)。"""
    from manju.plugins.tts import ark

    values = {
        "VOLC_TTS_TOKEN": "test-token",
        "VOLC_TTS_API_KEY": "",
        "VOLC_TTS_ENDPOINT": "",
        "VOLC_TTS_VOICE": "",
    }
    values.update(overrides)
    for name, value in values.items():
        monkeypatch.setattr(config, name, value, raising=False)
    return ark, ark.ArkTTS({})


def _ark_run(monkeypatch, tmp_path, *, rate=None, voice=None, cfg=None):
    """跑一次成功的 synthesize，返回 (payload, 音频参数字典, 结果)。"""
    ark, p = _ark(monkeypatch)
    p.config.update(cfg or {})
    p.config["out_path"] = str(tmp_path / "a.mp3")
    seen = {}

    def fake(req, timeout=None):
        seen["body"] = json.loads(req.data.decode("utf-8"))
        return _Resp(_sse(b"mp3-bytes"))

    monkeypatch.setattr(ark.urllib.request, "urlopen", fake)
    monkeypatch.setattr(ark, "_probe_duration", lambda path: 1.0)
    monkeypatch.setattr(ark.integrity, "validate_audio",
                        lambda path, **kw: (True, ""))
    res = p.synthesize("测试文本", voice, rate=rate)
    return seen["body"], seen["body"]["req_params"]["audio_params"], res


class TestArkBasics:
    def test_key_priority_token_then_api_key_then_config(self, monkeypatch):
        from manju.plugins.tts import ark

        for name, value in {
            "VOLC_TTS_TOKEN": "tok", "VOLC_TTS_API_KEY": "api",
            "VOLC_TTS_ENDPOINT": "", "VOLC_TTS_VOICE": "",
        }.items():
            monkeypatch.setattr(config, name, value, raising=False)
        assert ark.ArkTTS({"api_key": "cfg"})._key() == "tok"

        monkeypatch.setattr(config, "VOLC_TTS_TOKEN", "", raising=False)
        assert ark.ArkTTS({"api_key": "cfg"})._key() == "api"

        monkeypatch.setattr(config, "VOLC_TTS_API_KEY", "", raising=False)
        assert ark.ArkTTS({"api_key": "cfg"})._key() == "cfg"
        assert ark.ArkTTS({})._key() == ""

    def test_available_tracks_key(self, monkeypatch):
        _, p = _ark(monkeypatch)
        assert p.available() is True
        monkeypatch.setattr(config, "VOLC_TTS_TOKEN", "", raising=False)
        assert p.available() is False

    def test_cost_estimate_and_voices(self, monkeypatch):
        _, p = _ark(monkeypatch)
        assert p.cost_estimate() == 90          # 0.009 元
        voices = p.voices()
        assert len(voices) >= 7
        assert any(uid.endswith("_uranus_bigtts") for uid, _ in voices)

    def test_endpoint_default_and_custom(self, monkeypatch):
        _, p = _ark(monkeypatch)
        assert p._endpoint() == (
            "https://openspeech.bytedance.com/api/v3/tts/unidirectional")
        monkeypatch.setattr(config, "VOLC_TTS_ENDPOINT",
                            "https://speech.test/api/", raising=False)
        assert p._endpoint() == "https://speech.test/api"

    @pytest.mark.parametrize(("speaker", "resource"), [
        ("zh_female_gaolengyujie_uranus_bigtts", "seed-tts-2.0"),
        ("zh_female_shuangkuaisisi_moon_bigtts", "seed-tts-1.0"),
        ("zh_female_cancan_mars_bigtts", "seed-tts-1.0"),
        ("unknown-voice", "seed-tts-2.0"),
    ])
    def test_resource_for(self, monkeypatch, speaker, resource):
        _, p = _ark(monkeypatch)
        assert p._resource_for(speaker) == resource

    @pytest.mark.parametrize(("voice", "expected"), [
        ("zh_female_gaolengyujie_uranus_bigtts",
         "zh_female_gaolengyujie_uranus_bigtts"),
        ("custom_bigtts", "custom_bigtts"),
        ("zh-CN-YunxiNeural", "zh_male_yangguangqingnian_uranus_bigtts"),
        ("zh-CN-XiaoxiaoNeural", "zh_female_shuangkuaisisi_uranus_bigtts"),
        ("zh-CN-UnknownNeural", "zh_female_gaolengyujie_uranus_bigtts"),
    ])
    def test_voice_resolution(self, monkeypatch, voice, expected):
        _, p = _ark(monkeypatch)
        assert p._voice(voice) == expected

    def test_voice_defaults_from_config_chain(self, monkeypatch):
        _, p = _ark(monkeypatch)
        assert p._voice(None) == "zh_female_gaolengyujie_uranus_bigtts"
        monkeypatch.setattr(config, "VOLC_TTS_VOICE", "env-voice", raising=False)
        assert p._voice(None) == "env-voice"
        p.config["voice"] = "cfg-voice"
        assert p._voice(None) == "cfg-voice"
        # 未知的 zh-CN 音色不回落到配置，而是默认音色
        assert p._voice("zh-CN-NopeNeural") == (
            "zh_female_gaolengyujie_uranus_bigtts")


class TestArkSynthesize:
    def test_success_writes_audio_and_bills_chars(self, monkeypatch, tmp_path):
        ark, p = _ark(monkeypatch)
        out = tmp_path / "audio" / "line.mp3"
        p.config["out_path"] = str(out)
        seen = {}
        text = "你好" * 10          # 20 字 → 4.5 元/万字符 = 0.009 元

        def fake(req, timeout=None):
            seen["req"] = req
            seen["timeout"] = timeout
            return _Resp(_sse(b"mp3-part-1", b"mp3-part-2"))

        monkeypatch.setattr(ark.urllib.request, "urlopen", fake)
        monkeypatch.setattr(ark, "_probe_duration", lambda path: 1.5)
        monkeypatch.setattr(ark.integrity, "validate_audio",
                            lambda path, **kw: (True, ""))
        res = p.synthesize(text, "zh_female_gaolengyujie_uranus_bigtts",
                           rate=1.25)

        assert res.path == out
        assert out.read_bytes() == b"mp3-part-1mp3-part-2"
        assert res.duration == 1.5
        assert res.cost.amount_si == 90
        req = seen["req"]
        assert req.full_url == ark.ArkTTS.DEFAULT_ENDPOINT
        assert req.get_method() == "POST"
        assert seen["timeout"] == 120
        headers = {k.lower(): v for k, v in req.header_items()}
        assert headers["x-api-key"] == "test-token"
        assert headers["x-api-resource-id"] == "seed-tts-2.0"
        assert headers["x-api-request-id"]
        assert headers["content-type"] == "application/json"
        body = json.loads(req.data.decode("utf-8"))
        assert body["user"] == {"uid": "manju"}
        assert body["req_params"]["text"] == text
        assert body["req_params"]["speaker"] == (
            "zh_female_gaolengyujie_uranus_bigtts")
        assert body["req_params"]["audio_params"] == {
            "format": "mp3", "sample_rate": 24000, "speech_rate": 25}

    def test_edge_voice_maps_to_doubao_and_1_0_resource(self, monkeypatch,
                                                        tmp_path):
        body, _params, _res = _ark_run(
            monkeypatch, tmp_path, voice="zh-CN-YunxiNeural",
            cfg={"out_path": str(tmp_path / "a.mp3")})
        assert body["req_params"]["speaker"] == (
            "zh_male_yangguangqingnian_uranus_bigtts")

    def test_1_0_voice_selects_seed_tts_1_0(self, monkeypatch, tmp_path):
        ark, p = _ark(monkeypatch)
        p.config["out_path"] = str(tmp_path / "a.mp3")
        seen = {}

        def fake(req, timeout=None):
            seen["req"] = req
            return _Resp(_sse(b"mp3"))

        monkeypatch.setattr(ark.urllib.request, "urlopen", fake)
        monkeypatch.setattr(ark, "_probe_duration", lambda path: 1.0)
        monkeypatch.setattr(ark.integrity, "validate_audio",
                            lambda path, **kw: (True, ""))
        p.synthesize("测试", "zh_female_shuangkuaisisi_moon_bigtts")
        headers = {k.lower(): v for k, v in seen["req"].header_items()}
        assert headers["x-api-resource-id"] == "seed-tts-1.0"

    @pytest.mark.parametrize(("rate", "cfg", "speech_rate", "emotion"), [
        (1.25, None, 25, None),
        (0.5, None, -50, None),
        (2.0, None, 100, None),
        (3.0, None, 100, None),          # 上限夹到 100
        (0.1, None, -50, None),          # 下限夹到 -50
        ("happy", None, None, "happy"),  # 字符串情绪走 emotion
        ("not-a-number", None, None, None),
        (None, {"emotion": "sad"}, None, "sad"),
        (None, {"emotion": "unknown"}, None, None),
        (1.1, {"emotion": "sad"}, 10, "sad"),
    ])
    def test_speech_rate_and_emotion_params(self, monkeypatch, tmp_path,
                                            rate, cfg, speech_rate, emotion):
        _body, params, _res = _ark_run(monkeypatch, tmp_path,
                                       rate=rate, cfg=cfg)
        assert params.get("speech_rate") == speech_rate
        assert params.get("emotion") == emotion
        # 只要指定了情绪，scale 必须固定 1.0（实测唯一稳定生效的值）
        assert params.get("emotion_scale") == (1.0 if emotion else None)

    def test_missing_out_path_raises_value_error(self, monkeypatch, tmp_path):
        _mod, p = _ark(monkeypatch)
        with pytest.raises(ValueError):
            p.synthesize("文本", "voice")

    def test_empty_text_raises(self, monkeypatch, tmp_path):
        _mod, p = _ark(monkeypatch)
        p.config["out_path"] = str(tmp_path / "a.mp3")
        with pytest.raises(ProviderError) as ei:
            p.synthesize("   ", "voice")
        assert "空文本" in str(ei.value)
        assert ei.value.retryable is False

    def test_missing_key_raises(self, monkeypatch, tmp_path):
        _mod, p = _ark(monkeypatch, VOLC_TTS_TOKEN="", VOLC_TTS_API_KEY="")
        p.config["out_path"] = str(tmp_path / "a.mp3")
        with pytest.raises(ProviderError) as ei:
            p.synthesize("文本", "voice")
        assert "未配置 VOLC_TTS_TOKEN" in str(ei.value)
        assert ei.value.retryable is False

    @pytest.mark.parametrize(("body", "expected", "retryable"), [
        ("resource not granted", "该音色的资源未开通", False),
        ("Invalid X-Api-Key", "API Key 无效", False),
        ("upstream boom", "火山 TTS 返回 500", True),
    ])
    def test_http_error_messages(self, monkeypatch, tmp_path, body,
                                 expected, retryable):
        ark, p = _ark(monkeypatch)
        p.config["out_path"] = str(tmp_path / "a.mp3")

        def fake(req, timeout=None):
            raise _http_error(500, body)

        monkeypatch.setattr(ark.urllib.request, "urlopen", fake)
        with pytest.raises(ProviderError) as ei:
            p.synthesize("文本", "zh_female_gaolengyujie_uranus_bigtts")
        assert expected in str(ei.value)
        assert ei.value.provider == "ark"
        assert ei.value.retryable is retryable

    def test_network_error_is_wrapped(self, monkeypatch, tmp_path):
        ark, p = _ark(monkeypatch)
        p.config["out_path"] = str(tmp_path / "a.mp3")

        def fake(req, timeout=None):
            raise OSError("离线")

        monkeypatch.setattr(ark.urllib.request, "urlopen", fake)
        with pytest.raises(ProviderError) as ei:
            p.synthesize("文本", "voice")
        assert "火山 TTS 请求失败" in str(ei.value)
        assert "离线" in str(ei.value)

    def test_empty_audio_response_raises(self, monkeypatch, tmp_path):
        ark, p = _ark(monkeypatch)
        p.config["out_path"] = str(tmp_path / "a.mp3")
        monkeypatch.setattr(ark.urllib.request, "urlopen",
                            lambda req, timeout=None: _Resp(b""))
        with pytest.raises(ProviderError) as ei:
            p.synthesize("文本", "voice")
        assert "没有返回音频" in str(ei.value)

    def test_audio_validation_failure_raises(self, monkeypatch, tmp_path):
        ark, p = _ark(monkeypatch)
        out = tmp_path / "a.mp3"
        p.config["out_path"] = str(out)

        def fake(req, timeout=None):
            return _Resp(_sse(b"not-really-audio"))

        monkeypatch.setattr(ark.urllib.request, "urlopen", fake)
        monkeypatch.setattr(ark, "_probe_duration", lambda path: 1.0)
        monkeypatch.setattr(ark.integrity, "validate_audio",
                            lambda path, **kw: (False, "不是有效音频"))
        with pytest.raises(ProviderError) as ei:
            p.synthesize("文本", "voice")
        assert "音频校验失败" in str(ei.value)
        assert "不是有效音频" in str(ei.value)


class TestArkParseSse:
    def test_joins_base64_chunks(self):
        from manju.plugins.tts.ark import ArkTTS

        raw = _sse(b"aaa", b"bbb")
        assert ArkTTS._parse_sse(raw) == b"aaabbb"

    def test_skips_noise_bad_json_bad_base64_and_non_dict(self):
        from manju.plugins.tts.ark import ArkTTS

        lines = [
            "event: message",
            "data: not-json",
            "data: [DONE]",
            'data: {"code":0,"data":""}',
            'data: {"code":0,"data":"A"}',         # 非法 base64 抛错后被跳过
            'data: {"code":0,"data":123}',         # 非字符串跳过
            'data: ["not","a","dict"]',
            "",
            "data: " + json.dumps(
                {"code": 0, "data": base64.b64encode(b"ok").decode()}),
        ]
        assert ArkTTS._parse_sse("\n".join(lines).encode("utf-8")) == b"ok"

    def test_raw_id3_mp3_is_returned_as_is(self):
        from manju.plugins.tts.ark import ArkTTS

        raw = b"ID3\x03\x00\x00\x00rest"
        assert ArkTTS._parse_sse(raw) == raw

    def test_no_chunks_returns_empty(self):
        from manju.plugins.tts.ark import ArkTTS

        assert ArkTTS._parse_sse(b"") == b""
        assert ArkTTS._parse_sse(b"garbage without json") == b""


class TestArkProbeDuration:
    def test_uses_ffprobe_stdout(self, monkeypatch, tmp_path):
        from manju.plugins.tts import ark

        f = tmp_path / "a.mp3"
        f.write_bytes(b"0123456789")
        monkeypatch.setattr(
            shutil, "which",
            lambda name: "/usr/bin/ffprobe" if name == "ffprobe" else None)
        calls = {}

        def fake_run(cmd, **kwargs):
            calls["cmd"] = cmd
            return SimpleNamespace(returncode=0, stdout="1.5\n", stderr="")

        monkeypatch.setattr(subprocess, "run", fake_run)
        assert ark._probe_duration(f) == 1.5
        assert calls["cmd"][0] == "/usr/bin/ffprobe"
        assert "-show_entries" in calls["cmd"]

    @pytest.mark.parametrize(("stdout", "expected"), [
        ("", 0.0),              # 空输出按 0 秒返回，不触发体积兜底
        ("not-a-number", 1.0),  # 非数字解析失败 → 按体积估算
    ])
    def test_ffprobe_stdout_edge_cases(self, monkeypatch, tmp_path,
                                       stdout, expected):
        from manju.plugins.tts import ark

        f = tmp_path / "a.mp3"
        f.write_bytes(b"x" * 16000)              # 16000*8/128000 = 1.0 秒
        monkeypatch.setattr(
            shutil, "which",
            lambda name: "/usr/bin/ffprobe" if name == "ffprobe" else None)

        def fake_run(cmd, **kwargs):
            return SimpleNamespace(returncode=0, stdout=stdout, stderr="")

        monkeypatch.setattr(subprocess, "run", fake_run)
        assert ark._probe_duration(f) == expected

    def test_falls_back_when_ffprobe_nonzero(self, monkeypatch, tmp_path):
        from manju.plugins.tts import ark

        f = tmp_path / "a.mp3"
        f.write_bytes(b"x" * 16000)
        monkeypatch.setattr(
            shutil, "which",
            lambda name: "/usr/bin/ffprobe" if name == "ffprobe" else None)
        monkeypatch.setattr(
            subprocess, "run",
            lambda cmd, **kwargs: SimpleNamespace(
                returncode=1, stdout="", stderr="bad"))
        assert ark._probe_duration(f) == 1.0

    def test_falls_back_when_subprocess_raises(self, monkeypatch, tmp_path):
        from manju.plugins.tts import ark

        f = tmp_path / "a.mp3"
        f.write_bytes(b"x" * 16000)
        monkeypatch.setattr(
            shutil, "which",
            lambda name: "/usr/bin/ffprobe" if name == "ffprobe" else None)

        def fake_run(cmd, **kwargs):
            raise OSError("执行失败")

        monkeypatch.setattr(subprocess, "run", fake_run)
        assert ark._probe_duration(f) == 1.0

    def test_no_ffprobe_at_all_falls_back_to_size(self, monkeypatch, tmp_path):
        from manju.plugins.tts import ark

        f = tmp_path / "a.mp3"
        f.write_bytes(b"x" * 16000)
        monkeypatch.setattr(shutil, "which", lambda name: None)
        assert ark._probe_duration(f) == 1.0

    def test_missing_file_returns_zero(self, monkeypatch, tmp_path):
        from manju.plugins.tts import ark

        monkeypatch.setattr(shutil, "which", lambda name: None)
        assert ark._probe_duration(tmp_path / "missing.mp3") == 0.0

    def test_uses_ffprobe_next_to_ffmpeg(self, monkeypatch, tmp_path):
        from manju.plugins.tts import ark

        f = tmp_path / "a.mp3"
        f.write_bytes(b"0" * 16000)
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        ffmpeg = bin_dir / "ffmpeg"
        ffmpeg.write_bytes(b"")
        exe = "ffprobe.exe" if sys.platform == "win32" else "ffprobe"
        ffprobe = bin_dir / exe
        ffprobe.write_bytes(b"")

        def fake_which(name):
            if name == "ffprobe":
                return None
            if name == "ffmpeg":
                return str(ffmpeg)
            return None

        monkeypatch.setattr(shutil, "which", fake_which)
        seen = {}

        def fake_run(cmd, **kwargs):
            seen["exe"] = cmd[0]
            return SimpleNamespace(returncode=0, stdout="2.5\n", stderr="")

        monkeypatch.setattr(subprocess, "run", fake_run)
        assert ark._probe_duration(f) == 2.5
        assert seen["exe"] == str(ffprobe)


# ============================================================ 火山引擎 volc
def _volc(monkeypatch, **overrides):
    """按用例改 config 后返回 (模块, 插件实例)。"""
    from manju.plugins.tts import volc

    values = {"VOLC_TTS_APPID": "test-app", "VOLC_TTS_TOKEN": "test-token"}
    values.update(overrides)
    for name, value in values.items():
        monkeypatch.setattr(config, name, value, raising=False)
    return volc, volc.VolcTTS({})


class TestVolcBasics:
    @pytest.mark.parametrize(("appid", "token", "want"), [
        ("app", "tok", True), ("", "tok", False),
        ("app", "", False), ("", "", False),
    ])
    def test_available_requires_both_appid_and_token(self, monkeypatch,
                                                     appid, token, want):
        _, p = _volc(monkeypatch, VOLC_TTS_APPID=appid,
                     VOLC_TTS_TOKEN=token)
        assert p.available() is want

    def test_cost_estimate_and_voices(self, monkeypatch):
        _, p = _volc(monkeypatch)
        assert p.cost_estimate() == 113          # 0.01125 元
        assert len(p.voices()) == 3
        assert "zh_female_shuangkuaisisi_moon_bigtts" in p.voices()

    @pytest.mark.parametrize(("voice", "configured", "expected"), [
        ("zh_male_custom", "", "zh_male_custom"),         # 非 edge 音色直传
        ("zh-CN-XiaoxiaoNeural", "cfg-voice", "cfg-voice"),
        ("zh-CN-XiaoxiaoNeural", "", "zh_female_shuangkuaisisi_moon_bigtts"),
        (None, "cfg-voice", "cfg-voice"),
        (None, "", "zh_female_shuangkuaisisi_moon_bigtts"),
    ])
    def test_voice_resolution(self, monkeypatch, voice, configured, expected):
        _, p = _volc(monkeypatch)
        if configured:
            p.config["voice"] = configured
        assert p._voice(voice) == expected

    @pytest.mark.parametrize(("rate", "expected"), [
        ("+10%", 1.1), ("-20%", 0.8), ("50%", 1.5),
        ("+200%", 2.0), ("-100%", 0.5), ("abc", 1.0), (None, 1.0),
        (10, 1.1),
    ])
    def test_ratio_parsing_and_clamp(self, monkeypatch, rate, expected):
        _, p = _volc(monkeypatch)
        assert p._ratio(rate) == pytest.approx(expected)


class TestVolcSynthesize:
    @pytest.mark.parametrize("code", [3000, 0])
    def test_success_writes_audio_and_bills(self, monkeypatch, tmp_path, code):
        volc, p = _volc(monkeypatch)
        out = tmp_path / "audio" / "a.mp3"
        p.config.update({"out_path": str(out), "voice": "cfg_voice",
                         "cluster": "custom_cluster"})
        seen = {}

        def fake(req, timeout=None):
            seen["req"] = req
            return _Resp({"code": code,
                          "data": base64.b64encode(b"volc-audio").decode()})

        monkeypatch.setattr(volc.urllib.request, "urlopen", fake)
        monkeypatch.setattr(volc.integrity, "validate_audio",
                            lambda path, **kw: (True, ""))
        import manju.tts as tts_mod
        monkeypatch.setattr(tts_mod, "probe_duration", lambda path: 2.0)
        res = p.synthesize("你好世界", "zh-CN-XiaoxiaoNeural", rate="+10%")

        assert res.path == out
        assert out.read_bytes() == b"volc-audio"
        assert res.duration == 2.0
        assert res.cost.amount_si == 26       # 6.5 元/万字符 * 4 字
        req = seen["req"]
        assert req.full_url == "https://openspeech.bytedance.com/api/v1/tts"
        assert req.get_method() == "POST"
        headers = {k.lower(): v for k, v in req.header_items()}
        assert headers["authorization"] == "Bearer;test-token"
        assert headers["content-type"] == "application/json"
        body = json.loads(req.data.decode("utf-8"))
        assert body["app"] == {"appid": "test-app", "token": "test-token",
                               "cluster": "custom_cluster"}
        assert body["user"] == {"uid": "manju"}
        assert body["audio"]["voice_type"] == "cfg_voice"
        assert body["audio"]["encoding"] == "mp3"
        assert body["audio"]["speed_ratio"] == pytest.approx(1.1)
        assert body["audio"]["volume_ratio"] == 1.0
        assert body["audio"]["pitch_ratio"] == 1.0
        assert body["request"]["text"] == "你好世界"
        assert body["request"]["text_type"] == "plain"
        assert body["request"]["operation"] == "query"
        assert body["request"]["reqid"]

    def test_price_per_wan_is_configurable(self, monkeypatch, tmp_path):
        volc, p = _volc(monkeypatch)
        out = tmp_path / "a.mp3"
        p.config.update({"out_path": str(out), "price_per_wan": "5"})

        def fake(req, timeout=None):
            return _Resp({"code": 3000,
                          "data": base64.b64encode(b"audio").decode()})

        monkeypatch.setattr(volc.urllib.request, "urlopen", fake)
        monkeypatch.setattr(volc.integrity, "validate_audio",
                            lambda path, **kw: (True, ""))
        import manju.tts as tts_mod
        monkeypatch.setattr(tts_mod, "probe_duration", lambda path: 1.0)
        res = p.synthesize("1234567890", "zh_male_custom")
        assert res.cost.amount_si == 50      # 5 元/万字符 * 10 字
        assert res.cost.detail["chars"] == 10
        assert res.cost.detail["price_per_wan"] == "5"

    def test_missing_out_path_raises_value_error(self, monkeypatch):
        _mod, p = _volc(monkeypatch)
        with pytest.raises(ValueError):
            p.synthesize("文本", "voice")

    def test_empty_text_raises(self, monkeypatch, tmp_path):
        _mod, p = _volc(monkeypatch)
        p.config["out_path"] = str(tmp_path / "a.mp3")
        with pytest.raises(ProviderError) as ei:
            p.synthesize("   ", "voice")
        assert "空文本" in str(ei.value)
        assert ei.value.retryable is False

    def test_business_error_code_raises(self, monkeypatch, tmp_path):
        volc, p = _volc(monkeypatch)
        p.config["out_path"] = str(tmp_path / "a.mp3")
        monkeypatch.setattr(volc.urllib.request, "urlopen",
                            lambda req, timeout=None: _Resp(
                                {"code": 3001, "message": "bad request"}))
        with pytest.raises(ProviderError) as ei:
            p.synthesize("文本", "voice")
        assert "3001" in str(ei.value)
        assert "bad request" in str(ei.value)

    def test_missing_audio_data_raises(self, monkeypatch, tmp_path):
        volc, p = _volc(monkeypatch)
        p.config["out_path"] = str(tmp_path / "a.mp3")
        monkeypatch.setattr(volc.urllib.request, "urlopen",
                            lambda req, timeout=None: _Resp({"code": 3000}))
        with pytest.raises(ProviderError) as ei:
            p.synthesize("文本", "voice")
        assert "没有返回音频" in str(ei.value)

    def test_http_error_raises(self, monkeypatch, tmp_path):
        volc, p = _volc(monkeypatch)
        p.config["out_path"] = str(tmp_path / "a.mp3")

        def fake(req, timeout=None):
            raise _http_error(500, "boom")

        monkeypatch.setattr(volc.urllib.request, "urlopen", fake)
        with pytest.raises(ProviderError) as ei:
            p.synthesize("文本", "voice")
        assert "火山 TTS HTTP 500" in str(ei.value)
        assert ei.value.provider == "volc"

    def test_network_error_is_wrapped(self, monkeypatch, tmp_path):
        volc, p = _volc(monkeypatch)
        p.config["out_path"] = str(tmp_path / "a.mp3")

        def fake(req, timeout=None):
            raise OSError("离线")

        monkeypatch.setattr(volc.urllib.request, "urlopen", fake)
        with pytest.raises(ProviderError) as ei:
            p.synthesize("文本", "voice")
        assert "火山 TTS 失败" in str(ei.value)
        assert "离线" in str(ei.value)


# ============================================================ edge-tts
class TestEdge:
    def test_available_detects_import(self, monkeypatch):
        from manju.plugins.tts import edge

        monkeypatch.setitem(sys.modules, "edge_tts",
                            types.ModuleType("edge_tts"))
        assert edge.EdgeTTS({}).available() is True
        monkeypatch.setitem(sys.modules, "edge_tts", None)
        assert edge.EdgeTTS({}).available() is False

    def test_cost_is_zero_and_voices_from_map(self, monkeypatch):
        from manju.plugins.tts import edge

        monkeypatch.setattr(edge._tts, "VOICE_MAP",
                            {"旁白": "v1", "男主": "v2"}, raising=False)
        p = edge.EdgeTTS({})
        assert p.cost_estimate() == 0
        assert p.voices() == ["v1", "v2"]

    def test_success_forwards_voice_rate_pitch(self, monkeypatch, tmp_path):
        from manju.plugins.tts import edge

        out = tmp_path / "audio" / "a.mp3"
        p = edge.EdgeTTS({"out_path": str(out)})
        calls = []

        def fake_synth(text, voice, out_path, rate=None, pitch=None):
            calls.append((text, voice, out_path, rate, pitch))
            return out_path

        monkeypatch.setattr(edge._tts, "synthesize", fake_synth)
        monkeypatch.setattr(edge._tts, "probe_duration", lambda path: 2.25)
        res = p.synthesize(" 你好 ", "zh-CN-XiaoxiaoNeural",
                           rate="+10%", pitch="+2Hz")

        assert calls == [("你好", "zh-CN-XiaoxiaoNeural", str(out),
                          "+10%", "+2Hz")]
        assert res.path == out
        assert res.duration == 2.25
        assert res.cost.amount_si == 0

    def test_missing_voice_uses_narrator_voice(self, monkeypatch, tmp_path):
        from manju.plugins.tts import edge

        p = edge.EdgeTTS({"out_path": str(tmp_path / "a.mp3")})
        calls = []

        def fake_synth(text, voice, out_path, rate=None, pitch=None):
            calls.append(voice)
            return out_path

        monkeypatch.setattr(edge._tts, "synthesize", fake_synth)
        monkeypatch.setattr(edge._tts, "voice_for",
                            lambda role: "narrator-voice")
        monkeypatch.setattr(edge._tts, "probe_duration", lambda path: 1.0)
        p.synthesize("你好", None)
        assert calls == ["narrator-voice"]

    def test_missing_out_path_raises_value_error(self, monkeypatch):
        from manju.plugins.tts import edge

        with pytest.raises(ValueError):
            edge.EdgeTTS({}).synthesize("文本", "voice")

    def test_empty_text_raises(self, monkeypatch, tmp_path):
        from manju.plugins.tts import edge

        p = edge.EdgeTTS({"out_path": str(tmp_path / "a.mp3")})
        with pytest.raises(ProviderError) as ei:
            p.synthesize("   ", "voice")
        assert "空文本" in str(ei.value)
        assert ei.value.retryable is False

    def test_synthesize_exception_is_wrapped(self, monkeypatch, tmp_path):
        from manju.plugins.tts import edge

        p = edge.EdgeTTS({"out_path": str(tmp_path / "a.mp3")})

        def boom(*args, **kwargs):
            raise RuntimeError("合成服务不可用")

        monkeypatch.setattr(edge._tts, "synthesize", boom)
        with pytest.raises(ProviderError) as ei:
            p.synthesize("你好", "voice")
        assert "配音失败" in str(ei.value)
        assert "合成服务不可用" in str(ei.value)
        assert ei.value.provider == "edge"

    def test_punctuation_only_text_does_not_report_missing_file_as_success(
            self, monkeypatch, tmp_path):
        """回归：_tts.synthesize 对纯标点返回 None，旧代码会交付不存在的文件。"""
        from manju.plugins.tts import edge

        p = edge.EdgeTTS({"out_path": str(tmp_path / "a.mp3")})
        monkeypatch.setattr(edge._tts, "synthesize",
                            lambda *args, **kwargs: None)
        with pytest.raises(ProviderError) as ei:
            p.synthesize("……", "voice")
        assert "没有可朗读内容" in str(ei.value)
        assert ei.value.provider == "edge"
        assert ei.value.retryable is False
