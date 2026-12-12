# -*- coding: utf-8 -*-
"""操作审计的测试：记录 / 读取 / 汇总 / 中间件自动埋点。

为什么测：
    审计的意义是「出问题能查到谁改的」。它静默失效最可怕 ——
    页面照样能点，日志却断了，等真出事才发现没有记录。
"""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))


def test_record_and_recent(tmp_path, monkeypatch):
    from manju.core import audit

    log = tmp_path / "audit.jsonl"
    monkeypatch.setenv("MANJU_AUDIT_LOG", str(log))

    audit.record("小王", "POST", "/api/jobs", 200, ms=12, ip="127.0.0.1")
    audit.record("小李", "DELETE", "/api/jobs/1", 500, ms=3, ip="127.0.0.1")

    rows = audit.recent(limit=10)
    assert len(rows) == 2
    assert rows[0]["user"] == "小李"        # 倒序：最新在前
    assert rows[0]["status"] == 500
    assert rows[1]["method"] == "POST"


def test_recent_filters_by_path(tmp_path, monkeypatch):
    from manju.core import audit

    monkeypatch.setenv("MANJU_AUDIT_LOG", str(tmp_path / "a.jsonl"))
    audit.record("a", "POST", "/api/settings", 200)
    audit.record("b", "POST", "/api/jobs", 200)

    only_settings = audit.recent(limit=10, path_filter="/api/settings")
    assert len(only_settings) == 1
    assert only_settings[0]["path"] == "/api/settings"


def test_recent_skips_broken_lines(tmp_path, monkeypatch):
    from manju.core import audit

    log = tmp_path / "a.jsonl"
    log.write_text('{"user": "ok", "path": "/api/x"}\nbroken line\n', encoding="utf-8")
    monkeypatch.setenv("MANJU_AUDIT_LOG", str(log))
    rows = audit.recent(limit=10)
    assert len(rows) == 1 and rows[0]["user"] == "ok"


def test_summary_counts_users_and_failures(tmp_path, monkeypatch):
    from manju.core import audit

    monkeypatch.setenv("MANJU_AUDIT_LOG", str(tmp_path / "a.jsonl"))
    audit.record("小王", "POST", "/api/jobs", 200)
    audit.record("小王", "POST", "/api/jobs", 200)
    audit.record("小李", "DELETE", "/api/jobs/1", 404)

    s = audit.summary(days=1)
    assert s["total"] == 3
    assert s["by_user"]["小王"] == 2
    assert s["failed"] == 1


def test_middleware_records_write_and_ignores_read(tmp_path, monkeypatch):
    """写操作要落审计；读操作不落（否则日志被 GET 淹没）。"""
    from fastapi.testclient import TestClient

    from manju.web.server import app

    log = tmp_path / "audit.jsonl"
    monkeypatch.setenv("MANJU_AUDIT_LOG", str(log))

    c = TestClient(app)
    assert c.post("/api/jobs/concurrency", json={"max_concurrent": 2}).status_code == 200
    assert c.get("/api/health").status_code == 200

    rows = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines() if x.strip()]
    paths = [r["path"] for r in rows]
    assert "/api/jobs/concurrency" in paths
    assert "/api/health" not in paths
    assert rows[0]["method"] == "POST"
    assert rows[0]["status"] == 200


def test_audit_endpoint_returns_items(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from manju.core import audit
    from manju.web.server import app

    monkeypatch.setenv("MANJU_AUDIT_LOG", str(tmp_path / "audit.jsonl"))
    audit.record("本机", "POST", "/api/jobs", 200)

    c = TestClient(app)
    r = c.get("/api/audit-log", params={"limit": 5})
    assert r.status_code == 200
    data = r.json()
    assert data["items"] and data["items"][0]["path"] == "/api/jobs"
    assert "summary" in data

def test_recent_filters_combined(tmp_path, monkeypatch):
    """组合筛选：人 + 方法 + 时间窗 + 只看失败（界面上的四个条件）。"""
    from manju.core import audit

    monkeypatch.setenv("MANJU_AUDIT_LOG", str(tmp_path / "a.jsonl"))
    audit.record("小王", "POST", "/api/settings", 200)
    audit.record("小王", "POST", "/api/jobs", 403)
    audit.record("小李", "DELETE", "/api/jobs/1", 200)

    assert [r["user"] for r in audit.recent(100, user="小王")] == ["小王", "小王"]
    assert [r["method"] for r in audit.recent(100, method="delete")] == ["DELETE"]
    failed = audit.recent(100, only_failed=True)
    assert len(failed) == 1 and failed[0]["status"] == 403
    assert len(audit.recent(100, minutes=5)) == 3
    assert audit.recent(100, user="不存在") == []


def test_audit_api_accepts_filters(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from manju.core import audit
    from manju.web.server import app

    monkeypatch.setenv("MANJU_AUDIT_LOG", str(tmp_path / "a.jsonl"))
    audit.record("小王", "POST", "/api/settings", 200)
    audit.record("小李", "DELETE", "/api/jobs/1", 500)

    c = TestClient(app)
    r = c.get("/api/audit-log", params={"user": "小王"})
    assert r.status_code == 200
    assert all(x["user"] == "小王" for x in r.json()["items"])

    r2 = c.get("/api/audit-log", params={"failed": 1})
    assert [x["status"] for x in r2.json()["items"]] == [500]
