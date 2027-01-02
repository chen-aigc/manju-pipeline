# -*- coding: utf-8 -*-
"""剪辑插件（plugins/edit/auto_cut.py）单元测试：auto_cut / rhythm / pack。

所有 ffmpeg 调用（make_shot_clip / concat_clips / apply_grade / mux_audio /
upscale_video）均 mock 成写假文件，不真正编码。
"""
import copy
from pathlib import Path

import pytest

from manju import config, subtitles, tts, video
from manju.plugins.base import ProviderError
from manju.plugins.edit import auto_cut


class _FakeVideo:
    """记录调用并写出假产物。"""

    def __init__(self, tmp):
        self.tmp = tmp
        self.calls = []
        self.fail_grade = False
        self.fail_upscale = False
        self.clip_durations = []
        self.size = (1920, 1080)

    def make_shot_clip(self, img, dur, clip, sub=None):
        self.calls.append(("make_shot_clip", str(img), dur, str(clip), dict(sub or {})))
        self.clip_durations.append(dur)
        Path(clip).write_bytes(b"clip")
        return Path(clip)

    def concat_clips(self, clips, out, fade=True):
        self.calls.append(("concat_clips", [str(c) for c in clips], str(out), fade))
        Path(out).write_bytes(b"silent")
        return Path(out)

    def apply_grade(self, src, dst, **kw):
        self.calls.append(("apply_grade", str(src), str(dst)))
        if self.fail_grade:
            raise RuntimeError("调色失败")
        Path(dst).write_bytes(b"graded")
        return Path(dst)

    def mux_audio(self, silent, audio, out, bgm_path=None, bgm_volume=0.16):
        self.calls.append(("mux_audio", str(silent), str(audio), str(out), bgm_path, bgm_volume))
        Path(out).write_bytes(b"final")
        return Path(out)

    def probe_size(self, path):
        return self.size

    def upscale_video(self, src, dst, w, h, sharpen=True):
        self.calls.append(("upscale_video", str(src), str(dst), w, h, sharpen))
        if self.fail_upscale:
            (self.tmp / "_partial.mp4").write_bytes(b"partial")
            raise RuntimeError("编码失败")
        Path(dst).write_bytes(b"upscaled")


@pytest.fixture
def env(tmp_path, monkeypatch):
    def _make(shots, *, images=(), with_audio=True, with_bgm=False, with_srt=False, fake_video=True):
        shots = copy.deepcopy(shots)      # 防止测试间改到共享的 SHOTS 常量
        chapter = tmp_path / "chapter_001"
        (chapter / "images").mkdir(parents=True, exist_ok=True)
        for idx in images:
            (chapter / "images" / ("shot_%02d.png" % idx)).write_bytes(b"png")
        audio = None
        if with_audio:
            audio = chapter / "voice.mp3"
            audio.write_bytes(b"mp3")
        bgm = None
        if with_bgm:
            bgm = chapter / "bgm.mp3"
            bgm.write_bytes(b"bgm")
        srt = None
        if with_srt:
            srt = chapter / "subs.srt"
            srt.write_text("1\n00:00:00,000 --> 00:00:01,000\n你好\n", encoding="utf-8")
        return chapter, shots, audio, bgm, srt

    return _make


@pytest.fixture
def fake_video(monkeypatch, tmp_path):
    fv = _FakeVideo(tmp_path)
    monkeypatch.setattr(video, "make_shot_clip", fv.make_shot_clip)
    monkeypatch.setattr(video, "concat_clips", fv.concat_clips)
    monkeypatch.setattr(video, "apply_grade", fv.apply_grade)
    monkeypatch.setattr(video, "mux_audio", fv.mux_audio)
    monkeypatch.setattr(video, "probe_size", fv.probe_size)
    monkeypatch.setattr(video, "upscale_video", fv.upscale_video)
    monkeypatch.setattr(auto_cut._video, "make_shot_clip", fv.make_shot_clip)
    monkeypatch.setattr(auto_cut._video, "concat_clips", fv.concat_clips)
    monkeypatch.setattr(auto_cut._video, "apply_grade", fv.apply_grade)
    monkeypatch.setattr(auto_cut._video, "mux_audio", fv.mux_audio)
    monkeypatch.setattr(auto_cut._video, "probe_size", fv.probe_size)
    monkeypatch.setattr(auto_cut._video, "upscale_video", fv.upscale_video)
    return fv


