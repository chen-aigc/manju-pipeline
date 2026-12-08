# -*- coding: utf-8 -*-
"""把「可灵对口型」加进测试：覆盖 识别脸 → 建任务 → 轮询 → 下载 / 各类失败 / 公网目录清理。

为什么单独一节测它：
    可灵这条链路有两个外部依赖（公网 URL 托管 + 三步 API），
    单测里全部用 monkeypatch 挡掉，只验证**我们的编排逻辑**没写错：
      · 视频真的拷到公网目录了？URL 拼对了吗？
      · face_id / session_id 有没有正确带进第二个请求？
      · 音频 base64 与毫秒时长对不对？
      · 失败/超时/没脸 时是不是给出可读的报错？
      · 无论成败，临时公网文件有没有删掉（不留素材在公网）
"""
import base64
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from manju import config  # noqa: E402
from manju.plugins.edit import lipsync as mod  # noqa: E402


class _Resp:
    """一次性的假响应（read 必须只返回一次，否则 copyfileobj 会无限循环）。"""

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


def _setup(monkeypatch, tmp_path, pub_url="https://cdn.example/lipsync"):
    pub = tmp_path / "public"
    pub.mkdir()
    monkeypatch.setattr(config, "LIPSYNC_PROVIDER", "kling", raising=False)
    monkeypatch.setattr(config, "KLING_API_KEY", "kling-key", raising=False)
    monkeypatch.setattr(config, "KLING_BASE_URL", "https://kling.example", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_PUBLIC_DIR", str(pub), raising=False)
    monkeypatch.setattr(config, "LIPSYNC_PUBLIC_URL", pub_url, raising=False)
    # 公网上传默认关闭，测试里显式打开
    monkeypatch.setattr(config, "LIPSYNC_ALLOW_PUBLIC_UPLOAD", "1", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_POLL_INTERVAL", "0", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_TIMEOUT", "30", raising=False)

    video = tmp_path / "final.mp4"
    video.write_bytes(b"video-bytes")
    audio = tmp_path / "voice.mp3"
    audio.write_bytes(b"audio-bytes")
    return pub, video, audio


def test_kling_full_flow(monkeypatch, tmp_path):
    pub, video, audio = _setup(monkeypatch, tmp_path)

    calls = []

    def fake_urlopen(req, timeout=None):
        url = getattr(req, "full_url", str(req))
        calls.append((getattr(req, "method", "GET"), url))
        if url.endswith("/v1/videos/identify-face"):
            body = json.loads(req.data)
            # 视频必须是公网 URL，且指向我们刚拷过去的文件
            assert body["video_url"].startswith("https://cdn.example/lipsync/")
            return _Resp({"code": 0, "data": {"session_id": "sess-1",
                                             "face_data": [{"face_id": "face-0"}]}})
        if url.endswith("/v1/videos/advanced-lip-sync"):
            body = json.loads(req.data)
            assert body["session_id"] == "sess-1"
            fc = body["face_choose"][0]
            assert fc["face_id"] == "face-0"
            assert fc["sound_file"].startswith("data:audio/mpeg;base64,")
            assert base64.b64decode(fc["sound_file"].split(",", 1)[1]) == b"audio-bytes"
            assert fc["sound_end_time"] >= 2000
            return _Resp({"code": 0, "data": {"task_id": "task-9"}})
        if "/v1/videos/advanced-lip-sync/task-9" in url:
            return _Resp({"code": 0, "data": {
                "task_status": "succeed",
                "task_result": {"videos": [{"url": "https://cdn.example/out.mp4"}]},
            }})
        if url == "https://cdn.example/out.mp4":
            return _Resp(b"lipsync-video")
        raise AssertionError("意外 URL: %s" % url)

    monkeypatch.setattr(mod.urllib.request, "urlopen", fake_urlopen)

    plugin = mod.LipSyncEdit({})
    out = plugin._align_kling(video, audio, tmp_path)
    plugin._cleanup_published()

    assert out.name == "lipsync.mp4"
    assert out.read_bytes() == b"lipsync-video"
    # 公网临时文件必须被清掉
    assert list(pub.iterdir()) == []
    # 三次 API 调用都发生了
    assert sum(1 for m, u in calls if "identify-face" in u) == 1
    assert sum(1 for m, u in calls if u.endswith("advanced-lip-sync")) == 1


def test_kling_no_public_url_raises(monkeypatch, tmp_path):
    _, video, audio = _setup(monkeypatch, tmp_path)
    monkeypatch.setattr(config, "LIPSYNC_PUBLIC_URL", "", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_PUBLIC_DIR", "", raising=False)
    try:
        mod.LipSyncEdit({})._align_kling(video, audio, tmp_path)
    except RuntimeError as exc:
        # 现在由 core/media_upload 统一报「未配置素材托管」
        assert "素材托管" in str(exc) or "公网" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("缺素材托管配置时必须报错")


def test_kling_no_face_raises(monkeypatch, tmp_path):
    _, video, audio = _setup(monkeypatch, tmp_path)

    def fake_urlopen(req, timeout=None):
        if "identify-face" in getattr(req, "full_url", ""):
            return _Resp({"code": 0, "data": {"session_id": "s", "face_data": []}})
        raise AssertionError("不该走到这里")

    monkeypatch.setattr(mod.urllib.request, "urlopen", fake_urlopen)
    try:
        mod.LipSyncEdit({})._align_kling(video, audio, tmp_path)
    except RuntimeError as exc:
        assert "人脸" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("没脸必须报错")


def test_kling_task_failed_raises(monkeypatch, tmp_path):
    _, video, audio = _setup(monkeypatch, tmp_path)

    def fake_urlopen(req, timeout=None):
        url = getattr(req, "full_url", "")
        if "identify-face" in url:
            return _Resp({"code": 0, "data": {"session_id": "s",
                                             "face_data": [{"face_id": "f"}]}})
        if url.endswith("advanced-lip-sync"):
            return _Resp({"code": 0, "data": {"task_id": "t1"}})
        if "/advanced-lip-sync/t1" in url:
            return _Resp({"code": 0, "data": {"task_status": "failed",
                                             "task_status_msg": "内容风控"}})
        raise AssertionError("意外 URL: %s" % url)

    monkeypatch.setattr(mod.urllib.request, "urlopen", fake_urlopen)
    try:
        mod.LipSyncEdit({})._align_kling(video, audio, tmp_path)
    except RuntimeError as exc:
        assert "风控" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("任务失败必须报错")


def test_kling_available_requires_key_and_hosting(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "LIPSYNC_PROVIDER", "kling", raising=False)
    monkeypatch.setattr(config, "KLING_API_KEY", "k", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_UPLOAD_MODE", "", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_PUBLIC_URL", "", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_PUBLIC_DIR", "", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_ALLOW_PUBLIC_UPLOAD", "1", raising=False)
    assert mod.LipSyncEdit({}).available() is False

    # 配齐「目录 + URL + 开关」→ 应急（public_dir）模式可用
    monkeypatch.setattr(config, "LIPSYNC_PUBLIC_DIR", str(tmp_path), raising=False)
    monkeypatch.setattr(config, "LIPSYNC_PUBLIC_URL", "https://cdn.example/x", raising=False)
    assert mod.LipSyncEdit({}).available() is True


def test_public_upload_disabled_by_default(monkeypatch, tmp_path):
    """安全默认值：不开 LIPSYNC_ALLOW_PUBLIC_UPLOAD 就不许把素材挂公网。"""
    _, video, _audio = _setup(monkeypatch, tmp_path)
    monkeypatch.setattr(config, "LIPSYNC_ALLOW_PUBLIC_UPLOAD", "0", raising=False)

    # available() 变 False
    assert mod.LipSyncEdit({}).available() is False
    # 硬跑也拒绝，并解释原因
    try:
        mod.LipSyncEdit({})._publish_media(video)
    except RuntimeError as exc:
        assert "素材托管" in str(exc) or "公网" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("默认必须拒绝挂公网")


def test_build_cleans_public_files_even_on_failure(monkeypatch, tmp_path):
    """对齐失败时也要清理公网临时文件（finally 里做的）。"""
    pub, video, audio = _setup(monkeypatch, tmp_path)

    class FakeEdit:
        def __init__(self, *a, **k):
            pass

        def build(self, *a, **k):
            class R:
                pass
            r = R()
            r.video = video
            r.pack_dir = None
            return r

    import manju.plugins.edit.auto_cut as auto_cut
    monkeypatch.setattr(auto_cut, "RhythmCut", FakeEdit)
    monkeypatch.setattr(mod.urllib.request, "urlopen",
                        lambda *a, **k: (_ for _ in ()).throw(OSError("网络挂了")))

    res = mod.LipSyncEdit({}).build(tmp_path, [], audio, None, None)
    assert res.video == video                       # 降级交付原成片
    assert list(pub.iterdir()) == []                # 公网文件已清
