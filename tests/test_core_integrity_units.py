# -*- coding: utf-8 -*-
"""产物完整性校验（core/integrity.py）单元测试。

PIL/openpyxl 用真实小文件；ffmpeg/ffprobe 调用一律 mock。
"""
import sys
import types
from pathlib import Path

import pytest
from PIL import Image

from manju.core import integrity


def _png(path, size=(32, 32)):
    path = Path(path)
    Image.new("RGB", size, (100, 150, 200)).save(path)
    return path


@pytest.fixture(autouse=True)
def fake_ffmpeg(monkeypatch):
    monkeypatch.setattr(integrity, "_ffmpeg", lambda: "ffmpeg")


class TestImage:
    def test_valid_and_missing(self, tmp_path):
        ok, why = integrity.validate_image(tmp_path / "nope.png")
        assert (ok, why) == (False, "文件不存在")
        p = _png(tmp_path / "a.png")
        assert integrity.validate_image(p) == (True, "")

    def test_too_small(self, tmp_path):
        p = tmp_path / "a.png"
        p.write_bytes(b"x" * 10)
        ok, why = integrity.validate_image(p)
        assert ok is False and "体积过小" in why and "最小 64" in why
        ok2, why2 = integrity.validate_image(p, min_bytes=1)
        assert ok2 is False and "无法解码" in why2

    def test_truncated_png(self, tmp_path):
        p = _png(tmp_path / "a.png")
        raw = p.read_bytes()
        p.write_bytes(raw[: len(raw) // 2])
        ok, why = integrity.validate_image(p, min_bytes=1)
        assert ok is False and "无法解码" in why

    def test_too_small_dimensions(self, tmp_path):
        p = _png(tmp_path / "tiny.png", size=(4, 4))
        ok, why = integrity.validate_image(p, min_bytes=1)
        assert ok is False and "尺寸异常 4x4" in why


class TestProbeAndDuration:
    def test_probe_merges_streams_and_handles_error(self, monkeypatch):
        calls = []

        def fake_run(cmd, **kw):
            calls.append((cmd, kw))
            return types.SimpleNamespace(stderr="Duration: 00:00:05.00\n", stdout="Video: h264\n")

        monkeypatch.setattr(integrity.subprocess, "run", fake_run)
        out = integrity._probe("x.mp4")
        assert out == "Duration: 00:00:05.00\nVideo: h264\n"
        cmd, kw = calls[0]
        assert cmd == ["ffmpeg", "-hide_banner", "-i", "x.mp4"]
        assert kw["capture_output"] is True and kw["text"] is True and kw["timeout"] == 30

        monkeypatch.setattr(integrity.subprocess, "run",
                            lambda *a, **k: (_ for _ in ()).throw(OSError("找不到 ffmpeg")))
        assert integrity._probe("x.mp4").startswith("PROBE_ERROR: ")

    def test_duration_parse(self):
        assert integrity._duration_of("Duration: 01:02:03.5, start") == 3723.5
        assert integrity._duration_of("Duration: 00:00:05.00") == 5.0
        assert integrity._duration_of("Duration: N/A") == 0.0
        assert integrity._duration_of("") == 0.0
        assert integrity._duration_of(None) == 0.0

    def test_stub(self):
        # 占位，保持类结构清晰
        assert integrity.MIN_IMAGE_BYTES == 64


class TestValidateMedia:
    def _file(self, tmp_path, size=8192, name="a.mp4"):
        p = tmp_path / name
        p.write_bytes(b"x" * size)
        return p

    def test_missing_and_small(self, tmp_path):
        assert integrity.validate_media(tmp_path / "nope", 10)[0] is False
        p = self._file(tmp_path, size=5)
        ok, why = integrity.validate_media(p, 10)
        assert ok is False and "体积过小" in why

    def test_probe_error_and_corrupt_header(self, tmp_path, monkeypatch):
        p = self._file(tmp_path)
        monkeypatch.setattr(integrity, "_probe", lambda path, timeout=30: "PROBE_ERROR: boom")
        ok, why = integrity.validate_media(p, 10)
        assert ok is False and "无法读取" in why and "boom" in why
        for bad in ("Duration: N/A, bitrate", "Invalid data found"):
            monkeypatch.setattr(integrity, "_probe", lambda path, timeout=30, _b=bad: _b)
            ok, why = integrity.validate_media(p, 10)
            assert ok is False and "文件头损坏" in why

    def test_duration_and_streams(self, tmp_path, monkeypatch):
        p = self._file(tmp_path)
        monkeypatch.setattr(integrity, "_probe", lambda path, timeout=30: "Duration: 00:00:00.00")
        ok, why = integrity.validate_media(p, 10)
        assert ok is False and "时长无效" in why
        monkeypatch.setattr(integrity, "_probe",
                            lambda path, timeout=30: "Duration: 00:00:03.00\nStream #0:0: Audio: mp3")
        ok2, why2 = integrity.validate_media(p, 10, has_video=True)
        assert ok2 is False and "缺少视频流" in why2
        ok3, why3 = integrity.validate_media(p, 10, has_video=False)
        assert (ok3, why3) == (True, "")
        monkeypatch.setattr(integrity, "_probe",
                            lambda path, timeout=30: "Duration: 00:00:03.00\nStream #0:0: Video: h264")
        ok4, why4 = integrity.validate_media(p, 10, has_video=False)
        assert ok4 is False and "缺少音频流" in why4
        ok5, why5 = integrity.validate_media(p, 10, has_video=True)
        assert ok5 is True

    def test_deep_check(self, tmp_path, monkeypatch):
        p = self._file(tmp_path)
        monkeypatch.setattr(integrity, "_probe",
                            lambda path, timeout=30: "Duration: 00:00:03.00\nStream #0:0: Video: h264")
        calls = []

        def fake_run(cmd, **kw):
            calls.append(cmd)
            return types.SimpleNamespace(stderr="", stdout="")

        monkeypatch.setattr(integrity.subprocess, "run", fake_run)
        assert integrity.validate_media(p, 10, has_video=True, deep=True) == (True, "")
        assert calls[0][:4] == ["ffmpeg", "-v", "error", "-i"]

        monkeypatch.setattr(integrity.subprocess, "run",
                            lambda *a, **k: types.SimpleNamespace(stderr="Error frame 10\nmore", stdout=""))
        ok, why = integrity.validate_media(p, 10, has_video=True, deep=True)
        assert ok is False and "解码出错" in why and "Error frame 10" in why

        monkeypatch.setattr(integrity.subprocess, "run",
                            lambda *a, **k: (_ for _ in ()).throw(TimeoutError("超时")))
        ok2, why2 = integrity.validate_media(p, 10, has_video=True, deep=True)
        assert ok2 is False and "深校验失败" in why2


class TestAudioVolume:
    def test_mean_volume_db(self, monkeypatch):
        calls = []

        def fake_run(cmd, **kw):
            calls.append((cmd, kw))
            return types.SimpleNamespace(stderr="[Parsed_volumedetect] mean_volume: -23.5 dB\n")

        monkeypatch.setattr(integrity.subprocess, "run", fake_run)
        assert integrity.mean_volume_db("x.mp3") == -23.5
        assert "volumedetect" in calls[0][0] and calls[0][0][-2:] == ["null", "-"]
        monkeypatch.setattr(integrity.subprocess, "run", lambda *a, **k: types.SimpleNamespace(stderr="", stdout=""))
        assert integrity.mean_volume_db("x.mp3") is None
        monkeypatch.setattr(integrity.subprocess, "run",
                            lambda *a, **k: (_ for _ in ()).throw(OSError("坏了")))
        assert integrity.mean_volume_db("x.mp3") is None

    def test_is_silent_audio(self, monkeypatch):
        monkeypatch.setattr(integrity, "mean_volume_db", lambda path, timeout=30: -70.0)
        assert integrity.is_silent_audio("x") is True
        monkeypatch.setattr(integrity, "mean_volume_db", lambda path, timeout=30: -30.0)
        assert integrity.is_silent_audio("x") is False
        monkeypatch.setattr(integrity, "mean_volume_db", lambda path, timeout=30: -60.0)
        assert integrity.is_silent_audio("x") is False      # 阈值本身不算静音
        monkeypatch.setattr(integrity, "mean_volume_db", lambda path, timeout=30: None)
        assert integrity.is_silent_audio("x") is False

    def test_validate_audio(self, monkeypatch):
        calls = []

        def fake_media(path, min_bytes, has_video=False, deep=False):
            calls.append((min_bytes, has_video, deep))
            return (False, "坏了") if str(path).endswith("bad.mp3") else (True, "")

        monkeypatch.setattr(integrity, "validate_media", fake_media)
        assert integrity.validate_audio("bad.mp3", deep=True) == (False, "坏了")
        assert calls[-1] == (integrity.MIN_AUDIO_BYTES, False, True)
        monkeypatch.setattr(integrity, "is_silent_audio", lambda p: True)
        assert integrity.validate_audio("ok.mp3") == (True, "")
        ok, why = integrity.validate_audio("ok.mp3", check_silence=True)
        assert ok is False and "静音" in why
        monkeypatch.setattr(integrity, "is_silent_audio", lambda p: False)
        assert integrity.validate_audio("ok.mp3", check_silence=True) == (True, "")

    def test_validate_video_dispatch(self, monkeypatch):
        calls = []

        def fake_media(path, min_bytes, has_video=False, deep=False):
            calls.append((min_bytes, has_video, deep))
            return (True, "")

        monkeypatch.setattr(integrity, "validate_media", fake_media)
        assert integrity.validate_video("x.mp4", deep=True) == (True, "")
        assert calls[-1] == (integrity.MIN_VIDEO_BYTES, True, True)
        integrity.validate_video("x.mp4")
        assert calls[-1] == (integrity.MIN_VIDEO_BYTES, True, False)


class TestJsonXlsxKind:
    def test_validate_json(self, tmp_path):
        assert integrity.validate_json(tmp_path / "nope.json") == (False, "文件不存在")
        p = tmp_path / "a.json"
        p.write_text("{}", encoding="utf-8")
        ok, why = integrity.validate_json(p)
        assert ok is False and "体积过小" in why
        p.write_text('{"a": 1, "b": 2}', encoding="utf-8")
        assert integrity.validate_json(p) == (True, "")
        assert integrity.validate_json(p, required=["a", "b"]) == (True, "")
        ok, why = integrity.validate_json(p, required=["a", "c"])
        assert ok is False and "缺少字段 c" in why
        p.write_text("[1, 2, 3, 4]", encoding="utf-8")
        ok, why = integrity.validate_json(p, required=["a"])
        assert ok is False and "缺少字段 a" in why
        p.write_text("{bad json!!!!!!", encoding="utf-8")
        ok, why = integrity.validate_json(p)
        assert ok is False and "JSON 解析失败" in why

    def test_validate_xlsx(self, tmp_path, monkeypatch):
        assert integrity.validate_xlsx(tmp_path / "nope.xlsx") == (False, "文件不存在")
        bad = tmp_path / "bad.xlsx"
        bad.write_bytes(b"not an xlsx")
        ok, why = integrity.validate_xlsx(bad)
        assert ok is False and "无法打开" in why
        openpyxl = pytest.importorskip("openpyxl")
        wb = openpyxl.Workbook()
        wb.active["A1"] = "x"
        good = tmp_path / "good.xlsx"
        wb.save(good)
        assert integrity.validate_xlsx(good) == (True, "")

        class _EmptyWB:
            sheetnames = []

            def close(self):
                pass

        monkeypatch.setitem(sys.modules, "openpyxl",
                            types.SimpleNamespace(load_workbook=lambda *a, **k: _EmptyWB()))
        ok2, why2 = integrity.validate_xlsx(good)
        assert ok2 is False and "没有任何工作表" in why2

    def test_kind_of(self):
        assert integrity.kind_of("a.b.png") == "image"
        assert integrity.kind_of("A.JPG") == "image"
        assert integrity.kind_of("x.webp") == "image"
        assert integrity.kind_of("a.mp3") == "audio" and integrity.kind_of("a.wav") == "audio"
        assert integrity.kind_of("a.m4a") == "audio" and integrity.kind_of("a.aac") == "audio"
        assert integrity.kind_of("a.mp4") == "video" and integrity.kind_of("a.mov") == "video"
        assert integrity.kind_of("a.mkv") == "video"
        assert integrity.kind_of("a.json") == "json" and integrity.kind_of("a.xlsx") == "xlsx"
        assert integrity.kind_of("a.srt") == "text" and integrity.kind_of("a.txt") == "text"
        assert integrity.kind_of("a.md") == "text"
        assert integrity.kind_of("a.unknown") == "unknown" and integrity.kind_of("noext") == "unknown"


class TestValidateDispatchAndScan:
    def test_validate_dispatch(self, tmp_path, monkeypatch):
        seen = {}

        def make(name):
            def fn(path, **kw):
                seen[name] = (str(path), kw)
                return (True, "ok")
            return fn

        for kind in ("image", "audio", "video", "json", "xlsx"):
            monkeypatch.setattr(integrity, f"validate_{kind}", make(kind))
        suffixes = {"image": "png", "audio": "mp3", "video": "mp4", "json": "json", "xlsx": "xlsx"}
        for kind, suffix in suffixes.items():
            assert integrity.validate(f"x.{suffix}", X=1) == (True, "ok")
            assert seen[kind] == (f"x.{suffix}", {"X": 1})
        # kind 覆盖扩展名
        assert integrity.validate("x.bin", kind="json") == (True, "ok")
        # text 与 unknown
        missing = tmp_path / "nope"
        assert integrity.validate(missing) == (False, "文件不存在")
        t = tmp_path / "a.srt"
        t.write_text("", encoding="utf-8")
        assert integrity.validate(t) == (False, "空文件")
        t.write_text("hello", encoding="utf-8")
        assert integrity.validate(t) == (True, "")
        u = tmp_path / "u.bin"
        u.write_bytes(b"x")
        assert integrity.validate(u) == (True, "")
        u.write_bytes(b"")
        assert integrity.validate(u) == (False, "空文件")
        assert integrity.validate(tmp_path / "missing.bin") == (False, "文件不存在")

    def test_scan(self, tmp_path):
        root = tmp_path / "root"
        (root / "sub").mkdir(parents=True)
        _png(root / "good.png")
        (root / "bad.png").write_bytes(b"x" * 10)
        (root / "a.json").write_text('{"a": 1}', encoding="utf-8")
        (root / "bad.json").write_text("{bad json!!!", encoding="utf-8")
        (root / "skip.tmp").write_bytes(b"x" * 10)
        (root / "sub" / "n.txt").write_text("hello", encoding="utf-8")
        (root / "sub" / "note.unknown").write_bytes(b"x")
        (root / "adir").mkdir()

        good, bad = integrity.scan(root)
        gnames = {p.name for p in good}
        bnames = {p.name for p, _ in bad}
        assert gnames == {"good.png", "a.json", "n.txt", "note.unknown"}
        assert bnames == {"bad.png", "bad.json"}
        assert all(not p.is_dir() for p in good)

        good2, bad2 = integrity.scan(root, kinds=["json"])
        assert {p.name for p in good2} == {"a.json"} and [p.name for p, _ in bad2] == ["bad.json"]
        assert integrity.scan(tmp_path / "missing") == ([], [])
