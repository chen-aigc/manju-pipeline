# -*- coding: utf-8 -*-
"""电台插件单元测试（radio/simple.py）。

覆盖：
    _ffmpeg / _ffprobe 的各级查找回退、probe_duration 的成功与失败分支、
    SimpleRadio 的 TTS / 静音 / 音乐 / 音效分支、BGM 叠加成功与失败、
    srt 时间格式与字幕写入、以及 ManualRadio 的人工脚本导出。

全部离线：子进程（ffmpeg/ffprobe）用假 runner 替代，文件只写 tmp_path。
"""
import subprocess
import sys
from pathlib import Path

import pytest

from manju import config, tts
from manju.core.extensions import RadioScript
from manju.plugins import base
from manju.plugins.radio import simple


# --------------------------------------------------------------------------- 假实现
class _MissingPath:
    """让「常见安装位置」一律不存在，避免测试结果依赖开发机是否装了 ffmpeg。"""

    def __init__(self, *args, **kwargs):
        pass

    @property
    def parent(self):
        return self

    def exists(self):
        return False

    def glob(self, pattern):
        return []

    def __truediv__(self, other):
        return self


class _ConventionalPath:
    """只让 C:\\ffmpeg\\bin\\ffmpeg.exe 这个常见位置“存在”，用来覆盖兜底分支。"""

    def __init__(self, value=""):
        self.value = str(value)

    @property
    def parent(self):
        return self

    def exists(self):
        return self.value == r"C:\ffmpeg\bin\ffmpeg.exe"

    def glob(self, pattern):
        return []

    def __truediv__(self, other):
        return _ConventionalPath(self.value + "/" + str(other))


def _fake_runner(record=None, duration=3.0, failures=(), no_output=(), probe=None):
    """构造假的 subprocess.run。

    按命令内容分流：
        ffprobe 查询        → 用固定时长填 stdout
        integrity 的 -i 探测 → 返回带 Duration / Audio 的假 stderr
        ffmpeg 转码/混音     → 写出假的输出文件（或按 markers 模拟失败）
    """
    def run(cmd, **kwargs):
        cmd = [str(c) for c in cmd]
        if record is not None:
            record.append(cmd)
        joined = " ".join(cmd)
        exe = Path(cmd[0]).name.lower()

        if "ffprobe" in exe:
            return subprocess.CompletedProcess(
                cmd, 0, stdout=f"{duration}\n", stderr="")

        if "-hide_banner" in cmd:
            # integrity.validate_media 靠这段文本判断「有流、有时长」
            text = probe or (
                f"Duration: 00:00:{duration:06.3f}, start: 0.000000, bitrate: 128 kb/s\n"
                "Stream #0:0: Audio: mp3, 44100 Hz, mono, 128 kb/s\n"
            )
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr=text)

        for marker in failures:
            if marker in joined:
                return subprocess.CompletedProcess(
                    cmd, 1, stdout="", stderr="模拟的 ffmpeg 失败")

        for marker in no_output:
            if marker in joined:
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        out = Path(cmd[-1])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"ID3" + b"\x00" * 4096)
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    return run


class _FakeTTS:
    """按 out_path 落一个假 mp3 的 TTS 替身。"""

    def __init__(self, out_path, duration=2.0, create=True, result_path=None,
                 exc=None, size=4096):
        self.out_path = Path(out_path) if out_path else None
        self.duration = duration
        self.create = create
        self.result_path = Path(result_path) if result_path else None
        self.exc = exc
        self.size = size
        self.calls = []

    def synthesize(self, text, voice=None, **kwargs):
        self.calls.append((text, voice))
        if self.exc is not None:
            raise self.exc
        if self.create and self.out_path is not None:
            self.out_path.write_bytes(b"ID3" + b"\x00" * self.size)
        path = self.result_path if self.result_path is not None else self.out_path
        return base.TTSResult(path=path, duration=self.duration)


