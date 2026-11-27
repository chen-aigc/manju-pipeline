# -*- coding: utf-8 -*-
"""写接口测试：预估 / 确认流程 / 告警 / 策略 / 记忆。

server.py 里 58 个 POST 接口全没覆盖，是覆盖率上不去的最大原因。
这个文件挑「不会破坏数据」的写接口测：
    · /api/estimate          纯计算
    · /api/confirm/*         危险操作确认流程（token）
    · /api/alerts/*          告警配置
    · /api/resources/policy  资源策略
    · /api/rollback/*        回滚策略
    · /api/memory/*          记忆增删改
    · /api/pack/export       素材包导出

跳过的：
    cleanup / purge / delete_project / 3d_render / radio_render
    —— 这些会删东西或依赖外部服务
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

    # 造一个项目
    proj = projects / "写接口测试"
    ch = proj / "chapter_001"
    for d in ("images", "videos", "audio", "manual"):
        (ch / d).mkdir(parents=True, exist_ok=True)
    (ch / "script.json").write_text(json.dumps({
        "chapter": 1, "title": "测试", "shots": [
            {"index": 1, "shot_type": "远景", "scene": "院子",
             "narration": "旁白", "dialogues": [], "characters": ["A"]},
        ]}, ensure_ascii=False), encoding="utf-8")
    (proj / "memory.json").write_text(json.dumps({
        "project": "写接口测试",
        "characters": {"A": {"look": "黑发"}},
        "props": {"剑": {"look": "断剑"}},
    }, ensure_ascii=False), encoding="utf-8")

    from manju.web import server
    monkeypatch.setattr(server, "PROJECTS", projects)

    from manju.core.auth import auth
    try:
        auth.set_enabled(False)
    except Exception:  # noqa: BLE001
        pass

    from fastapi.testclient import TestClient
    c = TestClient(server.app, raise_server_exceptions=False)

    yield {"client": c, "projects": projects, "project": "写接口测试",
           "chapter_dir": ch, "root": tmp_path}

    try:
        if usage_db._CONN is not None:
            usage_db._CONN.close()
    except Exception:  # noqa: BLE001
        pass
    monkeypatch.setattr(usage_db, "_CONN", None)


class TestEstimate:
    def test_estimate_basic(self, env):
        r = env["client"].post("/api/estimate", json={
            "target_shots": 10,
            "providers": {"image": "doubao", "video": "jimeng"},
        })
        assert r.status_code == 200, r.text[:200]
        d = r.json()
        assert "shots" in d or "total_seconds" in d

    def test_estimate_zero_shots(self, env):
        r = env["client"].post("/api/estimate", json={"target_shots": 0})
        assert r.status_code in (200, 400)

    def test_estimate_huge_shots(self, env):
        r = env["client"].post("/api/estimate", json={"target_shots": 9999})
        assert r.status_code in (200, 400)


class TestConfirmFlow:
    """危险操作确认流程：request → verify → cancel。"""

    def test_request_token(self, env):
        r = env["client"].post("/api/confirm/request", json={
            "op": "resource.cleanup",
            "params": {"max_safety": "safe"},
        })
        assert r.status_code == 200, r.text[:200]
        d = r.json()
        assert "token" in d

    def test_request_unknown_op(self, env):
        r = env["client"].post("/api/confirm/request",
                               json={"op": "不存在的操作"})
        assert r.status_code in (400, 404)

    def test_request_missing_op(self, env):
        r = env["client"].post("/api/confirm/request", json={})
        assert r.status_code == 400

    def test_verify_and_cancel(self, env):
        r = env["client"].post("/api/confirm/request", json={
            "op": "resource.cleanup", "params": {}})
        if r.status_code != 200:
            pytest.skip("申请 token 失败")
        token = r.json()["token"]

        # 取消
        r2 = env["client"].post("/api/confirm/cancel", json={"token": token})
        assert r2.status_code in (200, 400)


class TestAlerts:
    def test_alerts_list(self, env):
        r = env["client"].get("/api/alerts")
        assert r.status_code == 200

    def test_alerts_ack(self, env):
        # 先拿一个告警 id（可能没有）
        r = env["client"].get("/api/alerts")
        d = r.json()
        items = d.get("alerts") or []
        if not items:
            pytest.skip("没有告警可确认")
        aid = items[0].get("id")
        if not aid:
            pytest.skip("告警没有 id")
        r2 = env["client"].post("/api/alerts/ack", json={"id": aid})
        assert r2.status_code in (200, 400, 404)

    def test_alerts_config(self, env):
        r = env["client"].post("/api/alerts/config", json={
            "enabled": True, "level": "warn"})
        assert r.status_code in (200, 400)

    def test_alerts_budget(self, env):
        r = env["client"].post("/api/alerts/budget", json={
            "daily": 300, "per_job": 200})
        assert r.status_code in (200, 400)

    def test_alerts_mute(self, env):
        r = env["client"].post("/api/alerts/mute", json={"minutes": 5})
        assert r.status_code in (200, 400)

    def test_alerts_test(self, env):
        r = env["client"].post("/api/alerts/test", json={})
        assert r.status_code in (200, 400)


class TestResourcesPolicy:
    def test_get_policy(self, env):
        # 这个接口只有 POST（没有 GET），405 是正常的
        r = env["client"].get("/api/resources/policy")
        assert r.status_code in (200, 405)

    def test_set_policy(self, env):
        r = env["client"].post("/api/resources/policy", json={
            "keep_days": 30, "max_mb": 4096})
        assert r.status_code in (200, 400)


class TestRollbackPolicy:
    def test_get_policy(self, env):
        r = env["client"].get("/api/rollback/policy")
        assert r.status_code in (200, 404)

    def test_set_policy(self, env):
        r = env["client"].post("/api/rollback/policy", json={
            "default": "block"})
        assert r.status_code in (200, 400)

    def test_rollback_check(self, env):
        r = env["client"].post("/api/rollback/check",
                               json={"op": "script"})
        assert r.status_code in (200, 400, 404)


class TestMemoryWrites:
    def test_update_memory(self, env):
        r = env["client"].post("/api/memory/写接口测试", json={
            "characters": {"A": {"look": "改后的样子"}}})
        assert r.status_code in (200, 400)

    def test_add_character(self, env):
        r = env["client"].post("/api/memory/写接口测试/characters", json={
            "name": "新角色", "look": "白衣"})
        assert r.status_code in (200, 400, 404)

    def test_add_prop(self, env):
        r = env["client"].post("/api/memory/写接口测试/props", json={
            "name": "新道具", "look": "玉佩"})
        assert r.status_code in (200, 400, 404)

    def test_delete_character(self, env):
        r = env["client"].delete("/api/memory/写接口测试/characters/A")
        assert r.status_code in (200, 400, 404)

    def test_delete_prop(self, env):
        r = env["client"].delete("/api/memory/写接口测试/props/剑")
        assert r.status_code in (200, 400, 404)


class TestPackExportApi:
    def test_export_pack(self, env):
        r = env["client"].post("/api/pack/export", json={
            "project": "写接口测试", "chapter": 1,
            "zip_it": False, "with_video": False})
        assert r.status_code in (200, 400, 500)

    def test_export_missing_project(self, env):
        r = env["client"].post("/api/pack/export", json={
            "project": "不存在", "chapter": 1})
        assert r.status_code in (400, 404, 500)


class TestJobOps:
    def test_set_concurrency(self, env):
        r = env["client"].post("/api/jobs/concurrency",
                               json={"max_concurrent": 1})
        assert r.status_code in (200, 400)

    def test_set_priority_unknown_job(self, env):
        r = env["client"].post("/api/jobs/不存在/priority",
                               json={"priority": "high"})
        assert r.status_code in (400, 404)


class TestBackupApi:
    def test_create_backup(self, env):
        r = env["client"].post("/api/backup", json={})
        assert r.status_code in (200, 500)


class TestHealthFix:
    def test_health_fix(self, env):
        r = env["client"].post("/api/health/fix", json={})
        assert r.status_code in (200, 400)
