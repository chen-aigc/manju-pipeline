# -*- coding: utf-8 -*-
"""人工剪辑与 BGM 插件单元测试。

覆盖：
    edit/manual.py  —— 素材包导出、人工成片回收、half_auto 初剪分支；
    bgm/none.py     —— none / manual / library 三个实现；
    bgm/synth.py    —— 编排成功、空计划、编排异常。

全部离线：make_shot_clip、build_bgm_plan、render_bgm_track 以及 integrity 的
ffmpeg 探测全部 mock，文件只写 tmp_path。
"""
import subprocess
from pathlib import Path

import pytest

from manju import config, tts, video
from manju.plugins import base
from manju.plugins.bgm import none as bgm_none
from manju.plugins.bgm import synth as bgm_synth
from manju.plugins.edit import auto_cut
from manju.plugins.edit import manual as manual_edit


# --------------------------------------------------------------------------- 假实现
def _fake_run(record=None, valid_video=True):
    """只服务 integrity.validate_video 的假 subprocess.run。"""
    def run(cmd, **kwargs):
        cmd = [str(c) for c in cmd]
        if record is not None:
            record.append(cmd)
        if "-hide_banner" in cmd:
            if valid_video:
                text = (
                    "Duration: 00:00:04.00, start: 0.000000, bitrate: 100 kb/s\n"
                    "Stream #0:0: Video: h264, yuv420p, 1080x1920\n"
                    "Stream #0:1: Audio: aac, 44100 Hz\n"
                )
            else:
                text = "Duration: N/A, start: 0.0\n"
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr=text)
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    return run


@pytest.fixture
def video_probe(monkeypatch):
    """把 integrity.validate_video 的 ffmpeg 探测换成假实现，返回调用记录。"""
    calls = []

    def install(valid_video=True):
        monkeypatch.setattr(tts, "ffmpeg_path", lambda: "ffmpeg")
        monkeypatch.setattr(subprocess, "run", _fake_run(record=calls, valid_video=valid_video))
        return calls

    return install


def _chapter(tmp_path, name="chapter_002"):
    """建一个带 images 的临时集目录。"""
    ch = tmp_path / name
    (ch / "images").mkdir(parents=True, exist_ok=True)
    return ch


# --------------------------------------------------------------------------- ManualEdit 基础
class TestManualEditBasics:
    def test_available_and_cost(self):
        inst = manual_edit.ManualEdit()
        assert inst.available() is True
        assert inst.cost_estimate() == 0

    @pytest.mark.parametrize("name,expected", [
        ("chapter_007", 7),
        ("chapter_000", 0),
        ("chapter_x", 1),
        ("不是章节目录", 1),
    ])
    def test_chapter_no(self, tmp_path, name, expected):
        assert manual_edit.ManualEdit._chapter_no(tmp_path / name) == expected

    def test_find_final_no_manual_dir(self, tmp_path):
        assert manual_edit.ManualEdit()._find_final(tmp_path / "chapter_001") is None

    def test_find_final_skips_invalid_and_tries_aliases(self, video_probe, tmp_path):
        video_probe()                       # final.mp4 体积太小会被直接判坏，无需探测
        ch = _chapter(tmp_path)
        manual = ch / "manual"
        manual.mkdir()
        (manual / "final.mp4").write_bytes(b"0" * 100)          # 低于 MIN_VIDEO_BYTES
        valid = manual / "成片.mp4"
        valid.write_bytes(b"0" * 5000)
        assert manual_edit.ManualEdit()._find_final(ch) == valid

    def test_find_final_rejects_bad_probe(self, video_probe, tmp_path):
        video_probe(valid_video=False)
        ch = _chapter(tmp_path)
        manual = ch / "manual"
        manual.mkdir()
        (manual / "final.mp4").write_bytes(b"0" * 5000)
        assert manual_edit.ManualEdit()._find_final(ch) is None


