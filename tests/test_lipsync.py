# -*- coding: utf-8 -*-
"""对口型插件（lip-sync）的单元测试。

为什么写这些：
    lipsync 是「给真人剧用」的功能，一旦上线就要处理网络抖动、平台报错、
    下载中断这些现实问题 —— 而它又最难在本地端到端验证（要显卡或付费 key）。
    所以这里用 monkeypatch 把外部依赖全部挡掉，只验证**我自己的逻辑**：

    1. available() 的判定：没配置时必须为 False（否则管线会误走这个分支）
    2. local 形态：能正确拼 Wav2Lip 命令、产物原子替换、失败给清晰报错
    3. http 形态：提交 → 轮询 → 下载 全链路，以及超时/失败/无 URL 的处理
    4. build() 的降级：对口型失败**不能**让整集崩，必须交付原成片

真实调用（显卡 / 云 API）不在单测范围内 —— 那是集成测试要做的。
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from manju import config  # noqa: E402
from manju.plugins.edit import lipsync as mod  # noqa: E402


@pytest.fixture()
def plugin():
    return mod.LipSyncEdit({})


# ---------------------------------------------------------------- available()
def test_unavailable_by_default(monkeypatch):
    monkeypatch.setattr(config, "LIPSYNC_PROVIDER", "", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_API_KEY", "", raising=False)
    monkeypatch.setattr(config, "WAV2LIP_DIR", "", raising=False)
    assert mod.LipSyncEdit({}).available() is False


def test_available_local_requires_dir(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "LIPSYNC_PROVIDER", "local", raising=False)
    monkeypatch.setattr(config, "WAV2LIP_DIR", str(tmp_path), raising=False)
    assert mod.LipSyncEdit({}).available() is True


def test_available_http_requires_key_and_endpoint(monkeypatch):
    monkeypatch.setattr(config, "LIPSYNC_PROVIDER", "http", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_API_KEY", "k", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_ENDPOINT", "", raising=False)
    assert mod.LipSyncEdit({}).available() is False
    monkeypatch.setattr(config, "LIPSYNC_ENDPOINT", "https://api.example/x", raising=False)
    assert mod.LipSyncEdit({}).available() is True


# ---------------------------------------------------------------- 本地 Wav2Lip
def test_local_missing_dir_raises(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "LIPSYNC_PROVIDER", "local", raising=False)
    monkeypatch.setattr(config, "WAV2LIP_DIR", str(tmp_path / "nope"), raising=False)
    with pytest.raises(RuntimeError, match="WAV2LIP_DIR"):
        mod.LipSyncEdit({})._align(tmp_path / "v.mp4", tmp_path / "a.wav", tmp_path)


def test_local_runs_inference_and_replaces(monkeypatch, tmp_path):
    """command 拼对了、产物被原子替换到 lipsync.mp4。"""
    w2l = tmp_path / "wav2lip"
    (w2l / "checkpoints").mkdir(parents=True)
    (w2l / "inference.py").write_text("# stub", encoding="utf-8")
    (w2l / "checkpoints" / "wav2lip_gan.pth").write_bytes(b"x")

    monkeypatch.setattr(config, "LIPSYNC_PROVIDER", "local", raising=False)
    monkeypatch.setattr(config, "WAV2LIP_DIR", str(w2l), raising=False)
    monkeypatch.setattr(config, "WAV2LIP_PYTHON", "python", raising=False)
    monkeypatch.setattr(config, "WAV2LIP_CHECKPOINT", "", raising=False)
    monkeypatch.setattr(config, "WAV2LIP_EXTRA_ARGS", "--resize_factor 2", raising=False)

    captured = {}

    def fake_run(cmd, cwd=None, capture_output=None, **kw):
        captured["cmd"] = cmd
        captured["cwd"] = cwd
        out = Path(cmd[cmd.index("--outfile") + 1])
        out.write_bytes(b"fake-mp4")

        class R:
            returncode = 0
            stderr = b""
        return R()

    monkeypatch.setattr(mod.subprocess, "run", fake_run)

    video = tmp_path / "v.mp4"
    video.write_bytes(b"v")
    audio = tmp_path / "a.wav"
    audio.write_bytes(b"a")
    out = mod.LipSyncEdit({})._align(video, audio, tmp_path)

    assert out == tmp_path / "lipsync.mp4"
    assert out.exists() and out.read_bytes() == b"fake-mp4"
    assert captured["cmd"][0] == "python"
    assert "--resize_factor" in " ".join(captured["cmd"])
    assert str(w2l) == captured["cwd"]


def test_local_nonzero_exit_mentions_stderr(monkeypatch, tmp_path):
    w2l = tmp_path / "wav2lip"
    (w2l / "checkpoints").mkdir(parents=True)
    (w2l / "inference.py").write_text("# stub", encoding="utf-8")
    (w2l / "checkpoints" / "wav2lip_gan.pth").write_bytes(b"x")
    monkeypatch.setattr(config, "LIPSYNC_PROVIDER", "local", raising=False)
    monkeypatch.setattr(config, "WAV2LIP_DIR", str(w2l), raising=False)
    monkeypatch.setattr(config, "WAV2LIP_PYTHON", "python", raising=False)
    monkeypatch.setattr(config, "WAV2LIP_CHECKPOINT", "", raising=False)

    class R:
        returncode = 1
        stderr = b"CUDA out of memory"
    monkeypatch.setattr(mod.subprocess, "run", lambda *a, **k: R())

    with pytest.raises(RuntimeError, match="out of memory"):
        mod.LipSyncEdit({})._align(tmp_path / "v.mp4", tmp_path / "a.wav", tmp_path)


# ---------------------------------------------------------------- HTTP 形态
class _Resp:
    """最小的 urlopen 替身。

    注意 read() 必须**只返回一次**数据：shutil.copyfileobj 会循环调用 read(n)，
    直到拿到 b"" 才停 —— 之前这个类每次都返回同一份 bytes，
    结果 copyfileobj 无限循环，把硬盘写满（12 GB+），排查了很久。
    """

    def __init__(self, payload):
        self._raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        self._done = False

    def read(self, *a):
        if self._done:
            return b""
        self._done = True
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_http_submit_and_poll_then_download(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "LIPSYNC_PROVIDER", "http", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_ENDPOINT", "https://api.example/lipsync", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_API_KEY", "k", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_POLL_INTERVAL", "0", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_TIMEOUT", "30", raising=False)

    calls = {"submit": 0, "poll": 0, "download": 0}

    def fake_urlopen(req, timeout=None):
        url = getattr(req, "full_url", str(req))
        if calls["submit"] == 0 and "api.example/lipsync" in url and not url.endswith("/t1"):
            calls["submit"] += 1
            assert getattr(req, "data", None), "提交必须带 multipart body"
            return _Resp({"id": "t1"})
        if url.endswith("/t1"):
            calls["poll"] += 1
            return _Resp({"status": "processing" if calls["poll"] == 1 else "done",
                          "video_url": "https://cdn.example/out.mp4"})
        if url.endswith("out.mp4"):
            calls["download"] += 1
            return _Resp(b"mp4-bytes")
        raise AssertionError("意外的 URL: %s" % url)

    monkeypatch.setattr(mod.urllib.request, "urlopen", fake_urlopen)

    video = tmp_path / "v.mp4"
    video.write_bytes(b"v")
    audio = tmp_path / "a.wav"
    audio.write_bytes(b"a")
    out = mod.LipSyncEdit({})._align(video, audio, tmp_path)

    assert out == tmp_path / "lipsync.mp4"
    assert out.read_bytes() == b"mp4-bytes"
    assert calls == {"submit": 1, "poll": 2, "download": 1}


def test_http_sync_result_skips_polling(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "LIPSYNC_PROVIDER", "http", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_ENDPOINT", "https://api.example/lipsync", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_API_KEY", "k", raising=False)

    def fake_urlopen(req, timeout=None):
        url = getattr(req, "full_url", str(req))
        if "api.example" in url:
            return _Resp({"video_url": "https://cdn.example/x.mp4"})
        return _Resp(b"bytes")

    monkeypatch.setattr(mod.urllib.request, "urlopen", fake_urlopen)
    video = tmp_path / "v.mp4"
    video.write_bytes(b"v")
    audio = tmp_path / "a.wav"
    audio.write_bytes(b"a")
    out = mod.LipSyncEdit({})._align(video, audio, tmp_path)
    assert out.read_bytes() == b"bytes"


def test_http_task_failed_raises(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "LIPSYNC_PROVIDER", "http", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_ENDPOINT", "https://api.example/lipsync", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_API_KEY", "k", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_POLL_INTERVAL", "0", raising=False)

    def fake_urlopen(req, timeout=None):
        url = getattr(req, "full_url", str(req))
        if url.endswith("/t1"):
            return _Resp({"status": "failed", "error": "no face detected"})
        return _Resp({"id": "t1"})

    monkeypatch.setattr(mod.urllib.request, "urlopen", fake_urlopen)
    video = tmp_path / "v.mp4"
    video.write_bytes(b"v")
    audio = tmp_path / "a.wav"
    audio.write_bytes(b"a")
    with pytest.raises(RuntimeError, match="no face detected"):
        mod.LipSyncEdit({})._align(video, audio, tmp_path)


def test_http_timeout_raises(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "LIPSYNC_PROVIDER", "http", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_ENDPOINT", "https://api.example/lipsync", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_API_KEY", "k", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_POLL_INTERVAL", "0", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_TIMEOUT", "0.01", raising=False)

    def fake_urlopen(req, timeout=None):
        url = getattr(req, "full_url", str(req))
        if url.endswith("/t1"):
            return _Resp({"status": "processing"})
        return _Resp({"id": "t1"})

    monkeypatch.setattr(mod.urllib.request, "urlopen", fake_urlopen)
    video = tmp_path / "v.mp4"
    video.write_bytes(b"v")
    audio = tmp_path / "a.wav"
    audio.write_bytes(b"a")
    with pytest.raises(RuntimeError, match="超时"):
        mod.LipSyncEdit({})._align(video, audio, tmp_path)


# ---------------------------------------------------------------- build() 降级
def test_build_degrades_when_align_fails(monkeypatch, tmp_path):
    """对口型失败必须交付原成片，不能抛异常（否则整集卡住）。"""
    video = tmp_path / "final.mp4"
    video.write_bytes(b"base")
    audio = tmp_path / "voice.wav"
    audio.write_bytes(b"a")

    class FakeEdit:
        def __init__(self, *a, **k):
            pass

        def build(self, chapter_dir, shots, audio_, bgm, srt):
            # 注意：类体里读不到外层函数的局部变量（Python 作用域规则），
            # 所以先建对象再挂属性，别在 class 体里写 video = video
            class R:
                pass
            r = R()
            r.video = video
            r.pack_dir = None
            return r

    import manju.plugins.edit.auto_cut as auto_cut
    monkeypatch.setattr(auto_cut, "RhythmCut", FakeEdit)
    monkeypatch.setattr(config, "LIPSYNC_PROVIDER", "http", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_ENDPOINT", "", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_API_KEY", "", raising=False)

    res = mod.LipSyncEdit({}).build(tmp_path, [], audio, None, None)
    assert res.video == video
    assert video.read_bytes() == b"base"      # 没被破坏