@pytest.fixture(autouse=True)
def fixed_output_resolution(monkeypatch):
    """固定输出规格为 1080p，并让假 probe_size 返回同尺寸 → 分辨率统一不触发重编码。"""
    monkeypatch.setattr(config, "OUTPUT_RESOLUTION", "1080p")
    monkeypatch.setattr(config, "OUTPUT_SIZES", {"1080p": (1920, 1080), "720p": (1280, 720), "4k": (3840, 2160)})
    monkeypatch.setattr(config, "OUTPUT_UPSCALE_SHARPEN", True)


SHOTS = [
    {"index": 1, "shot_type": "特写", "sub_shots": [{"index": 1, "duration": 1.0, "display": "第一句"},
                                                    {"index": 2, "duration": 0.5, "display": "第二句"}]},
    {"index": 2, "shot_type": "空镜", "sub_shots": [{"index": 3, "duration": 2.0, "display": "空镜,带逗号"}]},
]


class TestApplyOutputResolution:
    def test_no_target_or_same_size(self, tmp_path, monkeypatch):
        out = tmp_path / "成片.mp4"
        out.write_bytes(b"x")
        monkeypatch.setattr(config, "OUTPUT_RESOLUTION", "4k")
        monkeypatch.setattr(config, "OUTPUT_SIZES", {})
        assert auto_cut._apply_output_resolution(out, tmp_path) == out
        monkeypatch.setattr(config, "OUTPUT_SIZES", {"4k": (3840, 2160)})
        fake = _FakeVideo(tmp_path)
        fake.size = (3840, 2160)
        monkeypatch.setattr(auto_cut._video, "probe_size", fake.probe_size)
        called = []
        monkeypatch.setattr(auto_cut._video, "upscale_video", lambda *a, **k: called.append(a))
        assert auto_cut._apply_output_resolution(out, tmp_path) == out
        assert called == [] and out.read_bytes() == b"x"

    def test_upscale_smaller_and_replace(self, tmp_path, monkeypatch, capsys):
        out = tmp_path / "成片.mp4"
        out.write_bytes(b"small")
        fake = _FakeVideo(tmp_path)
        fake.size = (720, 1280)
        monkeypatch.setattr(config, "OUTPUT_RESOLUTION", "1080p")
        monkeypatch.setattr(config, "OUTPUT_SIZES", {"1080p": (1920, 1080)})
        monkeypatch.setattr(config, "OUTPUT_UPSCALE_SHARPEN", True)
        monkeypatch.setattr(auto_cut._video, "probe_size", fake.probe_size)
        monkeypatch.setattr(auto_cut._video, "upscale_video", fake.upscale_video)
        res = auto_cut._apply_output_resolution(out, tmp_path)
        assert res == out and out.read_bytes() == b"upscaled"
        assert fake.calls[-1] == ("upscale_video", str(out), str(tmp_path / "_out_1080p.mp4"), 1920, 1080, True)
        out_txt = capsys.readouterr().out
        assert "上采样" in out_txt and "1080p" in out_txt

    def test_downscale_and_unknown_size(self, tmp_path, monkeypatch, capsys):
        out = tmp_path / "成片.mp4"
        out.write_bytes(b"big")
        fake = _FakeVideo(tmp_path)
        fake.size = (3840, 2160)
        monkeypatch.setattr(config, "OUTPUT_RESOLUTION", "720p")
        monkeypatch.setattr(config, "OUTPUT_SIZES", {"720p": (1280, 720)})
        monkeypatch.setattr(config, "OUTPUT_UPSCALE_SHARPEN", False)
        monkeypatch.setattr(auto_cut._video, "probe_size", fake.probe_size)
        monkeypatch.setattr(auto_cut._video, "upscale_video", fake.upscale_video)
        assert auto_cut._apply_output_resolution(out, tmp_path) == out
        assert "缩小" in capsys.readouterr().out
        # probe 返回 (0,0)：仍统一，但只提示已输出
        out.write_bytes(b"x")
        fake.size = (0, 0)
        auto_cut._apply_output_resolution(out, tmp_path)
        assert "已输出 1280x720" in capsys.readouterr().out

    def test_upscale_failure_keeps_original(self, tmp_path, monkeypatch, capsys):
        out = tmp_path / "成片.mp4"
        out.write_bytes(b"original")
        fake = _FakeVideo(tmp_path)
        fake.size = (720, 1280)
        fake.fail_upscale = True
        monkeypatch.setattr(config, "OUTPUT_RESOLUTION", "1080p")
        monkeypatch.setattr(config, "OUTPUT_SIZES", {"1080p": (1920, 1080)})
        monkeypatch.setattr(config, "OUTPUT_UPSCALE_SHARPEN", True)
        monkeypatch.setattr(auto_cut._video, "probe_size", fake.probe_size)
        monkeypatch.setattr(auto_cut._video, "upscale_video", fake.upscale_video)
        assert auto_cut._apply_output_resolution(out, tmp_path) == out
        assert out.read_bytes() == b"original"
        assert not (tmp_path / "_out_1080p.mp4").exists()
        assert "失败，保留原尺寸" in capsys.readouterr().out


