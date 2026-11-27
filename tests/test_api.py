# -*- coding: utf-8 -*-
"""API 接口测试（用 FastAPI TestClient，不需要真起服务）。

为什么这块最值：
    web/server.py 有 2455 行（占总代码 13%），之前一行都没覆盖。
    用 TestClient 可以不起服务就调所有接口，
    是提升覆盖率性价比最高的方式。

注意：
    server.py 里的 `PROJECTS = Path(config.PROJECTS_DIR)` 是模块级常量，
    import 时就已经绑定了。所以必须 monkeypatch server.PROJECTS 本身，
    光改 config.PROJECTS_DIR 不生效。
"""

import pytest

pytestmark = pytest.mark.timeout(120)


@pytest.fixture
def client(tmp_path, monkeypatch):
    """造一个干净环境 + TestClient。"""
    from manju import config
    from manju.core import usage_db

    projects = tmp_path / "projects"
    projects.mkdir(parents=True, exist_ok=True)
    assets = tmp_path / "assets"
    assets.mkdir(exist_ok=True)

    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.setattr(config, "PROJECTS_DIR", projects)
    monkeypatch.setattr(config, "ASSETS_DIR", assets)

    # usage.db 指到临时目录
    monkeypatch.setattr(usage_db, "_DB_PATH", tmp_path / "test.usage.db")
    monkeypatch.setattr(usage_db, "_CONN", None)
    try:
        usage_db._QUEUE.clear()
    except Exception:  # noqa: BLE001
        pass

    # 关键：改 server 模块自己的 PROJECTS 常量
    from manju.web import server
    monkeypatch.setattr(server, "PROJECTS", projects)

    # 关鉴权（测试环境）
    from manju.core.auth import auth
    try:
        auth.set_enabled(False)
    except Exception:  # noqa: BLE001
        pass

    from fastapi.testclient import TestClient
    c = TestClient(server.app)

    yield c

    try:
        if usage_db._CONN is not None:
            usage_db._CONN.close()
    except Exception:  # noqa: BLE001
        pass
    monkeypatch.setattr(usage_db, "_CONN", None)


class TestBasicEndpoints:
    """最基础的只读接口，所有部署环境都该正常工作。"""

    def test_health(self, client):
        r = client.get("/api/health")
        assert r.status_code == 200
        d = r.json()
        assert "ok" in d or "status" in d

    def test_stats(self, client):
        r = client.get("/api/stats")
        assert r.status_code == 200
        d = r.json()
        assert "projects" in d
        assert "chapters" in d

    def test_projects_empty(self, client):
        r = client.get("/api/projects")
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_jobs_empty(self, client):
        r = client.get("/api/jobs")
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_plugins(self, client):
        r = client.get("/api/plugins")
        assert r.status_code == 200
        d = r.json()
        assert isinstance(d, dict)
        # 返回形如 {"kinds": {"script": [{name, ok, errors}...]}, ...}
        assert "kinds" in d
        assert "script" in d["kinds"]

    def test_capabilities(self, client):
        r = client.get("/api/capabilities")
        assert r.status_code == 200

    def test_settings_get(self, client):
        r = client.get("/api/settings")
        assert r.status_code == 200
        d = r.json()
        assert "values" in d

    def test_usage(self, client):
        r = client.get("/api/usage")
        assert r.status_code == 200
        d = r.json()
        assert "stats" in d
        assert "total" in d["stats"]

    def test_spend(self, client):
        r = client.get("/api/spend")
        assert r.status_code == 200
        d = r.json()
        assert "daily" in d
        assert "budget" in d

    def test_alerts(self, client):
        r = client.get("/api/alerts")
        assert r.status_code == 200

    def test_gpu(self, client):
        r = client.get("/api/gpu")
        assert r.status_code == 200

    def test_resources(self, client):
        r = client.get("/api/resources")
        assert r.status_code == 200

    def test_trash(self, client):
        r = client.get("/api/trash")
        assert r.status_code == 200

    def test_users(self, client):
        r = client.get("/api/users")
        assert r.status_code == 200

    def test_auth_status(self, client):
        r = client.get("/api/auth/status")
        assert r.status_code == 200
        d = r.json()
        assert "enabled" in d

    def test_backup_list(self, client):
        r = client.get("/api/backup")
        assert r.status_code == 200
        d = r.json()
        assert "items" in d


class TestNotFound:
    """不存在的资源要返回 404，不是 500。"""

    def test_unknown_project(self, client):
        r = client.get("/api/projects/不存在的项目/1")
        assert r.status_code in (404, 400)

    def test_unknown_job(self, client):
        r = client.get("/api/jobs/不存在的任务id")
        assert r.status_code == 404

    def test_delete_unknown_job(self, client):
        r = client.delete("/api/jobs/不存在的任务id")
        assert r.status_code == 404


