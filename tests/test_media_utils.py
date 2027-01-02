# -*- coding: utf-8 -*-
"""补测：contact_sheet（角色九宫格）与 video_check（视频一致性校验）。

全部离线：图片用 PIL 现造的小图；ffmpeg/ffprobe/指纹相似度全部 mock。
"""
import shutil
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from manju import config
from manju.core import consistency, contact_sheet, video_check


# --------------------------------------------------------------------------- contact_sheet
class TestPickSubject:
    def test_empty_and_single(self):
        assert contact_sheet._pick_subject({}, []) is None
        assert contact_sheet._pick_subject({}, ["月白"]) == "月白"

    def test_over_shoulder_picks_earliest_in_text(self):
        s = {"shot_type": "过肩", "image_prompt": "林越在前景，月白在背景", "action_en": ""}
        assert contact_sheet._pick_subject(s, ["月白", "林越"]) == "林越"
        s2 = {"shot_type": "近景", "action_en": "月白低头，林越远望"}
        assert contact_sheet._pick_subject(s2, ["林越", "月白"]) == "月白"

    def test_closeup_fallback_first_shoulder_fallback_second(self):
        assert contact_sheet._pick_subject({"shot_type": "特写", "action_en": "he turns"}, ["月白", "林越"]) == "月白"
        assert contact_sheet._pick_subject({"shot_type": "过肩", "action_en": "he turns"}, ["月白", "林越"]) == "林越"
        assert contact_sheet._pick_subject({"shot_type": "过肩"}, ["月白"]) == "月白"

    def test_other_multi_shot_returns_none(self):
        assert contact_sheet._pick_subject({"shot_type": "全景", "action_en": "月白"}, ["月白", "林越"]) is None
        assert contact_sheet._pick_subject({}, ["月白", "林越"]) is None


def _make_png(path, size=(60, 80), color=(200, 100, 50)):
    from PIL import Image
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path)
    return path


class TestBuildGrid:
    def test_no_image_module(self, monkeypatch, tmp_path):
        monkeypatch.setattr(contact_sheet, "Image", None)
        assert contact_sheet.build_grid([{"path": "x", "label": "a"}], tmp_path / "o.png") is None

    def test_empty_or_missing_items(self, tmp_path):
        assert contact_sheet.build_grid([], tmp_path / "o.png") is None
        assert contact_sheet.build_grid(None, tmp_path / "o.png") is None
        assert contact_sheet.build_grid([{"path": tmp_path / "nope.png", "label": "x"}], tmp_path / "o.png") is None
        assert contact_sheet.build_grid([{"label": "no path"}], tmp_path / "o.png") is None

    def test_grid_image_size_and_crop(self, tmp_path):
        from PIL import Image
        a = _make_png(tmp_path / "a.png", (60, 80))
        b = _make_png(tmp_path / "b.png", (300, 100), (10, 200, 30))
        out = contact_sheet.build_grid(
            [{"path": a, "label": "镜01"}, {"path": b, "label": "镜02"},
             {"path": tmp_path / "missing.png", "label": "坏图"}],
            tmp_path / "nested" / "sheet.png", cols=2, rows=1, title="标题")
        assert out is not None and out.exists()
        im = Image.open(out)
        # 宽 = 2*240 + 3*8；高 = 标题 44 + 1*(426+26) + 2*8
        assert im.size == (2 * 240 + 3 * 8, 44 + 1 * (426 + 26) + 2 * 8)

    def test_bad_image_file_falls_back_to_gray(self, tmp_path):
        bad = tmp_path / "bad.png"
        bad.write_bytes(b"not an image")
        out = contact_sheet.build_grid([{"path": bad, "label": "x"}], tmp_path / "o.png", cols=1, rows=1)
        assert out is not None and out.exists()

    def test_rows_limit_truncates_items(self, tmp_path):
        from PIL import Image
        imgs = [_make_png(tmp_path / ("%d.png" % i)) for i in range(4)]
        out = contact_sheet.build_grid([{"path": p, "label": str(i)} for i, p in enumerate(imgs)],
                                       tmp_path / "o.png", cols=2, rows=1)
        im = Image.open(out)
        assert im.size == (2 * 240 + 3 * 8, 1 * 452 + 2 * 8)

    def test_save_failure_returns_none(self, tmp_path, monkeypatch):
        a = _make_png(tmp_path / "a.png")

        class FakeImg:
            width, height = 60, 80

            def convert(self, mode):
                return self

            def resize(self, size, resample=None):
                return self

            def crop(self, box):
                return self

        class BadCanvas:
            def paste(self, *a, **k):
                pass

            def save(self, *a, **k):
                raise OSError("disk full")

        class FakeDraw:
            def __init__(self, c):
                pass

            def rectangle(self, *a, **k):
                pass

            def text(self, *a, **k):
                pass

        monkeypatch.setattr(contact_sheet, "Image", SimpleNamespace(
            new=lambda *a, **k: BadCanvas(), open=lambda p: FakeImg(), LANCZOS=0))
        monkeypatch.setattr(contact_sheet, "ImageDraw", SimpleNamespace(Draw=lambda c: FakeDraw(c)))
        assert contact_sheet.build_grid([{"path": a, "label": "x"}], tmp_path / "o.png") is None