class TestConcatAndMux:
    def test_skips_missing_images_and_builds_clips(self, env, fake_video, tmp_path):
        chapter, shots, audio, bgm, srt = env(SHOTS, images=(1, 2))
        silent = auto_cut._concat_and_mux(chapter, shots, audio, bgm, srt, None)
        assert silent == chapter / "silent.mp4" and silent.exists()
        # 3 个子镜头都出片；临时 clip 已清理
        assert len(fake_video.clip_durations) == 3
        assert fake_video.clip_durations == [1.0, 0.5, 2.0]
        assert all(c[0] != "make_shot_clip" or Path(c[3]).exists() is False for c in fake_video.calls)
        assert not list(chapter.glob("_clip_*.mp4"))
        concat_calls = [c for c in fake_video.calls if c[0] == "concat_clips"]
        assert len(concat_calls) == 1 and concat_calls[0][1] == [str(chapter / "_clip_1_1.mp4"), str(chapter / "_clip_1_2.mp4"), str(chapter / "_clip_2_3.mp4")]
        assert concat_calls[0][3] is False

    def test_skips_shot_without_image(self, env, fake_video):
        chapter, shots, audio, bgm, srt = env(SHOTS, images=(1,))
        auto_cut._concat_and_mux(chapter, shots, audio, bgm, srt, None)
        assert len(fake_video.clip_durations) == 2      # 第 2 镜没图被跳过
        assert all("shot_01.png" in c[1] for c in fake_video.calls if c[0] == "make_shot_clip")

    def test_default_duration_and_builder(self, env, fake_video):
        chapter, shots, audio, bgm, srt = env([{"index": 1, "sub_shots": [{"index": 1}]}], images=(1,))
        seen = []

        def builder(shot, sub):
            seen.append((shot["index"], dict(sub)))
            sub["duration"] = 3.5
            return sub

        auto_cut._concat_and_mux(chapter, shots, audio, bgm, srt, builder)
        assert seen == [(1, {"index": 1})]
        assert fake_video.clip_durations == [3.5]

    def test_no_images_raises_provider_error(self, env, fake_video):
        chapter, shots, audio, bgm, srt = env(SHOTS, images=())
        with pytest.raises(ProviderError) as ei:
            auto_cut._concat_and_mux(chapter, shots, audio, bgm, srt, None)
        assert "没有可用的子镜头" in str(ei.value) and ei.value.retryable is False


