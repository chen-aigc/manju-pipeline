# -*- coding: utf-8 -*-
"""素材清单对「视频目录」的兼容性测试。

背景（2026-11-28 实况）
----------------------
素材页显示「有视频 0/40」，但磁盘上明明有 21 个片段。
原因：`AssetInventory` 只扫 `chapter_001/videos/`，
而断剑月白的 21 个片段在 `chapter_001/videos_v2/` ——
管线历史上换过视频输出目录，新代码只认了其中一个。

同类代码里别的模块早就在两边找了
（`clean_sample.py`: video_dirs = ["videos_v2", "videos"]），
只有素材清单这一处漏了，所以这个 bug 一直是「看不见」。

顺带修的第二处：`replace_video` 写死往 `videos/` 写。
如果这一镜原有视频在 `videos_v2/`，替换会在 `videos/` 新建一份，
而读取顺序 `videos/` 在前 → 素材页读到的还是旧文件，
表现就是「替换了但没生效」。
"""
import shutil
from pathlib import Path

import pytest

from manju.core.assets_mgr import (AssetInventory, AssetReplacer,
                                   find_video, video_dirs)

# 一个真实可用的 mp4（项目里有现成的校验通过的片段）
_REAL_MP4 = (Path(__file__).resolve().parent.parent / "projects" / "断剑月白" /
              "chapter_001" / "videos_v2" / "shot_01.mp4")


def _need_real():
    if not _REAL_MP4.exists():
        pytest.skip("需要项目里的真实 mp4 做校验，跳过")


def _make_mp4(path, size_kb=64):
    """造一个能过 integrity.validate_video 的最小 mp4。

    优先用项目里的真片段（保证校验能过），没有就造个占位。
    """
    if _REAL_MP4.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(_REAL_MP4, path)
        return True
    return False


@pytest.fixture()
def chapter(tmp_path):
    d = tmp_path / "chapter_001"
    (d / "images").mkdir(parents=True)
    return d


class TestVideoDirs:
    def test_video_dirs_order(self, tmp_path):
        """两个目录都要在，videos 优先。"""
        ds = video_dirs(tmp_path)
        assert [d.name for d in ds] == ["videos", "videos_v2"]

    def test_find_video_in_videos_v2(self, chapter):
        """只存在于 videos_v2 的视频也要能找到（这就是那个 bug）。"""
        _need_real()
        _make_mp4(chapter / "videos_v2" / "shot_03.mp4")
        assert find_video(chapter, 3) is not None
        assert find_video(chapter, 3).parent.name == "videos_v2"

    def test_find_video_prefers_videos(self, chapter):
        """两个目录都有时，优先 videos/（新管线写这里）。"""
        _need_real()
        _make_mp4(chapter / "videos_v2" / "shot_05.mp4")
        _make_mp4(chapter / "videos" / "shot_05.mp4")
        assert find_video(chapter, 5).parent.name == "videos"

    def test_find_video_missing(self, chapter):
        assert find_video(chapter, 99) is None


class TestInventorySeesVideosV2:
    def test_summary_counts_videos_v2(self, chapter):
        """核心回归：videos_v2 里的视频要出现在清单里。

        修之前这里 with_video 是 0。
        """
        _need_real()
        from PIL import Image

        script = {"shots": [{"index": i, "shot_type": "中景",
                             "characters": [], "scene": ""}
                            for i in (1, 2)]}
        for i in (1, 2):
            Image.new("RGB", (64, 96), (200, 200, 200)).save(
                chapter / "images" / ("shot_%02d.png" % i))
        _make_mp4(chapter / "videos_v2" / "shot_01.mp4")

        inv = AssetInventory(chapter)
        items = inv.list(script=script)
        summary = inv.summary(items)
        assert summary["with_video"] == 1, summary
        assert summary["with_still"] == 2, summary

    def test_indices_from_videos_v2(self, chapter):
        """只有视频没有图的镜也要被扫进清单（否则漏镜）。"""
        _need_real()
        _make_mp4(chapter / "videos_v2" / "shot_07.mp4")
        inv = AssetInventory(chapter)
        items = inv.list()
        assert any(it["index"] == 7 for it in items), [it["index"] for it in items]


class TestReplaceVideoTarget:
    def test_replace_writes_where_file_is(self, chapter):
        """替换要写回这一镜视频原来所在的目录。

        修之前写死 videos/：会在 videos/ 新建一份，
        而读取优先 videos/ → 读到的是新文件但旧文件还在 videos_v2，
        磁盘上同一镜两份，清理时容易误删。
        """
        _need_real()
        _make_mp4(chapter / "videos_v2" / "shot_02.mp4")

        ok, info = AssetReplacer(chapter).replace_video(
            2, _REAL_MP4, backup=False)
        assert ok, info
        assert Path(info["target"]).parent.name == "videos_v2"
        # videos_v2 里还是 1 个文件（没有新建重复）
        assert len(list((chapter / "videos_v2").glob("shot_02.mp4"))) == 1

    def test_replace_creates_videos_when_none(self, chapter):
        """原本没有视频时，用主目录 videos/。"""
        _need_real()
        ok, info = AssetReplacer(chapter).replace_video(
            9, _REAL_MP4, backup=False)
        assert ok, info
        assert Path(info["target"]).parent.name == "videos"