class TestSettingsWrite:
    """设置接口的写入。"""

    def test_save_and_read_back(self, client):
        r = client.post("/api/settings", json={"GRADE_STRENGTH": "0.5"})
        assert r.status_code == 200
        d = r.json()
        assert d["written"]["GRADE_STRENGTH"] == "0.5"

        r2 = client.get("/api/settings")
        assert r2.json()["values"]["GRADE_STRENGTH"] in ("0.5", 0.5)

    def test_unknown_key_ignored(self, client):
        """不在白名单里的 key 不该被写进去。"""
        r = client.post("/api/settings", json={"NOT_A_REAL_KEY": "x"})
        assert r.status_code == 200
        assert r.json()["written"] == {}


class TestJobLifecycle:
    """任务创建 → 查询 → 取消 → 删除。"""

    def test_create_and_delete_job(self, client):
        # 用空跑插件，不花钱
        r = client.post("/api/jobs", json={
            "project": "__api_test__", "chapter": 1, "target_shots": 1,
            "providers": {"script": "mock", "image": "placeholder",
                          "video": "null", "tts": "mock",
                          "bgm": "none", "edit": "rhythm"},
        })
        assert r.status_code == 200
        job = r.json()
        jid = job["id"]

        # 能查到
        r2 = client.get("/api/jobs/%s" % jid)
        assert r2.status_code == 200

        # 取消
        r3 = client.post("/api/jobs/%s/cancel" % jid)
        assert r3.status_code == 200

        # 删除
        r4 = client.delete("/api/jobs/%s" % jid)
        assert r4.status_code == 200

        # 删完查不到
        r5 = client.get("/api/jobs/%s" % jid)
        assert r5.status_code == 404

    def test_duplicate_submit_rejected(self, client):
        """同项目同集数连发两次，第二次应该被 409 拒绝。"""
        body = {"project": "__dup_test__", "chapter": 1, "target_shots": 1,
                "providers": {"script": "mock", "image": "placeholder",
                              "video": "null", "tts": "mock",
                              "bgm": "none", "edit": "rhythm"}}
        r1 = client.post("/api/jobs", json=body)
        assert r1.status_code == 200
        jid = r1.json()["id"]

        r2 = client.post("/api/jobs", json=body)
        assert r2.status_code == 409

        client.post("/api/jobs/%s/cancel" % jid)
        client.delete("/api/jobs/%s" % jid)

    def test_dry_run_on_existing_project_rejected(self, client, tmp_path):
        """空跑指向已有项目必须被拒（会覆盖真实数据）。"""
        # 造一个已有项目
        p = tmp_path / "projects" / "已有项目"
        (p / "chapter_001").mkdir(parents=True)

        r = client.post("/api/jobs", json={
            "project": "已有项目", "chapter": 1, "target_shots": 1,
            "providers": {"script": "mock", "image": "placeholder",
                          "video": "null", "tts": "mock",
                          "bgm": "none", "edit": "rhythm"},
        })
        assert r.status_code == 409
        assert "空跑" in r.json()["detail"]


class TestUsageReport:
    """多机成本上报接口。"""

    def test_report_without_key_rejected(self, client, monkeypatch):
        from manju import config
        monkeypatch.setattr(config, "SPEND_REPORT_KEY", "")
        r = client.post("/api/usage/report", json={"records": []})
        assert r.status_code == 403

    def test_report_wrong_key_rejected(self, client, monkeypatch):
        from manju import config
        monkeypatch.setattr(config, "SPEND_REPORT_KEY", "right-key")
        r = client.post("/api/usage/report", json={"records": []},
                        headers={"X-Report-Key": "wrong-key"})
        assert r.status_code == 401

    def test_report_correct_key_accepted(self, client, monkeypatch):
        from manju import config
        monkeypatch.setattr(config, "SPEND_REPORT_KEY", "test-key")
        r = client.post("/api/usage/report",
                        json={"records": [{
                            "node": "nodeB", "remote_id": "api-test-1",
                            "stage": "image", "cost_micro": 200000,
                            "ts": "2026-01-01T00:00:00"}]},
                        headers={"X-Report-Key": "test-key"})
        assert r.status_code == 200
        d = r.json()
        assert d["inserted"] == 1

    def test_report_too_many_records_rejected(self, client, monkeypatch):
        from manju import config
        monkeypatch.setattr(config, "SPEND_REPORT_KEY", "test-key")
        records = [{"node": "n", "remote_id": "r%d" % i}
                   for i in range(201)]
        r = client.post("/api/usage/report", json={"records": records},
                        headers={"X-Report-Key": "test-key"})
        assert r.status_code == 400


class TestPathTraversal:
    """路径穿越必须被挡住。"""

    def test_media_traversal(self, client):
        r = client.get("/media/../../../../windows/win.ini")
        assert r.status_code in (400, 403, 404)
        assert "for 16-bit" not in r.text

    def test_media_encoded_traversal(self, client):
        r = client.get("/media/%2e%2e%2f%2e%2e%2fetc%2fpasswd")
        assert r.status_code in (400, 403, 404)