class TestCharacterSheets:
    def _chapter(self, tmp_path):
        ch = tmp_path / "chapter_001"
        _make_png(ch / "images" / "shot_01.png")
        _make_png(ch / "images_v2" / "shot_002.png")
        _make_png(ch / "images_v2" / "shot_03.png")
        _make_png(ch / "images" / "shot_04.png")
        _make_png(ch / "images" / "shot_05.png")
        return ch

    def test_groups_by_subject_and_paginates(self, tmp_path):
        ch = self._chapter(tmp_path)
        script = {"shots": [
            {"index": 1, "characters": ["月白"]},
            {"index": 2, "characters": ["月白"]},
            {"index": 3, "shot_type": "过肩", "characters": ["月白", "林越"],
             "image_prompt": "林越在前景，月白在背景"},
            {"index": 4, "shot_type": "特写", "characters": ["月白", "林越"], "action_en": "月白低头"},
            {"index": 5, "shot_type": "全景", "characters": ["月白", "林越"]},   # 不归个人组
            {"index": 6, "characters": ["月白"]},                               # 没有图 → 跳过
            {"index": 0, "characters": ["月白"]},                               # index=0 跳过
        ]}
        res = contact_sheet.build_character_sheets(ch, script, per_sheet=2, out_dir=tmp_path / "sheets")
        assert set(res) == {"月白"}
        # 月白 3 张（镜1/2/4）→ per_sheet=2 分两页；林越只剩镜3 → 少于2张被丢弃
        assert len(res["月白"]) == 2
        assert [p.name for p in res["月白"]] == ["月白_巡检_1.png", "月白_巡检_2.png"]
        assert "林越" not in res
        assert all(p.exists() for p in res["月白"])

    def test_string_characters_and_single_page_name(self, tmp_path):
        ch = self._chapter(tmp_path)
        script = {"shots": [
            {"index": 1, "characters": "月白, 林越", "shot_type": "特写", "action_en": "月白"},
            {"index": 2, "characters": "月白", "shot_type": "近景"},
            {"index": 5, "characters": "月白"},
        ]}
        res = contact_sheet.build_character_sheets(ch, script, per_sheet=9)
        assert set(res) == {"月白"}
        assert [p.name for p in res["月白"]] == ["月白_巡检.png"]
        assert (ch / "巡检" / "月白_巡检.png").exists()      # 默认输出 chapter_dir/巡检

    def test_no_shots_and_no_chars(self, tmp_path):
        ch = self._chapter(tmp_path)
        assert contact_sheet.build_character_sheets(ch, {}) == {}
        script = {"shots": [{"index": 1}, {"index": 1, "characters": ""}]}
        assert contact_sheet.build_character_sheets(ch, script) == {}