@pytest.fixture
def ffmpeg(monkeypatch):
    """把 simple 与 integrity 用到的 ffmpeg/ffprobe 子进程全部换成假实现。"""
    calls = []

    def install(**kwargs):
        monkeypatch.setattr(simple, "_ffmpeg", lambda: "ffmpeg")
        monkeypatch.setattr(simple, "_ffprobe", lambda: "ffprobe")
        # integrity._probe 会走 tts.ffmpeg_path；直接固定成字面量，免得真的去找二进制
        monkeypatch.setattr(tts, "ffmpeg_path", lambda: "ffmpeg")
        monkeypatch.setattr(simple.subprocess, "run", _fake_runner(record=calls, **kwargs))
        return calls

    return install


def _install_tts(monkeypatch, duration=2.0, create=True, result_path=None,
                 exc=None, size=4096):
    """让 _get_tts 每次通过 registry.make 新建替身（模拟真实的 out_path 注入）。"""
    created = []

    def make_tts(kind, name=None, cfg=None):
        inst = _FakeTTS(cfg.get("out_path") if cfg else None, duration=duration,
                        create=create, result_path=result_path, exc=exc, size=size)
        created.append(inst)
        return inst

    monkeypatch.setattr(simple.registry, "load_all", lambda: None)
    monkeypatch.setattr(simple.registry, "make", make_tts)
    return created


# --------------------------------------------------------------------------- 可执行文件查找
class TestFindExecutables:
    def test_ffmpeg_prefers_config_when_exists(self, monkeypatch, tmp_path):
        exe = tmp_path / "ffmpeg.exe"
        exe.write_bytes(b"x")
        monkeypatch.setattr(config, "FFMPEG_EXE", str(exe))
        assert simple._ffmpeg() == str(exe)

    def test_ffmpeg_falls_back_to_which(self, monkeypatch):
        monkeypatch.setattr(config, "FFMPEG_EXE", "")
        monkeypatch.setattr(simple.shutil, "which",
                            lambda name: "which-ffmpeg" if name == "ffmpeg" else None)
        assert simple._ffmpeg() == "which-ffmpeg"

    def test_ffmpeg_falls_back_to_winget_packages(self, monkeypatch, tmp_path):
        # PATH 没刷新时也要能找到 WinGet 装好的 ffmpeg
        monkeypatch.setattr(config, "FFMPEG_EXE", "")
        monkeypatch.setattr(simple.shutil, "which", lambda name: None)
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
        exe = (tmp_path / "Microsoft" / "WinGet" / "Packages"
               / "Gyan.FFmpeg_test" / "bin" / "ffmpeg.exe")
        exe.parent.mkdir(parents=True)
        exe.write_bytes(b"x")
        assert simple._ffmpeg() == str(exe)

    def test_ffmpeg_falls_back_to_common_install_location(self, monkeypatch, tmp_path):
        monkeypatch.setattr(config, "FFMPEG_EXE", "")
        monkeypatch.setattr(simple.shutil, "which", lambda name: None)
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
        monkeypatch.setattr(simple, "Path", _ConventionalPath)
        assert simple._ffmpeg() == r"C:\ffmpeg\bin\ffmpeg.exe"

    def test_ffmpeg_missing_everywhere_returns_empty(self, monkeypatch, tmp_path):
        monkeypatch.setattr(config, "FFMPEG_EXE", "")
        monkeypatch.setattr(simple.shutil, "which", lambda name: None)
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
        monkeypatch.setattr(simple, "Path", _MissingPath)
        assert simple._ffmpeg() == ""

    def test_ffprobe_prefers_config_when_exists(self, monkeypatch, tmp_path):
        exe = tmp_path / "ffprobe.exe"
        exe.write_bytes(b"x")
        monkeypatch.setattr(config, "FFPROBE_EXE", str(exe))
        assert simple._ffprobe() == str(exe)

    def test_ffprobe_prefers_sibling_of_ffmpeg(self, monkeypatch, tmp_path):
        ffmpeg_exe = tmp_path / "ffmpeg.exe"
        ffmpeg_exe.write_bytes(b"x")
        name = "ffprobe.exe" if sys.platform == "win32" else "ffprobe"
        probe_exe = tmp_path / name
        probe_exe.write_bytes(b"x")
        monkeypatch.setattr(config, "FFPROBE_EXE", "")
        monkeypatch.setattr(simple, "_ffmpeg", lambda: str(ffmpeg_exe))
        assert simple._ffprobe() == str(probe_exe)

    def test_ffprobe_falls_back_to_which(self, monkeypatch):
        monkeypatch.setattr(config, "FFPROBE_EXE", "")
        monkeypatch.setattr(simple, "_ffmpeg", lambda: "")
        monkeypatch.setattr(simple.shutil, "which",
                            lambda name: "which-ffprobe" if name == "ffprobe" else None)
        assert simple._ffprobe() == "which-ffprobe"

    def test_ffprobe_missing_everywhere_returns_empty(self, monkeypatch, tmp_path):
        ffmpeg_exe = tmp_path / "ffmpeg.exe"
        ffmpeg_exe.write_bytes(b"x")
        monkeypatch.setattr(config, "FFPROBE_EXE", "")
        monkeypatch.setattr(simple, "_ffmpeg", lambda: str(ffmpeg_exe))
        monkeypatch.setattr(simple.shutil, "which", lambda name: None)
        assert simple._ffprobe() == ""


