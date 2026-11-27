# -*- coding: utf-8 -*-
"""API 接口测试第二批：内容类接口（审核 / 资产 / 版本 / 记忆 / 剧情 / 3D / 电台）。

第一批（test_api.py）测的是基础只读 + 任务生命周期 + 上报接口，
这一批测和「项目内容」相关的接口 —— 它们占 server.py 剩下那 1844 行的大头。
"""
import json

import pytest

pytestmark = pytest.mark.timeout(120)


@pytest.fixture
def client_with_project(tmp_path, monkeypatch):
    """一个已经有一集数据的项目 + TestClient。"""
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

    # 造一个项目 + 一集
    proj = projects / "测试项目"
    ch = proj / "chapter_001"
    for d in ("images", "images_v2", "videos_v2", "audio", "manual"):
        (ch / d).mkdir(parents=True, exist_ok=True)

    script = {
        "chapter": 1,
        "title": "第一章 测试",
        "summary": "测试摘要",
        "shots": [
            {"index": 1, "shot_type": "远景", "scene": "院门外",
             "narration": "那年雪夜，他站在院门外。",
             "dialogues": [], "image_prompt": "雪夜", "characters": ["林越"]},
            {"index": 2, "shot_type": "特写", "scene": "灯下",
             "narration": "",
             "dialogues": [{"role": "月白", "text": "进来。", "emotion": "平静"}],
             "image_prompt": "灯下", "characters": ["月白"]},
        ],
    }
    (ch / "script.json").write_text(
        json.dumps(script, ensure_ascii=False), encoding="utf-8")

    # 状态
    (ch / "state.json").write_text(
        json.dumps({"items": {"image": {"status": "ok"}}}), encoding="utf-8")

    # 记忆
    (proj / "memory.json").write_text(json.dumps({
        "project": "测试项目",
        "characters": {"林越": {"look": "黑发少年", "voice": ""},
                       "月白": {"look": "白衣女子", "voice": ""}},
        "props": {"剑": {"look": "断剑"}},
        "world": {"地点": "院子"},
        "plot": {"chapter_1": "雪夜"},
    }, ensure_ascii=False), encoding="utf-8")

    from manju.web import server
    monkeypatch.setattr(server, "PROJECTS", projects)

    from manju.core.auth import auth
    try:
        auth.set_enabled(False)
    except Exception:  # noqa: BLE001
        pass

    from fastapi.testclient import TestClient
    c = TestClient(server.app)

    yield {"client": c, "root": tmp_path, "projects": projects,
           "project": "测试项目", "chapter_dir": ch}

    try:
        if usage_db._CONN is not None:
            usage_db._CONN.close()
    except Exception:  # noqa: BLE001
        pass
    monkeypatch.setattr(usage_db, "_CONN", None)


class TestChapterDetail:
    def test_get_chapter(self, client_with_project):
        c = client_with_project["client"]
        r = c.get("/api/projects/测试项目/1")
        assert r.status_code == 200
        d = r.json()
        assert d["name"] == "测试项目"
        assert d["chapter"] == 1
        assert len(d["shots"]) == 2

    def test_get_chapter_has_cost(self, client_with_project):
        c = client_with_project["client"]
        r = c.get("/api/projects/测试项目/1")
        d = r.json()
        # 没有成片/没跑过任务时 cost 是空对象，这是正常的；
        # 关键是这个字段存在（前端按它渲染成本面板）
        assert "cost" in d
        assert isinstance(d["cost"], dict)

    def test_get_project(self, client_with_project):
        c = client_with_project["client"]
        r = c.get("/api/projects/测试项目")
        assert r.status_code == 200

    def test_chapter_not_exist(self, client_with_project):
        c = client_with_project["client"]
        r = c.get("/api/projects/测试项目/999")
        assert r.status_code in (404, 400)


class TestAudit:
    def test_audit_chapter(self, client_with_project):
        c = client_with_project["client"]
        r = c.get("/api/audit/测试项目/1")
        # 没有审计文件时可能返回空结构或 404，都不该 500
        assert r.status_code in (200, 404)


class TestAssets:
    def test_assets_summary(self, client_with_project):
        c = client_with_project["client"]
        r = c.get("/api/assets/测试项目/1")
        assert r.status_code == 200
        d = r.json()
        assert "shots" in d or "summary" in d


class TestMemory:
    def test_memory_get(self, client_with_project):
        c = client_with_project["client"]
        r = c.get("/api/memory/测试项目")
        assert r.status_code == 200
        d = r.json()
        # 记忆结构里该有 characters
        assert "characters" in d or "project" in d

    def test_memory_update(self, client_with_project):
        c = client_with_project["client"]
        r = c.post("/api/memory/测试项目", json={
            "characters": {"林越": {"look": "改过的样子"}}
        })
        assert r.status_code in (200, 400)


class TestStory:
    def test_story_get(self, client_with_project):
        c = client_with_project["client"]
        r = c.get("/api/projects/测试项目/1/story")
        assert r.status_code == 200
        d = r.json()
        assert "shots" in d or "exists" in d


class TestVersions:
    def test_versions_get(self, client_with_project):
        c = client_with_project["client"]
        r = c.get("/api/versions/测试项目/1")
        assert r.status_code == 200


class TestSnapshots:
    def test_snapshots_get(self, client_with_project):
        c = client_with_project["client"]
        r = c.get("/api/snapshots/测试项目")
        assert r.status_code == 200


class TestLogs:
    def test_project_logs(self, client_with_project):
        c = client_with_project["client"]
        r = c.get("/api/logs/测试项目")
        assert r.status_code == 200

    def test_chapter_logs(self, client_with_project):
        c = client_with_project["client"]
        r = c.get("/api/projects/测试项目/1/logs")
        assert r.status_code == 200


class TestExt3D:
    def test_scenes(self, client_with_project):
        c = client_with_project["client"]
        r = c.get("/api/3d/scenes")
        assert r.status_code == 200


class TestRadio:
    def test_schema(self, client_with_project):
        c = client_with_project["client"]
        r = c.get("/api/radio/schema")
        assert r.status_code == 200
        d = r.json()
        assert "fields" in d

    def test_providers(self, client_with_project):
        c = client_with_project["client"]
        r = c.get("/api/radio/providers")
        assert r.status_code == 200


class TestStyle:
    def test_style_get(self, client_with_project):
        c = client_with_project["client"]
        r = c.get("/api/style")
        assert r.status_code == 200


class TestEstimate:
    """成本预估接口。"""

    def test_estimate(self, client_with_project):
        c = client_with_project["client"]
        r = c.post("/api/estimate", json={
            "target_shots": 10,
            "providers": {"image": "doubao", "video": "jimeng",
                          "tts": "ark"},
        })
        assert r.status_code in (200, 400)
        if r.status_code == 200:
            d = r.json()
            # 返回形如 {shots, seconds, total_seconds, waste_percent, ...}
            assert "shots" in d or "total_seconds" in d