# --------------------------------------------------------------------------- video_check
class TestVideoCheckHelpers:
    def test_extract_frame_variants(self, tmp_path, monkeypatch):
        video = tmp_path / "v.mp4"
        video.write_bytes(b"x")
        out = tmp_path / "f.jpg"
        monkeypatch.setattr(video_check, "_ffmpeg", lambda: None)
        assert video_check._extract_frame(video, 0, out) is False

        monkeypatch.setattr(video_check, "_ffmpeg", lambda: "ffmpeg")
        seen = {}

        def fake_run(cmd, **kw):
            seen["cmd"] = cmd
            out.write_bytes(b"x" * 501)
            return SimpleNamespace(returncode=0)

        monkeypatch.setattr(video_check.subprocess, "run", fake_run)
        assert video_check._extract_frame(video, -3, out) is True
        assert seen["cmd"][2] == "-ss" and seen["cmd"][3] == "0.0"   # 负数钳到 0

        out.write_bytes(b"x" * 100)                                   # <=500 字节不算成功
        monkeypatch.setattr(video_check.subprocess, "run", lambda cmd, **kw: SimpleNamespace(returncode=0))
        assert video_check._extract_frame(video, 1, out) is False

        def bad_run(cmd, **kw):
            return SimpleNamespace(returncode=1)

        monkeypatch.setattr(video_check.subprocess, "run", bad_run)
        assert video_check._extract_frame(video, 1, out) is False

        def boom(cmd, **kw):
            raise subprocess.TimeoutExpired(cmd, 1)

        monkeypatch.setattr(video_check.subprocess, "run", boom)
        assert video_check._extract_frame(video, 1, out) is False

    def test_duration_variants(self, tmp_path, monkeypatch):
        video = tmp_path / "v.mp4"
        video.write_bytes(b"x")
        monkeypatch.setattr(video_check.shutil, "which", lambda name: "ffprobe")
        monkeypatch.setattr(video_check.subprocess, "run", lambda cmd, **kw: SimpleNamespace(stdout=" 12.5 \n"))
        assert video_check._duration(video) == 12.5
        monkeypatch.setattr(video_check.subprocess, "run", lambda cmd, **kw: SimpleNamespace(stdout=""))
        assert video_check._duration(video) == 0.0
        monkeypatch.setattr(video_check.subprocess, "run", lambda cmd, **kw: (_ for _ in ()).throw(OSError("x")))
        assert video_check._duration(video) == 0.0

        monkeypatch.setattr(video_check.shutil, "which", lambda name: None)
        import glob
        monkeypatch.setattr(glob, "glob", lambda pat, recursive=False: [])
        assert video_check._duration(video) == 0.0

    def test_auto_check_enabled(self, monkeypatch):
        monkeypatch.setattr(config, "AUTO_CHECK_VIDEO", True)
        assert video_check.auto_check_enabled() is True
        monkeypatch.setattr(config, "AUTO_CHECK_VIDEO", False)
        assert video_check.auto_check_enabled() is False
        monkeypatch.delattr(config, "AUTO_CHECK_VIDEO")
        assert video_check.auto_check_enabled() is True