class TestAutoCutBuild:
    def test_build_basic(self, env, fake_video, tmp_path, monkeypatch):
        chapter, shots, audio, bgm, srt = env(SHOTS, images=(1, 2), with_bgm=True, with_srt=False)
        res = auto_cut.AutoCut().build(str(chapter), shots, audio, bgm, srt)
        out = chapter / "成片.mp4"
        assert res.video == out and out.exists() and res.pack_dir is None
        assert res.cost is not None
        names = [c[0] for c in fake_video.calls]
        assert names.count("make_shot_clip") == 3
        assert names == ["make_shot_clip", "make_shot_clip", "make_shot_clip", "concat_clips", "apply_grade", "mux_audio"]
        mux = next(c for c in fake_video.calls if c[0] == "mux_audio")
        assert mux[1] == str(chapter / "silent_graded.mp4")
        assert mux[2] == str(audio) and mux[4] == bgm and mux[5] == 0.16
        # 中间产物清理
        assert not (chapter / "silent.mp4").exists()
        assert not (chapter / "silent_graded.mp4").exists()

    def test_grade_failure_falls_back_to_silent(self, env, fake_video):
        chapter, shots, audio, bgm, srt = env(SHOTS, images=(1, 2))
        fake_video.fail_grade = True
        res = auto_cut.AutoCut().build(chapter, shots, audio, bgm, srt)
        assert res.video.exists()
        names = [c[0] for c in fake_video.calls]
        assert "apply_grade" in names and names[-1] == "mux_audio"
        mux = next(c for c in fake_video.calls if c[0] == "mux_audio")
        assert mux[1] == str(chapter / "silent.mp4")

    def test_srt_burn_success_and_failure(self, env, fake_video, monkeypatch):
        chapter, shots, audio, bgm, srt = env(SHOTS, images=(1, 2), with_srt=True)
        called = []

        def burn_ok(src, srt_path, dst):
            called.append((str(src), str(srt_path), str(dst)))
            Path(dst).write_bytes(b"burned")
            return True

        monkeypatch.setattr(subtitles, "burn_with_drawtext", burn_ok)
        res = auto_cut.AutoCut().build(chapter, shots, audio, bgm, srt)
        assert called and called[0][1] == str(srt) and res.video.read_bytes() == b"burned"
        assert not (chapter / "成片_sub.mp4").exists()

        # 烧字幕失败：保留未烧字幕的成片，不删
        monkeypatch.setattr(subtitles, "burn_with_drawtext", lambda *a, **k: False)
        chapter2, shots2, audio2, bgm2, srt2 = env(SHOTS, images=(1, 2), with_srt=True)
        res2 = auto_cut.AutoCut().build(chapter2, shots2, audio2, bgm2, srt2)
        assert res2.video.read_bytes() == b"final"

    def test_srt_missing_path_skips_burn(self, env, fake_video, monkeypatch):
        chapter, shots, audio, bgm, srt = env(SHOTS, images=(1, 2))
        srt = chapter / "不存在.srt"
        monkeypatch.setattr(subtitles, "burn_with_drawtext", lambda *a, **k: (_ for _ in ()).throw(AssertionError("不应调用")))
        res = auto_cut.AutoCut().build(chapter, shots, audio, bgm, srt)
        assert res.video.exists() and res.video.read_bytes() == b"final"


class TestRhythmCut:
    def test_rules_builder(self):
        r = auto_cut.RhythmCut()
        assert r.RULES == {"空镜": 0.8, "死物": 0.8, "特写": 1.3, "远景": 1.1}
        cases = [("特写", 2.0, 2.6), ("远景", 2.0, 2.2), ("空镜", 2.0, 1.6), ("其他", 2.0, 2.0),
                 ("特写", 0.2, 0.5), ("空镜", None, 1.6)]
        for shot_type, dur, exp in cases:
            sub = {"duration": dur} if dur is not None else {}
            out = r._builder({"shot_type": shot_type}, sub)
            assert out["duration"] == pytest.approx(exp), (shot_type, dur)
            assert out is not sub           # 不修改原始 sub
            assert sub.get("duration") == dur

    def test_build_uses_audio_duration_scale(self, env, fake_video, monkeypatch):
        chapter, shots, audio, bgm, srt = env(SHOTS, images=(1, 2))
        # raw = 1.0*1.3 + 0.5*1.3 + 2.0*0.8 = 3.55；目标 7.1 → scale=2
        monkeypatch.setattr(tts, "probe_duration", lambda p: 7.1)
        res = auto_cut.RhythmCut().build(chapter, shots, audio, bgm, srt)
        assert res.video.exists()
        assert fake_video.clip_durations == pytest.approx([1.3 * 2, 0.65 * 2, 1.6 * 2])

    def test_build_fallback_to__duration_on_probe_failure(self, env, fake_video, monkeypatch):
        chapter, shots, audio, bgm, srt = env(SHOTS, images=(1, 2))
        for s in shots:
            s["_duration"] = 2.0
        monkeypatch.setattr(tts, "probe_duration", lambda p: (_ for _ in ()).throw(RuntimeError("探测失败")))
        auto_cut.RhythmCut().build(chapter, shots, audio, bgm, srt)
        # 目标 = 2+2=4；raw = 3.55 → scale = 4/3.55
        scale = 4.0 / 3.55
        assert fake_video.clip_durations == pytest.approx([1.3 * scale, 0.65 * scale, 1.6 * scale])

    def test_build_no_audio_probe_result_zero(self, env, fake_video, monkeypatch):
        chapter, shots, audio, bgm, srt = env(SHOTS, images=(1, 2))
        for s in shots:
            s["_duration"] = 1.0
        monkeypatch.setattr(tts, "probe_duration", lambda p: 0.0)
        auto_cut.RhythmCut().build(chapter, shots, audio, bgm, srt)
        # 目标 = sum(_duration) = 2；raw = 3.55 → scale=2/3.55
        scale = 2.0 / 3.55
        # 缩放后低于 0.5s 的子镜头会被抬到 0.5s 下限
        exp = [max(0.5, 1.3 * scale), max(0.5, 0.65 * scale), max(0.5, 1.6 * scale)]
        assert fake_video.clip_durations == pytest.approx(exp)
        # 没有音频文件时也走 sum(_duration)
        fake_video.clip_durations.clear()
        chapter2, shots2, _, bgm2, srt2 = env(SHOTS, images=(1, 2), with_audio=False)
        for s in shots2:
            s["_duration"] = 1.0
        auto_cut.RhythmCut().build(chapter2, shots2, None, bgm2, srt2)
        assert fake_video.clip_durations == pytest.approx(exp)

    def test_build_no_durations_scale_one(self, env, fake_video, monkeypatch):
        chapter, shots, audio, bgm, srt = env(SHOTS, images=(1, 2))
        monkeypatch.setattr(tts, "probe_duration", lambda p: 0.0)
        auto_cut.RhythmCut().build(chapter, shots, audio, bgm, srt)
        # 音频探测为 0 且没给 _duration：total_target=0 → scale=0 → 全部落到 0.5s 下限
        assert fake_video.clip_durations == pytest.approx([0.5, 0.5, 0.5])