# --------------------------------------------------------------------------- probe_duration
class TestProbeDuration:
    def test_no_ffprobe_returns_zero(self, monkeypatch):
        monkeypatch.setattr(simple, "_ffprobe", lambda: "")
        assert simple.probe_duration("whatever.mp3") == 0.0

    def test_success_parses_duration(self, monkeypatch):
        seen = {}

        def run(cmd, **kwargs):
            seen["cmd"] = cmd
            seen["kwargs"] = kwargs
            return subprocess.CompletedProcess(cmd, 0, stdout="12.34\n", stderr="")

        monkeypatch.setattr(simple, "_ffprobe", lambda: "ffprobe")
        monkeypatch.setattr(simple.subprocess, "run", run)
        assert simple.probe_duration("a.mp3") == 12.34
        assert seen["cmd"][0] == "ffprobe"
        assert "-show_entries" in seen["cmd"]
        assert seen["kwargs"]["timeout"] == 20

    def test_empty_stdout_returns_zero(self, monkeypatch):
        monkeypatch.setattr(simple, "_ffprobe", lambda: "ffprobe")
        monkeypatch.setattr(
            simple.subprocess, "run",
            lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, stdout="  \n", stderr=""))
        assert simple.probe_duration("a.mp3") == 0.0

    def test_nonzero_returncode_returns_zero(self, monkeypatch):
        monkeypatch.setattr(simple, "_ffprobe", lambda: "ffprobe")
        monkeypatch.setattr(
            simple.subprocess, "run",
            lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, stdout="5.0", stderr="bad"))
        assert simple.probe_duration("a.mp3") == 0.0

    def test_bad_float_returns_zero(self, monkeypatch):
        monkeypatch.setattr(simple, "_ffprobe", lambda: "ffprobe")
        monkeypatch.setattr(
            simple.subprocess, "run",
            lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, stdout="not-a-number", stderr=""))
        assert simple.probe_duration("a.mp3") == 0.0

    def test_timeout_returns_zero(self, monkeypatch):
        def run(cmd, **kwargs):
            raise subprocess.TimeoutExpired(cmd, 20)

        monkeypatch.setattr(simple, "_ffprobe", lambda: "ffprobe")
        monkeypatch.setattr(simple.subprocess, "run", run)
        assert simple.probe_duration("a.mp3") == 0.0