# --------------------------------------------------------------------------- ManualEdit.build：回收成片
class TestManualEditFinal:
    @pytest.mark.parametrize("pack_exists", [True, False])
    def test_build_reuses_final_video(self, video_probe, tmp_path, pack_exists):
        video_probe()
        ch = _chapter(tmp_path, "chapter_005")
        manual = ch / "manual"
        manual.mkdir()
        final = manual / "final.mp4"
        final.write_bytes(b"manual-final" * 1000)
        pack = ch / "pack"
        if pack_exists:
            pack.mkdir()

        res = manual_edit.ManualEdit().build(ch, [], None, None, None)

        out = ch / "chapter_005.mp4"
        assert res.video == out
        assert out.exists()
        assert out.read_bytes() == final.read_bytes()
        # 素材包目录存在才回传，不存在不能凭空造出来
        assert res.pack_dir == (pack if pack_exists else None)
        assert res.cost.amount_si == 0
        assert res.elapsed >= 0
        # 已有成片时不应该再导出素材包
        assert not (pack / "README.txt").exists()


# --------------------------------------------------------------------------- ManualEdit.build：导出素材包
class TestManualEditPack:
    def test_build_exports_pack_and_timeline(self, video_probe, monkeypatch, tmp_path, capsys):
        video_probe()
        ch = _chapter(tmp_path, "chapter_002")
        for idx in (1, 3, 4, 5):
            (ch / "images" / f"shot_{idx:02d}.png").write_bytes(b"\x89PNG")

        clip_calls = []

        def fake_make_shot_clip(image_path, duration, out_path, sub=None, **kwargs):
            clip_calls.append({
                "image": Path(image_path), "duration": duration,
                "out": Path(out_path), "sub": sub,
            })
            if Path(image_path).name == "shot_04.png":
                raise RuntimeError("模拟编码失败")
            Path(out_path).parent.mkdir(parents=True, exist_ok=True)
            Path(out_path).write_bytes(b"clip")
            return Path(out_path)

        monkeypatch.setattr(video, "make_shot_clip", fake_make_shot_clip)

        voice_src = tmp_path / "voice_src.mp3"
        voice_src.write_bytes(b"voice")
        bgm_src = tmp_path / "bgm_src.mp3"
        bgm_src.write_bytes(b"bgm")
        srt_src = tmp_path / "subs_src.srt"
        srt_src.write_text("1\n00:00:00,000 --> 00:00:01,000\n你好\n", encoding="utf-8")

        shots = [
            {"index": 1, "_duration": 2.0, "shot_type": "特写", "sub_shots": [
                {"index": 1, "duration": 1.5, "display": "你好,世界"},
                {"index": 2, "duration": 0.5, "display": "第二句"},
            ]},
            # 没有图片的镜头只跳过出片，时间线仍按脚本导出
            {"index": 2, "_duration": 1.0, "shot_type": "空镜", "sub_shots": [
                {"index": 3, "duration": 2.0, "display": "缺图也进时间线"},
            ]},
            # 没有 _duration、没有 sub_shots：时长默认 2.0，sub 传空字典
            {"index": 3, "shot_type": "远景", "sub_shots": []},
            # 时长小于 0.5 会被夹到 0.5，且编码失败要被吞掉继续后面的镜头
            {"index": 4, "_duration": 0.1, "shot_type": "死物", "sub_shots": [
                {"index": 5, "duration": 1.0, "display": "导出失败"},
            ]},
            # 没有 sub_shots 键，且 _duration 是字符串
            {"index": 5, "_duration": "1.25", "shot_type": "特写"},
        ]

        res = manual_edit.ManualEdit().build(ch, shots, voice_src, bgm_src, srt_src)

        pack = ch / "pack"
        assert res.video is None
        assert res.pack_dir == pack
        assert res.cost.amount_si == 0

        # 出片：缺图的 2 被跳过；4 抛错；其余按顺序调用
        assert [c["image"].name for c in clip_calls] == [
            "shot_01.png", "shot_03.png", "shot_04.png", "shot_05.png"]
        assert [c["out"].name for c in clip_calls] == [
            "shot_01.mp4", "shot_03.mp4", "shot_04.mp4", "shot_05.mp4"]
        assert clip_calls[0]["duration"] == 2.0
        assert clip_calls[0]["sub"] == {"index": 1, "duration": 1.5, "display": "你好,世界"}
        assert clip_calls[1]["duration"] == 2.0      # 缺 _duration → 2.0
        assert clip_calls[1]["sub"] == {}            # 没有 sub_shots → 传空
        assert clip_calls[2]["duration"] == 0.5      # 0.1 被夹到下限 0.5
        assert clip_calls[3]["duration"] == 1.25
        assert clip_calls[3]["sub"] == {}
        assert (pack / "shots" / "shot_01.mp4").read_bytes() == b"clip"
        assert (pack / "shots" / "shot_03.mp4").exists()
        assert not (pack / "shots" / "shot_04.mp4").exists()
        assert (pack / "shots" / "shot_05.mp4").exists()

        # 音频、字幕按约定改名复制
        assert (pack / "audio" / "voice.mp3").read_bytes() == b"voice"
        assert (pack / "audio" / "bgm.mp3").read_bytes() == b"bgm"
        assert (pack / "subs.srt").read_text(encoding="utf-8") == srt_src.read_text(encoding="utf-8")

        # 时间线：display 里的英文逗号替换成中文逗号，start 逐段累加
        expected_csv = "\n".join([
            "index,start,duration,shot_type,text",
            "1,0.000,1.500,特写,你好，世界",
            "2,1.500,0.500,特写,第二句",
            "3,2.000,2.000,空镜,缺图也进时间线",
            "5,4.000,1.000,死物,导出失败",
        ])
        assert (pack / "timeline.csv").read_text(encoding="utf-8") == expected_csv

        readme = (pack / "README.txt").read_text(encoding="utf-8")
        assert "素材包 · 人工剪辑说明" in readme
        assert "manual/final.mp4" in readme

        out = capsys.readouterr().out
        assert "已导出素材包" in out
        assert "镜头 4 导出失败" in out

    def test_build_without_audio_bgm_srt(self, video_probe, monkeypatch, tmp_path):
        video_probe()
        ch = _chapter(tmp_path, "chapter_001")
        monkeypatch.setattr(video, "make_shot_clip", lambda *a, **k: None)

        res = manual_edit.ManualEdit().build(
            ch, [], None, str(tmp_path / "missing_bgm.mp3"), None)

        pack = ch / "pack"
        assert res.video is None
        assert res.pack_dir == pack
        assert (pack / "timeline.csv").read_text(encoding="utf-8") == "index,start,duration,shot_type,text"
        assert (pack / "README.txt").exists()
        assert not (pack / "audio" / "voice.mp3").exists()
        assert not (pack / "audio" / "bgm.mp3").exists()
        assert not (pack / "subs.srt").exists()

    def test_write_guide_is_static_helper(self, tmp_path):
        pack = tmp_path / "pack"
        pack.mkdir()
        manual_edit.ManualEdit._write_guide(pack)
        readme = (pack / "README.txt").read_text(encoding="utf-8")
        assert "素材包 · 人工剪辑说明" in readme
        assert "manual/final.mp4" in readme