class TestCheckVideo:
    def _prep(self, tmp_path, monkeypatch, dur=10.0, extract=(True, True, True), sim_map=None):
        tmp_path.mkdir(parents=True, exist_ok=True)
        video = tmp_path / "v.mp4"
        video.write_bytes(b"x")
        first = tmp_path / "input.png"
        first.write_bytes(b"img")
        calls = []
        seq = iter(extract)

        def fake_extract(v, t, out):
            calls.append(t)
            return next(seq)

        monkeypatch.setattr(video_check, "_duration", lambda p: dur)
        monkeypatch.setattr(video_check, "_extract_frame", fake_extract)
        monkeypatch.setattr(consistency, "fingerprint", lambda p: Path(p).stem)
        mapping = sim_map or {}

        def sim(a, b):
            return mapping.get((a, b), mapping.get((b, a), 0.9))

        monkeypatch.setattr(consistency, "similarity", sim)
        monkeypatch.setattr(video_check.tempfile, "mkdtemp", lambda prefix="": str(tmp_path / "_vchk_"))
        (tmp_path / "_vchk_").mkdir(parents=True, exist_ok=True)
        return video, first, calls

    def test_missing_video_and_bad_duration(self, tmp_path, monkeypatch):
        r = video_check.check_video(tmp_path / "nope.mp4")
        assert r == {"ok": False, "reason": "视频不存在"}
        v = tmp_path / "v.mp4"
        v.write_bytes(b"x")
        monkeypatch.setattr(video_check, "_duration", lambda p: 0.0)
        assert video_check.check_video(v) == {"ok": False, "reason": "无法读取时长"}

    def test_success_all_similar(self, tmp_path, monkeypatch):
        video, first, calls = self._prep(tmp_path, monkeypatch, sim_map={
            ("first", "first"): 0.95, ("input", "first"): 0.9,
            ("first", "mid"): 0.8, ("first", "end"): 0.7})
        monkeypatch.setattr(config, "VIDEO_FIRST_SIM", 0.82, raising=False)
        monkeypatch.setattr(config, "VIDEO_DRIFT_SIM", 0.55, raising=False)
        r = video_check.check_video(video, first_frame=first)
        assert r["ok"] is True and r["first_sim"] == 0.9 and r["mid_sim"] == 0.8 and r["end_sim"] == 0.7
        assert r["duration"] == 10.0 and "warn" not in r
        assert calls[0] == 0.0 and calls[1] == 5.0 and calls[2] == pytest.approx(9.8)
        assert not (tmp_path / "_vchk_").exists(), "临时抽帧目录应被清理"

    def test_first_frame_too_different(self, tmp_path, monkeypatch):
        video, first, _ = self._prep(tmp_path, monkeypatch, sim_map={("input", "first"): 0.4})
        r = video_check.check_video(video, first_frame=first, min_first_sim=0.8, min_drift_sim=0.5)
        assert r["ok"] is False and "第一帧偏离输入图" in r["reason"] and r["first_sim"] == 0.4

    def test_both_drift_low_fails_and_one_low_warns(self, tmp_path, monkeypatch):
        video, first, _ = self._prep(tmp_path, monkeypatch, sim_map={
            ("first", "mid"): 0.3, ("first", "end"): 0.4})
        r = video_check.check_video(video, min_first_sim=0.8, min_drift_sim=0.55)
        assert r["ok"] is False and "画面漂移过大" in r["reason"]

        video2, first2, _ = self._prep(tmp_path / "b", monkeypatch, sim_map={
            ("first", "mid"): 0.3, ("first", "end"): 0.8})
        r2 = video_check.check_video(video2, min_first_sim=0.8, min_drift_sim=0.55)
        assert r2["ok"] is True and r2.get("warn") is True and "部分帧漂移较大" in r2["reason"]

    def test_extract_failure_skips_and_no_first_frame(self, tmp_path, monkeypatch):
        video, first, _ = self._prep(tmp_path, monkeypatch, extract=(True, False, True))
        r = video_check.check_video(video, first_frame=first)
        assert r == {"ok": True, "reason": "抽帧失败，跳过校验", "skipped": True}

        video2, first2, _ = self._prep(tmp_path / "b", monkeypatch, sim_map={
            ("first", "mid"): 0.8, ("first", "end"): 0.7})
        r2 = video_check.check_video(video2)
        assert r2["ok"] is True and "first_sim" not in r2 and r2["mid_sim"] == 0.8

    def test_threshold_config_fallbacks(self, tmp_path, monkeypatch):
        video, first, _ = self._prep(tmp_path, monkeypatch, sim_map={("input", "first"): 0.85,
                                                                      ("first", "mid"): 0.9, ("first", "end"): 0.9})
        monkeypatch.setattr(config, "VIDEO_FIRST_SIM", "bad", raising=False)
        monkeypatch.setattr(config, "VIDEO_DRIFT_SIM", "bad", raising=False)
        r = video_check.check_video(video, first_frame=first)
        assert r["ok"] is True

    def test_fingerprint_import_failure(self, tmp_path, monkeypatch):
        video = tmp_path / "v.mp4"
        video.write_bytes(b"x")
        monkeypatch.setattr(video_check, "_duration", lambda p: 5.0)
        monkeypatch.delattr(consistency, "fingerprint")
        r = video_check.check_video(video)
        assert r["ok"] is False and "指纹模块不可用" in r["reason"]