class TestPackCut:
    def test_pack_exports_all(self, env, fake_video, monkeypatch):
        chapter, shots, audio, bgm, srt = env(SHOTS, images=(1, 2), with_bgm=True, with_srt=True)
        for i, s in enumerate(shots, 1):
            s["_duration"] = 2.0 * i
        monkeypatch.setattr(tts, "probe_duration", lambda p: 0.0)
        res = auto_cut.PackCut().build(chapter, shots, audio, bgm, srt)
        pack = chapter / "pack"
        assert res.pack_dir == pack and pack.is_dir()
        assert (pack / "shots" / "shot_01.mp4").exists()
        assert (pack / "shots" / "shot_02.mp4").exists()
        assert (pack / "audio" / "voice.mp3").read_bytes() == b"mp3"
        assert (pack / "audio" / "bgm.mp3").read_bytes() == b"bgm"
        assert (pack / "subs.srt").exists()
        lines = (pack / "timeline.csv").read_text(encoding="utf-8").splitlines()
        assert lines[0] == "index,start,duration,shot_type,text"
        # 时间轴用原始子镜头时长（节奏缩放只作用于出片，不改分镜数据）
        assert lines[1] == "1,0.000,1.000,特写,第一句"
        assert lines[2] == "2,1.000,0.500,特写,第二句"
        # 逗号替换为全角，避免 CSV 列错位
        assert lines[3] == "3,1.500,2.000,空镜,空镜，带逗号"
        readme = (pack / "README.txt").read_text(encoding="utf-8")
        assert "素材包导入说明" in readme and "timeline.csv" in readme

    def test_pack_skips_missing_image_and_failed_clip(self, env, fake_video, monkeypatch):
        chapter, shots, audio, bgm, srt = env(SHOTS, images=(1, 2))
        monkeypatch.setattr(tts, "probe_duration", lambda p: 0.0)
        called = []
        orig = auto_cut._video.make_shot_clip

        def spy(img, dur, clip, sub=None):
            called.append((str(img), dur, str(clip), dict(sub or {})))
            # 只让打包阶段的第 2 镜失败；super().build 里的出片必须成功
            if Path(clip).parent.name == "shots" and "shot_02" in str(img):
                raise RuntimeError("渲染失败")
            return orig(img, dur, clip, sub=sub)

        monkeypatch.setattr(auto_cut._video, "make_shot_clip", spy)
        res = auto_cut.PackCut().build(chapter, shots, audio, bgm, srt)
        pack = chapter / "pack"
        assert res.pack_dir == pack
        assert (pack / "shots" / "shot_01.mp4").exists()
        assert not (pack / "shots" / "shot_02.mp4").exists()
        # 没有 bgm/srt：不复制、不报错
        assert not (pack / "audio" / "bgm.mp3").exists()
        assert not (pack / "subs.srt").exists()
        assert (pack / "timeline.csv").exists() and (pack / "README.txt").exists()
        # pack 里的分镜调用带 sub={}
        pack_calls = [c for c in called if Path(c[2]).parent.name == "shots"]
        assert len(pack_calls) == 2 and all(c[3] == {} for c in pack_calls)
