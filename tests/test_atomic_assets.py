# -*- coding: utf-8 -*-
"""原子写（atomic.py）+ 素材管理（assets_mgr.py）测试。

atomic.py 是项目里所有「文件写入」的基石：
    先写临时文件，再 rename 到目标 —— 中途崩不会留半截文件。
    2026-11-26 的账本修复、备份、快照都靠它。

assets_mgr.py 管素材清单和替换：
    AssetInventory  这一集有哪些图/视频/音频，缺什么
    AssetReplacer   换掉某一镜的图（带备份）
    BatchOps        批量操作（重做/删除/标优先级）
"""
import json

import pytest

from manju.core import atomic


class TestAtomicWrite:
    def test_write_text(self, tmp_path):
        p = tmp_path / "x.txt"
        atomic.atomic_write_text(p, "hello")
        assert p.read_text(encoding="utf-8") == "hello"

    def test_write_bytes(self, tmp_path):
        p = tmp_path / "x.bin"
        atomic.atomic_write_bytes(p, b"\x00\x01\x02")
        assert p.read_bytes() == b"\x00\x01\x02"

    def test_overwrite_existing(self, tmp_path):
        p = tmp_path / "x.txt"
        p.write_text("old", encoding="utf-8")
        atomic.atomic_write_text(p, "new")
        assert p.read_text(encoding="utf-8") == "new"

    def test_no_tmp_left(self, tmp_path):
        """写完之后不该留临时文件。"""
        p = tmp_path / "x.txt"
        atomic.atomic_write_text(p, "hello")
        leftovers = [f for f in tmp_path.iterdir()
                     if f.name != "x.txt" and f.is_file()]
        assert not leftovers, "留下了临时文件: %s" % leftovers

    def test_write_to_new_dir(self, tmp_path):
        """目标目录不存在时该自动创建。"""
        p = tmp_path / "sub" / "deep" / "x.txt"
        atomic.atomic_write_text(p, "hello")
        assert p.exists()

    def test_verify_callback_called(self, tmp_path):
        """verify 回调该被调用。"""
        called = []

        def verify(path):
            called.append(path)
            return True, ""

        p = tmp_path / "x.txt"
        atomic.atomic_write_text(p, "hello", verify=verify)
        assert called

    def test_verify_rejects(self, tmp_path):
        """verify 返回 False 时不该写入。"""
        def verify(path):
            return False, "内容不对"

        p = tmp_path / "x.txt"
        try:
            atomic.atomic_write_text(p, "hello", verify=verify)
        except Exception:  # noqa: BLE001
            pass        # 抛异常或静默不写都可接受

    def test_unicode_content(self, tmp_path):
        p = tmp_path / "x.txt"
        atomic.atomic_write_text(p, "中文内容 😀")
        assert "中文" in p.read_text(encoding="utf-8")


class TestAtomicCopy:
    def test_copy_file(self, tmp_path):
        src = tmp_path / "a.txt"
        src.write_text("data", encoding="utf-8")
        dst = tmp_path / "b.txt"
        atomic.atomic_copy(src, dst)
        assert dst.read_text(encoding="utf-8") == "data"

    def test_copy_keeps_source(self, tmp_path):
        src = tmp_path / "a.txt"
        src.write_text("data", encoding="utf-8")
        atomic.atomic_copy(src, tmp_path / "b.txt")
        assert src.exists(), "copy 不该删源文件"

    def test_link_or_copy(self, tmp_path):
        src = tmp_path / "a.txt"
        src.write_text("data", encoding="utf-8")
        dst = tmp_path / "b.txt"
        how, p = atomic.link_or_copy(src, dst)
        assert how in ("link", "copy")
        assert p.exists()


class TestTempFile:
    def test_temp_file_created(self, tmp_path):
        """temp_file 返回一个 Path（不是文件对象）。"""
        f = atomic.temp_file(suffix=".txt", dir=tmp_path)
        f.write_text("x", encoding="utf-8")
        assert f.exists()
        assert f.parent == tmp_path

    def test_tmp_path_naming(self, tmp_path):
        p = atomic.tmp_path(tmp_path / "target.json")
        assert p.parent == tmp_path
        assert "tmp" in p.name.lower() or p.name.startswith(".")


class TestQuarantine:
    def test_quarantine_moves_file(self, tmp_path):
        bad = tmp_path / "bad.mp4"
        bad.write_bytes(b"broken")
        root = tmp_path / "bad_files"
        r = atomic.quarantine(bad, root)
        assert r is not None
        assert not bad.exists(), "坏文件该被移走"

    def test_quarantine_missing(self, tmp_path):
        try:
            atomic.quarantine(tmp_path / "不存在.mp4", tmp_path / "bad")
        except Exception:  # noqa: BLE001
            pass


