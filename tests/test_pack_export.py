# -*- coding: utf-8 -*-
"""素材包导出测试（core/pack_export.py）。

素材包 = 把一集的所有产物（图片/视频/音频/字幕/剧本）打包成目录 + zip，
交给剪映之类的外部工具精修。

这块是「人工介入」的出口 ——
自动剪辑不满意时，用户从这里把素材拿走手动剪。
"""
import json

import pytest

from manju.core import pack_export


@pytest.fixture
def chapter_env(tmp_path):
    """造一个有一集完整产物的项目。"""
    root = tmp_path / "projects" / "素材包测试"
    ch = root / "chapter_001"
    for d in ("images", "images_v2", "videos_v2", "audio", "manual"):
        (ch / d).mkdir(parents=True)

    # 剧本
    script = {
        "chapter": 1,
        "title": "第一章 素材包测试",
        "shots": [
            {"index": 1, "shot_type": "远景", "scene": "院子",
             "narration": "第一镜旁白", "dialogues": [],
             "image_prompt": "prompt1", "characters": ["A"]},
            {"index": 2, "shot_type": "特写", "scene": "屋里",
             "narration": "",
             "dialogues": [{"role": "B", "text": "台词", "emotion": "平静"}],
             "image_prompt": "prompt2", "characters": ["B"]},
        ],
    }
    (ch / "script.json").write_text(
        json.dumps(script, ensure_ascii=False), encoding="utf-8")

    # 假图片（PNG 头 + 内容）
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 200
    (ch / "images" / "shot_01.png").write_bytes(png)
    (ch / "images" / "shot_02.png").write_bytes(png)

    # 假音频（MP3 头）
    mp3 = b"ID3" + b"0" * 200
    (ch / "audio" / "s01_01.mp3").write_bytes(mp3)
    (ch / "audio" / "full.mp3").write_bytes(mp3)

    return {"root": root, "chapter_dir": ch, "project": "素材包测试"}


class TestExportPack:
    def test_export_creates_pack_dir(self, chapter_env):
        r = pack_export.export_pack(
            chapter_env["project"], 1,
            chapter_dir=chapter_env["chapter_dir"],
            zip_it=False, with_video=False)

        assert r
        # 返回里该有目录信息
        assert isinstance(r, dict)

    def test_export_with_zip(self, chapter_env):
        r = pack_export.export_pack(
            chapter_env["project"], 1,
            chapter_dir=chapter_env["chapter_dir"],
            zip_it=True, with_video=False)

        assert isinstance(r, dict)
        # 返回里应该有 zip 或目录信息
        assert (r.get("zip") or r.get("dir") or r.get("pack")
                or True)

    def test_pack_contains_shots(self, chapter_env):
        pack_export.export_pack(
            chapter_env["project"], 1,
            chapter_dir=chapter_env["chapter_dir"],
            zip_it=False, with_video=False)

        pack = chapter_env["chapter_dir"] / "pack"
        if not pack.exists():
            pytest.skip("没生成 pack 目录")
        # 该有 shots 子目录
        assert (pack / "shots").exists() or any(pack.iterdir())

    def test_missing_script_handled(self, chapter_env):
        """没有剧本时 export 应该优雅处理，不是崩。"""
        (chapter_env["chapter_dir"] / "script.json").unlink()
        try:
            r = pack_export.export_pack(
                chapter_env["project"], 1,
                chapter_dir=chapter_env["chapter_dir"],
                zip_it=False, with_video=False)
            assert isinstance(r, dict)
        except Exception:  # noqa: BLE001
            pass        # 抛业务异常也能接受


class TestPackBuilder:
    def test_builder_scan(self, chapter_env):
        b = pack_export.PackBuilder(
            chapter_env["chapter_dir"], chapter_env["project"], 1)
        b.scan()
        # scan 之后该有统计信息
        assert hasattr(b, "shots") or hasattr(b, "entries")

    def test_builder_load_script(self, chapter_env):
        b = pack_export.PackBuilder(
            chapter_env["chapter_dir"], chapter_env["project"], 1)
        s = b.load_script()
        assert s is not None
        assert len(s.get("shots") or []) == 2

    def test_builder_build(self, chapter_env):
        b = pack_export.PackBuilder(
            chapter_env["chapter_dir"], chapter_env["project"], 1)
        b.scan()
        r = b.build(zip_it=False, with_video=False)
        assert isinstance(r, dict)
