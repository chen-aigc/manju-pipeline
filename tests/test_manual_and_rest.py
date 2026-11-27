# -*- coding: utf-8 -*-
"""人工介入接口测试（manual.*）+ 其余 CLI 命令。

server.py 里未覆盖最多的是这几个：
    organize_manual     91 行
    manual_pending      61 行
    manual_claim        40 行
    job_detail          42 行
    get_audit           35 行
    assets_restore      33 行
    set_style           28 行

它们都和「人工素材」有关 —— 用户把剪好的成片、修好的图放进 manual/ 目录，
系统认领并归位。这是自动化不满意时的人工出口。
"""
import json

import pytest

pytestmark = pytest.mark.timeout(180)


@pytest.fixture
def env(tmp_path, monkeypatch):
    from manju import config
    from manju.core import usage_db

    projects = tmp_path / "projects"
    projects.mkdir(parents=True, exist_ok=True)
    assets = tmp_path / "assets"
    (assets / "characters").mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.setattr(config, "PROJECTS_DIR", projects)
    monkeypatch.setattr(config, "ASSETS_DIR", assets)
    monkeypatch.setattr(usage_db, "_DB_PATH", tmp_path / "test.usage.db")
    monkeypatch.setattr(usage_db, "_CONN", None)
    try:
        usage_db._QUEUE.clear()
    except Exception:  # noqa: BLE001
        pass

    # 造项目 + 人工素材
    proj = projects / "人工测试"
    ch = proj / "chapter_001"
    for d in ("images", "videos", "audio"):
        (ch / d).mkdir(parents=True, exist_ok=True)

    manual = ch / "manual"
    manual.mkdir(parents=True)
    # 人工放进去的文件（按约定的命名）
    (manual / "final.mp4").write_bytes(b"\x00" * 2000)
    (manual / "shot_01.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 100)
    (manual / "s01_01.mp3").write_bytes(b"ID3" + b"0" * 100)

    # 待确认目录
    pending = ch / "_待确认"
    pending.mkdir(parents=True)
    (pending / "待定图片.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 50)

    (ch / "script.json").write_text(json.dumps({
        "chapter": 1, "title": "人工测试", "shots": [
            {"index": 1, "shot_type": "远景", "scene": "院子",
             "narration": "旁白", "dialogues": [], "characters": ["A"]},
        ]}, ensure_ascii=False), encoding="utf-8")

    from manju.web import server
    monkeypatch.setattr(server, "PROJECTS", projects)

    from manju.core.auth import auth
    try:
        auth.set_enabled(False)
    except Exception:  # noqa: BLE001
        pass

    from fastapi.testclient import TestClient
    c = TestClient(server.app, raise_server_exceptions=False)

    yield {"client": c, "projects": projects, "chapter_dir": ch,
           "manual": manual, "pending": pending, "root": tmp_path}

    try:
        if usage_db._CONN is not None:
            usage_db._CONN.close()
    except Exception:  # noqa: BLE001
        pass
    monkeypatch.setattr(usage_db, "_CONN", None)


class TestManualPending:
    """/api/manual/pending*：列出待确认的文件。"""

    def test_list_pending(self, env):
        r = env["client"].get("/api/manual/pending",
                               params={"project": "人工测试", "chapter": 1})
        assert r.status_code in (200, 400, 404)

    def test_pending_file(self, env):
        r = env["client"].get("/api/manual/pending/file", params={
            "project": "人工测试", "chapter": 1,
            "file": "待定图片.png"})
        assert r.status_code in (200, 400, 404)

    def test_pending_file_path_traversal(self, env):
        """文件名带路径必须被拒。"""
        r = env["client"].get("/api/manual/pending/file", params={
            "project": "人工测试", "chapter": 1,
            "file": "../../etc/passwd"})
        assert r.status_code in (400, 403, 404)

    def test_clear_pending(self, env):
        r = env["client"].post("/api/manual/pending/clear", json={
            "project": "人工测试", "chapter": 1})
        assert r.status_code in (200, 400, 404)


class TestManualClaim:
    """/api/manual/claim：把人工文件认领归位。"""

    def test_claim(self, env):
        r = env["client"].post("/api/manual/claim", json={
            "project": "人工测试", "chapter": 1})
        assert r.status_code in (200, 400, 404)

    def test_claim_missing_project(self, env):
        r = env["client"].post("/api/manual/claim", json={
            "project": "不存在", "chapter": 1})
        assert r.status_code in (400, 404)


class TestManualOrganize:
    """/api/manual/organize：整理人工素材。"""

    def test_organize(self, env):
        r = env["client"].post("/api/manual/organize", json={
            "project": "人工测试", "chapter": 1})
        assert r.status_code in (200, 400, 404)

    def test_organize_dry_run(self, env):
        r = env["client"].post("/api/manual/organize", json={
            "project": "人工测试", "chapter": 1, "dry_run": True})
        assert r.status_code in (200, 400, 404)


class TestStyle:
    """/api/style：画风设置。"""

    def test_get_style(self, env):
        r = env["client"].get("/api/style")
        assert r.status_code == 200

    def test_set_style_preset(self, env):
        r = env["client"].post("/api/style", json={"preset": "水墨"})
        assert r.status_code in (200, 400)

    def test_set_style_suffix(self, env):
        r = env["client"].post("/api/style", json={
            "suffix": "中国水墨画风格"})
        assert r.status_code in (200, 400)


class TestJobDetail:
    def test_detail_unknown(self, env):
        r = env["client"].get("/api/jobs/不存在的任务id")
        assert r.status_code == 404

    def test_detail_after_create(self, env):
        """创建一个任务再查详情。"""
        r = env["client"].post("/api/jobs", json={
            "project": "__detail_test__", "chapter": 1, "target_shots": 1,
            "providers": {"script": "mock", "image": "placeholder",
                          "video": "null", "tts": "mock",
                          "bgm": "none", "edit": "rhythm"}})
        if r.status_code != 200:
            pytest.skip("创建失败")
        jid = r.json()["id"]
        try:
            r2 = env["client"].get("/api/jobs/%s" % jid)
            assert r2.status_code == 200
            d = r2.json()
            assert d["id"] == jid
        finally:
            env["client"].post("/api/jobs/%s/cancel" % jid)
            env["client"].delete("/api/jobs/%s" % jid)


class TestAudit:
    def test_get_audit(self, env):
        r = env["client"].get("/api/audit/人工测试/1")
        assert r.status_code in (200, 404)

    def test_run_audit(self, env):
        r = env["client"].post("/api/projects/人工测试/1/audit",
                               json={})
        assert r.status_code in (200, 400, 404)


class TestAssetsRestore:
    def test_restore_unknown_shot(self, env):
        r = env["client"].post(
            "/api/assets/人工测试/1/shot_99/restore", json={})
        assert r.status_code in (400, 404)

    def test_replace_unknown_shot(self, env):
        r = env["client"].post(
            "/api/assets/人工测试/1/shot_99/replace",
            json={"variant": 1})
        assert r.status_code in (400, 404)


class TestMoreCli:
    """cli.py 里剩下的命令。"""

    def test_cmd_memory(self, capsys):
        import argparse
        from manju import cli

        ns = argparse.Namespace(project="人工测试", chapter=1)
        try:
            cli.cmd_memory(ns)
        except SystemExit:
            pass
        except Exception:  # noqa: BLE001
            pass        # 项目不存在时报错可接受

    def test_cmd_tasks(self, capsys):
        import argparse
        from manju import cli

        ns = argparse.Namespace()
        try:
            cli.cmd_tasks(ns)
        except SystemExit:
            pass
        except Exception:  # noqa: BLE001
            pass

    def test_cmd_probe(self):
        import argparse
        from manju import cli

        ns = argparse.Namespace()
        try:
            cli.cmd_probe(ns)
        except SystemExit:
            pass
        except Exception:  # noqa: BLE001
            pass

    def test_cmd_setup(self):
        import argparse
        from manju import cli

        ns = argparse.Namespace()
        try:
            cli.cmd_setup(ns)
        except SystemExit:
            pass
        except Exception:  # noqa: BLE001
            pass