# --------------------------------------------------------------------------- ManualEdit.build：half_auto
class TestManualEditHalfAuto:
    def _install_rhythm(self, monkeypatch, result=None, exc=None):
        seen = {}

        class FakeRhythm:
            def __init__(self, cfg):
                seen["config"] = cfg

            def build(self, chapter_dir, shots, audio, bgm, srt):
                seen["args"] = (chapter_dir, shots, audio, bgm, srt)
                if exc is not None:
                    raise exc
                return result

        monkeypatch.setattr(auto_cut, "RhythmCut", FakeRhythm)
        return seen

    def test_half_auto_returns_auto_cut_result_with_pack(self, video_probe, monkeypatch, tmp_path):
        video_probe()
        ch = _chapter(tmp_path, "chapter_003")
        monkeypatch.setattr(video, "make_shot_clip", lambda *a, **k: None)
        auto_video = ch / "auto.mp4"
        auto_video.write_bytes(b"auto")
        seen = self._install_rhythm(
            monkeypatch, result=base.EditResult(video=auto_video, pack_dir=None))

        res = manual_edit.ManualEdit({"half_auto": True}).build(ch, [], None, None, None)

        assert res.video == auto_video
        assert res.pack_dir == ch / "pack"
        assert (ch / "pack" / "README.txt").exists()
        assert seen["config"] == {"half_auto": True}
        assert seen["args"] == (ch, [], None, None, None)

    def test_half_auto_failure_still_keeps_pack(self, video_probe, monkeypatch, tmp_path, capsys):
        video_probe()
        ch = _chapter(tmp_path, "chapter_004")
        monkeypatch.setattr(video, "make_shot_clip", lambda *a, **k: None)
        self._install_rhythm(monkeypatch, exc=RuntimeError("初剪引擎炸了"))

        res = manual_edit.ManualEdit({"half_auto": True}).build(ch, [], None, None, None)

        assert res.video is None
        assert res.pack_dir == ch / "pack"
        assert (ch / "pack" / "README.txt").exists()
        out = capsys.readouterr().out
        assert "自动初剪失败" in out
        assert "初剪引擎炸了" in out