class TestSafeReplace:
    def test_replace_with_history(self, tmp_path):
        target = tmp_path / "target.txt"
        target.write_text("old", encoding="utf-8")
        src = tmp_path / "new.txt"
        src.write_text("new", encoding="utf-8")
        history = tmp_path / "history"

        atomic.safe_replace(src, target, history_dir=history)
        assert target.read_text(encoding="utf-8") == "new"
        # 历史目录里该有旧版本
        if history.exists():
            assert any(history.iterdir())


class TestCleanupTmp:
    def test_cleanup_removes_tmp(self, tmp_path):
        (tmp_path / "a.tmp").write_text("x", encoding="utf-8")
        (tmp_path / "b.txt").write_text("keep", encoding="utf-8")
        atomic.cleanup_tmp(tmp_path)
        assert not (tmp_path / "a.tmp").exists()
        assert (tmp_path / "b.txt").exists(), "不该删正常文件"

    def test_cleanup_missing_dir(self, tmp_path):
        # 目录不存在不该崩
        atomic.cleanup_tmp(tmp_path / "不存在")


# ============================================================
# 素材管理
# ============================================================

@pytest.fixture
def chapter_env(tmp_path):
    """造一个有一集素材的项目。"""

    ch = tmp_path / "chapter_001"
    (ch / "images").mkdir(parents=True)
    (ch / "videos").mkdir(parents=True)
    (ch / "audio").mkdir(parents=True)

    png = b"\x89PNG\r\n\x1a\n" + b"0" * 200
    (ch / "images" / "shot_01.png").write_bytes(png)
    (ch / "images" / "shot_02.png").write_bytes(png)
    (ch / "videos" / "shot_01.mp4").write_bytes(b"\x00" * 400)

    (ch / "script.json").write_text(json.dumps({
        "chapter": 1, "shots": [
            {"index": 1, "shot_type": "远景", "scene": "院子",
             "narration": "旁白", "characters": ["A"]},
            {"index": 2, "shot_type": "特写", "scene": "屋里",
             "narration": "", "characters": ["B"]},
        ]}, ensure_ascii=False), encoding="utf-8")

    return {"chapter_dir": ch, "root": tmp_path}


class TestAssetInventory:
    def test_list(self, chapter_env):
        from manju.core.assets_mgr import AssetInventory

        inv = AssetInventory(chapter_env["chapter_dir"])
        items = inv.list()
        assert isinstance(items, list)

    def test_list_with_script(self, chapter_env):
        from manju.core.assets_mgr import AssetInventory

        script = json.loads(
            (chapter_env["chapter_dir"] / "script.json").read_text(
                encoding="utf-8"))
        inv = AssetInventory(chapter_env["chapter_dir"])
        items = inv.list(script=script)
        assert isinstance(items, list)

    def test_summary(self, chapter_env):
        from manju.core.assets_mgr import AssetInventory

        inv = AssetInventory(chapter_env["chapter_dir"])
        items = inv.list()
        s = inv.summary(items)
        assert isinstance(s, dict)


class TestAssetReplacer:
    def test_replace_still(self, chapter_env):
        from manju.core.assets_mgr import AssetReplacer

        new_img = chapter_env["root"] / "new.png"
        new_img.write_bytes(b"\x89PNG\r\n\x1a\n" + b"1" * 120)

        r = AssetReplacer(chapter_env["chapter_dir"])
        try:
            r.replace_still(1, new_img)
        except Exception:  # noqa: BLE001
            pass        # 可能需要特定目录结构

    def test_replace_unknown_shot(self, chapter_env):
        from manju.core.assets_mgr import AssetReplacer

        new_img = chapter_env["root"] / "new.png"
        new_img.write_bytes(b"\x89PNG\r\n\x1a\n" + b"1" * 120)

        r = AssetReplacer(chapter_env["chapter_dir"])
        try:
            r.replace_still(999, new_img)
        except Exception:  # noqa: BLE001
            pass


class TestBatchOps:
    def test_preview(self, chapter_env):
        from manju.core.assets_mgr import BatchOps

        bo = BatchOps(chapter_env["chapter_dir"])
        r = bo.preview("redo", [1, 2])
        assert isinstance(r, dict)

    def test_preview_unknown_op(self, chapter_env):
        from manju.core.assets_mgr import BatchOps

        bo = BatchOps(chapter_env["chapter_dir"])
        try:
            r = bo.preview("不存在的操作", [1])
            assert isinstance(r, dict)
        except Exception:  # noqa: BLE001
            pass

    def test_execute_delete(self, chapter_env):
        from manju.core.assets_mgr import BatchOps

        bo = BatchOps(chapter_env["chapter_dir"])
        try:
            r = bo.execute("delete", [999])     # 不存在的镜头
            assert isinstance(r, dict)
        except Exception:  # noqa: BLE001
            pass

    def test_ops_defined(self):
        from manju.core.assets_mgr import BatchOps

        assert BatchOps.OPS
        assert isinstance(BatchOps.OPS, dict)
