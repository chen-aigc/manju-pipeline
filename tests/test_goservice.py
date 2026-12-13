# -*- coding: utf-8 -*-
"""Go 服务层客户端测试：请求构造、幂等、轮询、错误处理（不依赖真实服务）。

为什么不启真服务：
    单元测试要能在 CI 里跑，不依赖 8600 端口和 Go 二进制；真链路用
    tools/ops/混血演示.py 手动验证。
"""
import io
import json
import sys
import urllib.error
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from manju.core.goservice import GoService, GoServiceError  # noqa: E402


class FakeResponse:
    """最小可用的 urlopen 上下文管理器替身。"""

    def __init__(self, payload):
        self._body = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def patch_urlopen(monkeypatch, handler):
    """把 urllib.request.urlopen 换成 handler(req) -> FakeResponse，返回调用记录。"""
    calls = []

    def fake(req, timeout=None):
        calls.append({"url": req.full_url, "method": req.get_method(),
                      "body": req.data})
        return handler(req)

    monkeypatch.setattr("manju.core.goservice.urllib.request.urlopen", fake)
    return calls


def test_health(monkeypatch):
    patch_urlopen(monkeypatch, lambda req: FakeResponse({"ok": True, "workers": 4,
                                                         "queued": 0, "running": 0}))
    svc = GoService("http://127.0.0.1:8600")
    assert svc.health()["workers"] == 4


def test_submit_payload(monkeypatch):
    calls = patch_urlopen(monkeypatch, lambda req: FakeResponse({"id": "abc", "created": True}))
    svc = GoService("http://127.0.0.1:8600")
    job_id, created = svc.submit("一集", ["python", "-c", "print(1)"], cwd="D:/x",
                                 timeout_sec=60, idem_key="k1")
    assert job_id == "abc" and created is True
    body = json.loads(calls[0]["body"].decode("utf-8"))
    assert body["argv"] == ["python", "-c", "print(1)"]
    assert body["idem_key"] == "k1" and body["timeout_sec"] == 60


def test_submit_empty_argv():
    svc = GoService("http://127.0.0.1:8600")
    try:
        svc.submit("空", [])
    except GoServiceError:
        return
    raise AssertionError("空 argv 应该报错")


def test_wait_polls_until_final(monkeypatch):
    states = iter([
        {"id": "j1", "status": "queued"},
        {"id": "j1", "status": "running"},
        {"id": "j1", "status": "succeeded", "stdout": "done"},
    ])
    patch_urlopen(monkeypatch, lambda req: FakeResponse(next(states)))
    svc = GoService("http://127.0.0.1:8600")
    job = svc.wait("j1", poll=0.01, timeout=5)
    assert job["status"] == "succeeded" and job["stdout"] == "done"


def test_http_error_becomes_go_service_error(monkeypatch):
    payload = json.dumps({"error": "任务不存在"}, ensure_ascii=False).encode("utf-8")

    class Err(urllib.error.HTTPError):
        def __init__(self):
            super().__init__("http://x", 404, "not found", {}, io.BytesIO(payload))

        def read(self, *a):
            return payload

    def boom(req, timeout=None):
        raise Err()

    monkeypatch.setattr("manju.core.goservice.urllib.request.urlopen", boom)
    svc = GoService("http://127.0.0.1:8600")
    try:
        svc.get("nope")
    except GoServiceError as exc:
        assert "404" in str(exc)
        return
    raise AssertionError("404 应转成 GoServiceError")


def test_env_default_url(monkeypatch):
    monkeypatch.setenv("MANJU_GO_SERVICE", "http://127.0.0.1:9999/")
    assert GoService().base_url == "http://127.0.0.1:9999"


def test_cancel(monkeypatch):
    patch_urlopen(monkeypatch, lambda req: FakeResponse({"cancelled": True}))
    assert GoService("http://127.0.0.1:8600").cancel("j1") is True