# --------------------------------------------------------------------------- NoBGM / ManualBGM
class TestNoBGM:
    def test_build_returns_empty_result(self):
        inst = bgm_none.NoBGM()
        assert inst.available() is True
        assert inst.cost_estimate() == 0
        res = inst.build([{"_duration": 3.0}], "chapter")
        assert res.path is None
        assert res.plan == []
        assert res.cost.amount_si == 0


class TestManualBGM:
    def test_unbound_is_unavailable_and_build_raises(self, tmp_path):
        inst = bgm_none.ManualBGM()
        assert inst.available() is False
        with pytest.raises(FileNotFoundError, match="未绑定目录"):
            inst.build([], tmp_path)

    def test_bind_returns_self_and_enables_available(self, tmp_path):
        inst = bgm_none.ManualBGM()
        assert inst.bind(tmp_path / "manual") is inst
        assert inst.available() is True
        assert inst.manual_dir == tmp_path / "manual"

    @pytest.mark.parametrize("ext", [".mp3", ".wav", ".m4a"])
    def test_build_picks_manual_bgm_by_extension(self, tmp_path, ext):
        manual_dir = tmp_path / "manual"
        manual_dir.mkdir()
        bgm = manual_dir / f"bgm{ext}"
        bgm.write_bytes(b"ID3")
        res = bgm_none.ManualBGM().bind(manual_dir).build([], tmp_path)
        assert res.path == bgm
        assert res.plan == []
        assert res.cost.amount_si == 0

    def test_build_falls_back_when_no_manual_file(self, tmp_path):
        manual_dir = tmp_path / "manual"
        manual_dir.mkdir()
        seen = {}

        class FakeFallback:
            def build(self, shots, chapter_dir):
                seen["args"] = (shots, chapter_dir)
                return base.BGMResult(path=tmp_path / "fallback.mp3", plan=[(1.0, "x")])

        shots = [{"_duration": 1.0}]
        res = bgm_none.ManualBGM().bind(manual_dir, fallback=FakeFallback()).build(shots, tmp_path)

        assert seen["args"] == (shots, tmp_path)
        assert res.path == tmp_path / "fallback.mp3"
        assert res.plan == [(1.0, "x")]

    def test_build_without_fallback_returns_empty(self, tmp_path):
        manual_dir = tmp_path / "manual"
        manual_dir.mkdir()
        res = bgm_none.ManualBGM().bind(manual_dir).build([], tmp_path)
        assert res.path is None
        assert res.plan == []


