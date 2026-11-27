# -*- coding: utf-8 -*-
"""状态体检的测试。

背景（2026-11-27 真实事故）：
    断剑月白第 1 集的 state.json 停在 11-20 的旧版（41 项），
    而 11-26 真实跑完写的是 114 项 —— 22 个配音项在记录里查不到。
    数据文件没丢，但下次重跑会以为「没做过」而重复生成：
    出图一项 ¥0.20、视频一项 ¥4，整集重跑几十上百块。

    自动备份解决不了：备份只能回滚，不会告诉你「现在这份是旧的」。
    所以要有主动体检，比对 state.json 的记录和磁盘实际文件。
"""
import json
import os
import time

import pytest

from manju.core.state_check import check_chapter


def _write_state(d, items, updated_at="2026-11-27T10:00:00"):
    (d / "state.json").write_text(json.dumps({
        "chapter": 1,
        "stage": "done",
        "updated_at": updated_at,
        "items": items,
    }, ensure_ascii=False), encoding="utf-8")


def _touch(path, size=16):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    return path


@pytest.fixture()
def chapter(tmp_path):
    d = tmp_path / "chapter_001"
    d.mkdir()
    return d


class TestStateCheckBasics:
    def test_no_state_file(self, chapter):
        r = check_chapter(chapter)
        assert r["ok"] is False
        assert any(i["code"] == "NO_STATE" for i in r["issues"])

    def test_broken_json(self, chapter):
        (chapter / "state.json").write_text("{坏掉", encoding="utf-8")
        r = check_chapter(chapter)
        assert r["ok"] is False
        assert r["issues"][0]["code"] == "NO_STATE"

    def test_all_consistent(self, chapter):
        """记录和文件都对得上 → 没有 ERROR/WARN。"""
        img = _touch(chapter / "images" / "shot_01.png")
        _write_state(chapter, {
            "image_01": {"path": str(img), "status": "ok"},
        })
        r = check_chapter(chapter)
        assert r["ok"] is True
        assert r["summary"]["errors"] == 0
        assert r["summary"]["warns"] == 0


class TestMissingFile:
    def test_ok_but_file_missing_is_error(self, chapter):
        """记录说 ok，文件却不在 —— 最严重，会让人以为做过了。"""
        _write_state(chapter, {
            "image_01": {"path": str(chapter / "images" / "shot_01.png"),
                         "status": "ok"},
        })
        r = check_chapter(chapter)
        assert r["ok"] is False
        assert any(i["code"] == "MISSING_FILE" and i["level"] == "ERROR"
                   for i in r["issues"])

    def test_ok_without_path_is_warn(self, chapter):
        _write_state(chapter, {"image_01": {"status": "ok"}})
        r = check_chapter(chapter)
        assert any(i["code"] == "NO_PATH" and i["level"] == "WARN"
                   for i in r["issues"])

    def test_renamed_final_video_is_not_error(self, chapter):
        """成片被改成语义化名字时不该判成丢文件。

        真实情况：state 记的是 chapter_001.mp4，
        但导出后叫「断剑月白_第一章_雪夜.mp4」。这是改名，不是丢失。
        """
        _touch(chapter / "断剑月白_第一章_雪夜.mp4")
        _write_state(chapter, {
            "edit": {"path": str(chapter / "chapter_001.mp4"), "status": "ok"},
        })
        r = check_chapter(chapter)
        assert r["ok"] is True
        assert any(i["code"] == "VIDEO_RENAMED" for i in r["issues"])

    def test_underscore_mp4_not_treated_as_final(self, chapter):
        """下划线开头的是剪辑中间产物，不能当成片。"""
        _touch(chapter / "_video_noaudio.mp4")
        _touch(chapter / "真成片.mp4")
        _write_state(chapter, {
            "edit": {"path": str(chapter / "chapter_001.mp4"), "status": "ok"},
        })
        r = check_chapter(chapter)
        renamed = [i for i in r["issues"] if i["code"] == "VIDEO_RENAMED"]
        assert renamed
        assert "真成片.mp4" in renamed[0]["msg"]
        assert "_video_noaudio" not in renamed[0]["msg"]


class TestUnrecordedFiles:
    def test_disk_file_not_in_state_warns(self, chapter):
        """磁盘有主命名文件但 state 没记录 → 重跑会重复花钱。"""
        _touch(chapter / "images" / "shot_05.png")
        _write_state(chapter, {})       # state 空
        r = check_chapter(chapter)
        assert any(i["code"] == "UNRECORDED" for i in r["issues"])

    def test_variant_files_do_not_warn(self, chapter):
        """fix_03.png / seed_03.png 这类人工修的图不算主产物，不该报警。"""
        _write_state(chapter, {})
        _touch(chapter / "images" / "fix_03.png")
        _touch(chapter / "images" / "seed_03.png")
        r = check_chapter(chapter)
        assert not any(i["code"] == "UNRECORDED" for i in r["issues"])

    def test_recorded_file_not_warned(self, chapter):
        img = _touch(chapter / "images" / "shot_01.png")
        _write_state(chapter, {"image_01": {"path": str(img), "status": "ok"}})
        r = check_chapter(chapter)
        assert not any(i["code"] == "UNRECORDED" for i in r["issues"])

    def test_video_and_audio_dirs_checked(self, chapter):
        _write_state(chapter, {})
        _touch(chapter / "videos_v2" / "shot_02.mp4")
        _touch(chapter / "audio" / "s03_01.mp3")
        r = check_chapter(chapter)
        msgs = [i["msg"] for i in r["issues"] if i["code"] == "UNRECORDED"]
        assert any("视频" in m for m in msgs)
        assert any("配音" in m for m in msgs)


class TestStaleState:
    def test_stale_updated_at_warns(self, chapter):
        """state 记录时间明显早于磁盘最新文件 → 进度疑似落后。"""
        _write_state(chapter, {}, updated_at="2026-11-20T10:00:00")
        f = _touch(chapter / "images" / "shot_01.png")
        # 把文件时间设成 3 天后
        future = time.time() + 3 * 86400
        os.utime(f, (future, future))

        r = check_chapter(chapter)
        issue = [i for i in r["issues"] if i["code"] == "STALE_STATE"]
        assert issue
        assert issue[0]["level"] == "WARN"
        assert r["summary"]["lag_days"] > 1

    def test_fresh_state_no_warn(self, chapter):
        f = _touch(chapter / "images" / "shot_01.png")
        _write_state(chapter, {}, updated_at="2026-11-27T10:00:00")
        # 文件时间 = 现在，state 时间也是现在前后，不该报
        now = time.time()
        os.utime(f, (now, now))
        r = check_chapter(chapter)
        assert not any(i["code"] == "STALE_STATE" for i in r["issues"])


class TestDegraded:
    def test_degraded_counted_as_info(self, chapter):
        """降级是正常状态（视频没生成用静态图），只提示不报警。"""
        _write_state(chapter, {
            "video_01": {"path": None, "status": "degraded"},
            "video_02": {"path": None, "status": "degraded"},
        })
        r = check_chapter(chapter)
        info = [i for i in r["issues"] if i["code"] == "DEGRADED"]
        assert info and info[0]["level"] == "INFO"
        assert "2 项" in info[0]["msg"]
        # 降级不该让整体判失败
        assert r["ok"] is True