# --------------------------------------------------------------------------- SimpleRadio 基础
class TestSimpleRadioBasics:
    def test_available_tracks_ffmpeg(self, monkeypatch):
        monkeypatch.setattr(simple, "_ffmpeg", lambda: "ffmpeg")
        assert simple.SimpleRadio().available() is True
        monkeypatch.setattr(simple, "_ffmpeg", lambda: "")
        assert simple.SimpleRadio().available() is False

    def test_get_tts_returns_injected_instance(self):
        sentinel = object()
        radio = simple.SimpleRadio(tts=sentinel)
        assert radio._get_tts("x.mp3") is sentinel

    def test_get_tts_prefers_registry_make_with_out_path(self, monkeypatch, tmp_path):
        sentinel = object()
        seen = {}

        def make(kind, name=None, cfg=None):
            seen["args"] = (kind, name, cfg)
            return sentinel

        monkeypatch.setattr(simple.registry, "load_all", lambda: None)
        monkeypatch.setattr(simple.registry, "make", make)
        out = tmp_path / "seg.mp3"
        assert simple.SimpleRadio()._get_tts(out) is sentinel
        assert seen["args"] == ("tts", None, {"out_path": str(out)})

    def test_get_tts_without_out_path_passes_empty_config(self, monkeypatch):
        sentinel = object()
        seen = {}

        def make(kind, name=None, cfg=None):
            seen["cfg"] = cfg
            return sentinel

        monkeypatch.setattr(simple.registry, "load_all", lambda: None)
        monkeypatch.setattr(simple.registry, "make", make)
        assert simple.SimpleRadio()._get_tts(None) is sentinel
        assert seen["cfg"] == {}

    def test_get_tts_falls_back_to_pick_when_make_fails(self, monkeypatch):
        sentinel = object()

        def make(kind, name=None, cfg=None):
            raise RuntimeError("配置的 TTS 不可用")

        monkeypatch.setattr(simple.registry, "load_all", lambda: None)
        monkeypatch.setattr(simple.registry, "make", make)
        monkeypatch.setattr(simple.registry, "pick", lambda kind: sentinel)
        assert simple.SimpleRadio()._get_tts("x.mp3") is sentinel

    def test_get_tts_raises_provider_error_when_nothing_available(self, monkeypatch):
        def make(kind, name=None, cfg=None):
            raise RuntimeError("配置的 TTS 不可用")

        def pick(kind):
            raise RuntimeError("类别 tts 没有可用插件")

        monkeypatch.setattr(simple.registry, "load_all", lambda: None)
        monkeypatch.setattr(simple.registry, "make", make)
        monkeypatch.setattr(simple.registry, "pick", pick)
        with pytest.raises(base.ProviderError, match="没有可用的 TTS 插件") as ei:
            simple.SimpleRadio()._get_tts("x.mp3")
        assert ei.value.provider == "simple"