# --------------------------------------------------------------------------- LibraryBGM
class TestLibraryBGM:
    def test_missing_bgm_dir_returns_empty(self, monkeypatch, tmp_path):
        monkeypatch.setattr(config, "ASSETS_DIR", tmp_path / "assets")
        res = bgm_none.LibraryBGM().build([{"_duration": 2.0}], tmp_path)
        assert res.path is None
        assert res.plan == []

    def test_empty_bgm_dir_returns_empty(self, monkeypatch, tmp_path):
        assets = tmp_path / "assets"
        (assets / "bgm").mkdir(parents=True)
        monkeypatch.setattr(config, "ASSETS_DIR", assets)
        res = bgm_none.LibraryBGM().build([{"_duration": 2.0}], tmp_path)
        assert res.path is None
        assert res.plan == []

    def test_picks_sorted_first_and_total_duration(self, monkeypatch, tmp_path):
        import random

        assets = tmp_path / "assets"
        bgm_dir = assets / "bgm"
        bgm_dir.mkdir(parents=True)
        (bgm_dir / "z.mp3").write_bytes(b"z")
        (bgm_dir / "a.wav").write_bytes(b"a")
        (bgm_dir / "m.m4a").write_bytes(b"m")
        (bgm_dir / "ignore.txt").write_bytes(b"x")
        monkeypatch.setattr(config, "ASSETS_DIR", assets)

        offered = {}

        def choice(files):
            offered["files"] = list(files)
            return files[0]

        monkeypatch.setattr(random, "choice", choice)

        inst = bgm_none.LibraryBGM()
        assert inst.available() is True
        assert inst.cost_estimate() == 0
        res = inst.build([
            {"_duration": 2.0},
            {"_duration": 3.0},
            {"_duration": None},       # 缺时长按默认 3.0
            {},                        # 没有 _duration 也按 3.0
        ], tmp_path)

        # 只收 mp3/wav/m4a，且排序后再随机挑
        assert [p.name for p in offered["files"]] == ["a.wav", "m.m4a", "z.mp3"]
        assert res.path == bgm_dir / "a.wav"
        assert res.plan == [(11.0, bgm_dir / "a.wav")]
        assert res.cost.amount_si == 0


# --------------------------------------------------------------------------- SynthBGM
class TestSynthBGM:
    def test_available_and_cost_estimate(self):
        inst = bgm_synth.SynthBGM()
        assert inst.available() is True
        assert inst.cost_estimate() == 50       # 0.005 元 = 50 丝

    def test_build_renders_plan_and_reports_cost(self, monkeypatch, tmp_path):
        ch = tmp_path / "chapter_001"
        plan = [(2.0, tmp_path / "a.mp3"), (3.0, tmp_path / "b.mp3")]
        seen = {}

        def fake_plan(shots, chapter_dir):
            seen["plan_args"] = (shots, chapter_dir)
            return plan

        def fake_render(p, out):
            seen["render_args"] = (p, out)
            out.write_bytes(b"ID3" + b"\x00" * 2048)
            return out

        monkeypatch.setattr(video, "build_bgm_plan", fake_plan)
        monkeypatch.setattr(video, "render_bgm_track", fake_render)

        shots = [{"index": 1}, {"index": 2}]
        res = bgm_synth.SynthBGM().build(shots, ch)

        expected = ch / "audio" / "bgm_track.mp3"
        assert (ch / "audio").is_dir()
        assert seen["plan_args"] == (shots, ch)
        assert seen["render_args"] == (plan, expected)
        assert res.path == expected
        assert res.plan == plan
        assert res.cost.amount_si == 50
        assert res.cost.source.value == "local_estimate"
        assert res.cost.detail == {"segments": 2}

    def test_build_empty_plan_returns_zero_cost(self, monkeypatch, tmp_path):
        ch = tmp_path / "chapter_001"
        called = {"render": False}
        monkeypatch.setattr(video, "build_bgm_plan", lambda shots, chapter_dir: [])
        monkeypatch.setattr(
            video, "render_bgm_track",
            lambda plan, out: called.__setitem__("render", True))

        res = bgm_synth.SynthBGM().build([], ch)

        assert res.path is None
        assert res.plan == []
        assert res.cost.amount_si == 0
        assert called["render"] is False
        assert (ch / "audio").is_dir()

    def test_build_plan_failure_is_wrapped(self, monkeypatch, tmp_path):
        def boom(shots, chapter_dir):
            raise RuntimeError("素材库读不了")

        monkeypatch.setattr(video, "build_bgm_plan", boom)
        with pytest.raises(base.ProviderError, match="BGM 编排失败") as ei:
            bgm_synth.SynthBGM().build([], tmp_path / "chapter_001")
        assert ei.value.provider == "synth"