# --------------------------------------------------------------------------- SimpleRadio.render
class TestSimpleRadioRender:
    def test_render_full_flow(self, monkeypatch, ffmpeg, tmp_path):
        calls = ffmpeg()
        created = _install_tts(monkeypatch, duration=2.0)
        out_dir = tmp_path / "radio_out"

        music = tmp_path / "music.mp3"
        music.write_bytes(b"ID3" + b"\x00" * 2048)
        bgm = tmp_path / "bgm.mp3"
        bgm.write_bytes(b"ID3" + b"\x00" * 2048)
        missing_music = tmp_path / "missing.mp3"

        script = RadioScript(
            title="夜话", host="阿明", voice="v1", bgm=str(bgm), bgm_volume=0.3)
        script.add("speech", "你好，世界")
        script.add("speech", "   ")                      # 空文本 → skip
        script.add("speech", "第二段", voice="v2")
        script.add("silence", duration=1.2)
        script.add("music", music=str(music))
        script.add("music", music=str(missing_music))   # 不存在 → skip
        script.add("sfx", notes="锣声")                  # 暂未实现 → skip

        res = simple.SimpleRadio().render(script, out_dir)

        # 两段口播各自新建了 TTS 实例，且 voice 优先取段落自己的
        assert len(created) == 2
        assert created[0].calls == [("你好，世界", "v1")]
        assert created[1].calls == [("第二段", "v2")]

        assert res.audio == out_dir / "full.mp3"
        assert res.audio.exists()
        assert res.subtitle == out_dir / "夜话.srt"
        assert res.subtitle.exists()
        assert res.duration == 3.0                       # 来自假 ffprobe
        assert res.cost.amount_si == 0
        assert [s["kind"] for s in res.segments] == [
            "speech", "skip", "speech", "silence", "music", "skip", "skip"]
        assert res.segments[0]["start"] == 0.0
        assert res.segments[0]["duration"] == 2.0
        assert res.segments[0]["text"] == "你好，世界"
        assert res.segments[1]["reason"] == "空文本"
        assert res.segments[2]["start"] == 2.0
        assert res.segments[3]["start"] == 4.0
        assert res.segments[3]["duration"] == 1.2
        assert res.segments[4]["start"] == 5.2
        assert res.segments[5]["reason"].startswith("music 文件不存在")
        assert res.segments[6]["reason"] == "音效暂未实现"

        # 中间产物在：拼接清单、纯口播、BGM 版
        assert (out_dir / "concat.txt").exists()
        assert (out_dir / "voice.mp3").exists()
        concat = (out_dir / "concat.txt").read_text(encoding="utf-8")
        assert "seg_000.mp3" in concat and "seg_003.mp3" in concat
        assert music.as_posix() in concat
        # 静音段真的走了 ffmpeg 的 anullsrc
        assert any("anullsrc" in " ".join(c) for c in calls)
        # BGM 叠加时音量做了 0.30 的格式化，结果用的是 full.mp3
        assert any("volume=0.30" in " ".join(c) for c in calls)

        srt = res.subtitle.read_text(encoding="utf-8")
        assert srt.splitlines()[:3] == [
            "1", "00:00:00,000 --> 00:00:02,000", "你好，世界"]
        assert "2\n00:00:02,000 --> 00:00:04,000\n第二段" in srt

    def test_render_without_bgm_uses_plain_voice(self, monkeypatch, ffmpeg, tmp_path):
        calls = ffmpeg()
        _install_tts(monkeypatch, duration=2.0)
        script = RadioScript(title="无垫乐")
        script.add("speech", "只说话")
        out_dir = tmp_path / "out"

        res = simple.SimpleRadio().render(script, out_dir)

        assert res.audio == out_dir / "voice.mp3"
        assert not (out_dir / "full.mp3").exists()
        assert not any("amix" in " ".join(c) for c in calls)

    def test_render_missing_bgm_file_is_ignored(self, monkeypatch, ffmpeg, tmp_path):
        ffmpeg()
        _install_tts(monkeypatch, duration=2.0)
        script = RadioScript(title="缺垫乐", bgm=str(tmp_path / "nope.mp3"))
        script.add("speech", "只说话")
        out_dir = tmp_path / "out"

        res = simple.SimpleRadio().render(script, out_dir)

        assert res.audio == out_dir / "voice.mp3"
        assert res.subtitle.name == "缺垫乐.srt"

    def test_render_bgm_overlay_failure_keeps_voice(self, monkeypatch, ffmpeg, tmp_path, capsys):
        calls = ffmpeg(failures=("amix",))
        _install_tts(monkeypatch, duration=2.0)
        bgm = tmp_path / "bgm.mp3"
        bgm.write_bytes(b"ID3" + b"\x00" * 2048)
        script = RadioScript(title="垫乐失败", bgm=str(bgm))
        script.add("speech", "只说话")
        out_dir = tmp_path / "out"

        res = simple.SimpleRadio().render(script, out_dir)

        assert res.audio == out_dir / "voice.mp3"
        assert "BGM 叠加失败" in capsys.readouterr().out
        assert any("amix" in " ".join(c) for c in calls)

    def test_render_bgm_volume_is_clamped(self, monkeypatch, ffmpeg, tmp_path):
        calls = ffmpeg()
        _install_tts(monkeypatch, duration=2.0)
        bgm = tmp_path / "bgm.mp3"
        bgm.write_bytes(b"ID3" + b"\x00" * 2048)
        script = RadioScript(title="音量", bgm=str(bgm), bgm_volume=5.0)
        script.add("speech", "只说话")

        res = simple.SimpleRadio().render(script, tmp_path / "out")

        assert res.audio.name == "full.mp3"
        assert any("volume=1.00" in " ".join(c) for c in calls)

    def test_render_speech_duration_falls_back_to_probe(self, monkeypatch, ffmpeg, tmp_path):
        # TTS 返回的 duration=0 时要用 ffprobe 兜底
        ffmpeg(duration=2.5)
        _install_tts(monkeypatch, duration=0)
        script = RadioScript(title="探测")
        script.add("speech", "时长靠探测")
        out_dir = tmp_path / "out"

        res = simple.SimpleRadio().render(script, out_dir)

        assert res.segments[0]["duration"] == 2.5
        assert res.duration == 2.5

    def test_render_requires_ffmpeg(self, monkeypatch, tmp_path):
        monkeypatch.setattr(simple, "_ffmpeg", lambda: "")
        out_dir = tmp_path / "out"
        script = RadioScript(title="无 ffmpeg")
        script.add("speech", "你好")
        with pytest.raises(base.ProviderError, match="ffmpeg 未安装") as ei:
            simple.SimpleRadio().render(script, out_dir)
        assert ei.value.provider == "simple"
        assert not out_dir.exists()        # 没 ffmpeg 就不该先建目录

    def test_render_no_usable_segment_raises(self, monkeypatch, ffmpeg, tmp_path):
        ffmpeg()
        script = RadioScript(title="空节目")
        script.add("speech", "   ")
        script.add("sfx")
        script.add("music", music=str(tmp_path / "nope.mp3"))
        with pytest.raises(base.ProviderError, match="没有任何可用的音频片段"):
            simple.SimpleRadio().render(script, tmp_path / "out")

    def test_render_tts_exception_wrapped(self, monkeypatch, ffmpeg, tmp_path):
        ffmpeg()
        _install_tts(monkeypatch, exc=RuntimeError("网络断开"))
        script = RadioScript(title="TTS 挂了")
        script.add("speech", "你好")
        with pytest.raises(base.ProviderError, match="第 0 段 TTS 失败") as ei:
            simple.SimpleRadio().render(script, tmp_path / "out")
        assert ei.value.provider == "simple"

    def test_render_tts_missing_output_raises(self, monkeypatch, ffmpeg, tmp_path):
        ffmpeg()
        _install_tts(monkeypatch, create=False, result_path=tmp_path / "ghost.mp3")
        script = RadioScript(title="没生成")
        script.add("speech", "你好")
        with pytest.raises(base.ProviderError, match="第 0 段音频文件未生成"):
            simple.SimpleRadio().render(script, tmp_path / "out")

    def test_render_tts_invalid_audio_raises(self, monkeypatch, ffmpeg, tmp_path):
        ffmpeg()
        # 只写 10 字节，低于 integrity.MIN_AUDIO_BYTES，应当被判为无效
        _install_tts(monkeypatch, size=10)
        script = RadioScript(title="坏音频")
        script.add("speech", "你好")
        with pytest.raises(base.ProviderError, match="第 0 段音频校验失败"):
            simple.SimpleRadio().render(script, tmp_path / "out")

    def test_render_concat_failure_raises(self, monkeypatch, ffmpeg, tmp_path):
        ffmpeg(failures=("-f concat",))
        _install_tts(monkeypatch, duration=2.0)
        script = RadioScript(title="拼接失败")
        script.add("speech", "你好")
        with pytest.raises(base.ProviderError, match="音频拼接失败") as ei:
            simple.SimpleRadio().render(script, tmp_path / "out")
        assert ei.value.provider == "simple"

    def test_render_final_validation_failure_raises(self, monkeypatch, ffmpeg, tmp_path):
        ffmpeg()
        _install_tts(monkeypatch, duration=2.0)
        real = simple.integrity.validate_audio
        calls = {"n": 0}

        def validate(path, *args, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                return real(path, *args, **kwargs)
            return False, "模拟的输出损坏"

        monkeypatch.setattr(simple.integrity, "validate_audio", validate)
        script = RadioScript(title="输出坏了")
        script.add("speech", "你好")
        with pytest.raises(base.ProviderError, match="输出音频校验失败"):
            simple.SimpleRadio().render(script, tmp_path / "out")
        assert calls["n"] == 2


# --------------------------------------------------------------------------- srt
class TestSrt:
    @pytest.mark.parametrize("sec,expected", [
        (0, "00:00:00,000"),
        (1.5, "00:00:01,500"),
        (59.25, "00:00:59,250"),
        (3661.25, "01:01:01,250"),
        (36000, "10:00:00,000"),
    ])
    def test_srt_time(self, sec, expected):
        assert simple._srt_time(sec) == expected

    def test_write_srt_skips_non_speech_and_defaults(self, tmp_path):
        target = tmp_path / "out.srt"
        simple.SimpleRadio._write_srt(target, [
            {"index": 0, "kind": "music", "start": 0, "duration": 5},
            {"index": 1, "kind": "speech", "start": 1.25, "duration": 0.5, "text": "第一句"},
            {"index": 2, "kind": "silence"},
            {"index": 3, "kind": "speech"},       # 缺字段时全部走默认值
        ])
        text = target.read_text(encoding="utf-8")
        assert text == (
            "1\n00:00:01,250 --> 00:00:01,750\n第一句\n\n"
            "2\n00:00:00,000 --> 00:00:00,000\n\n"
        ), "非 speech 段被跳过；缺 start/duration/text 时按 0/0/空串处理"


# --------------------------------------------------------------------------- ManualRadio
class TestManualRadio:
    def test_available_and_render_exports_script_and_json(self, tmp_path):
        out_dir = tmp_path / "manual_out"
        script = RadioScript(title="人工电台", host="阿明")
        script.add("speech", "第一段口播")
        script.add("silence", duration=2.0)
        script.add("music", music="bgm.mp3")
        script.add("sfx", notes="锣声")
        script.add("sfx")                              # 未指定音效

        radio = simple.ManualRadio()
        assert radio.available() is True
        res = radio.render(script, out_dir)

        assert res.audio is None
        assert res.subtitle is None
        assert res.cost.amount_si == 0
        assert res.segments == [{"note": "人工处理，见 脚本.txt"}]
        # 5 字口播 / 4 + 2 秒静音 = 3.25
        assert res.duration == pytest.approx(3.25)

        text = (out_dir / "脚本.txt").read_text(encoding="utf-8")
        assert "人工电台" in text
        assert "主播：阿明" in text
        assert "[000] 口播：" in text and "第一段口播" in text
        assert "[001] 静音 2.0 秒" in text
        assert "[002] 垫乐：bgm.mp3" in text
        assert "[003] 音效：锣声" in text
        assert "[004] 音效：未指定" in text

        import json
        data = json.loads((out_dir / "script.json").read_text(encoding="utf-8"))
        assert data == script.to_dict()
        assert data["title"] == "人工电台"
        assert len(data["segments"]) == 5

    def test_render_unnamed_empty_script(self, tmp_path):
        out_dir = tmp_path / "nested" / "out"
        res = simple.ManualRadio().render(RadioScript(), out_dir)

        assert res.duration == 0.0
        text = (out_dir / "脚本.txt").read_text(encoding="utf-8")
        lines = text.splitlines()
        assert lines[0] == "=" * 60
        assert lines[1] == "（未命名电台）"
        assert lines[2] == "=" * 60
        assert "主播：" not in text
        assert (out_dir / "script.json").exists()
