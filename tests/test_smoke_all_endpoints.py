# -*- coding: utf-8 -*-
"""全接口冒烟测试：把所有 GET 接口都调一遍。

为什么这么写：
    手写 134 个接口的测试不现实。这个测试自动遍历 FastAPI 的路由表，
    把每个 GET 接口都请求一次，验证「不 500」。
    这样能覆盖大量接口的入口逻辑和参数处理，是提升覆盖率最快的方式。

安全约束：
    · 只测 GET（只读，不会改数据）
    · 跳过危险前缀（cleanup / purge / delete / reset）
    · 路径参数用占位值填（不存在的 id，返回 404 是正常的）
"""
import re

import pytest

pytestmark = pytest.mark.timeout(180)

# 这些前缀的接口会真的改数据，跳过
DANGEROUS = ("cleanup", "purge", "delete", "reset", "clear",
             "shutdown", "restart", "kill")


@pytest.fixture
def smoke_client(tmp_path, monkeypatch):
    """干净环境 + TestClient。"""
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

    # 造一个项目，让带路径参数的接口有东西可查
    proj = projects / "冒烟测试项目"
    ch = proj / "chapter_001"
    for d in ("images", "videos", "audio", "manual"):
        (ch / d).mkdir(parents=True, exist_ok=True)
    (ch / "script.json").write_text(
        '{"chapter":1,"title":"测试","shots":[]}', encoding="utf-8")
    (proj / "memory.json").write_text(
        '{"project":"冒烟测试项目","characters":{}}', encoding="utf-8")

    from manju.web import server
    monkeypatch.setattr(server, "PROJECTS", projects)

    from manju.core.auth import auth
    try:
        auth.set_enabled(False)
    except Exception:  # noqa: BLE001
        pass

    from fastapi.testclient import TestClient
    c = TestClient(server.app, raise_server_exceptions=False)

    yield {"client": c, "server": server, "projects": projects}

    try:
        if usage_db._CONN is not None:
            usage_db._CONN.close()
    except Exception:  # noqa: BLE001
        pass
    monkeypatch.setattr(usage_db, "_CONN", None)


def _get_routes(server):
    """收集所有 GET 路由。

    为什么用 openapi() 而不是遍历 app.routes：
        新版 FastAPI 的 include_router 是懒展开的 ——
        app.routes 里存的是占位对象，遍历不到拆进 routers/ 的路由。
        重构第 5 步之后就出现过「只测到 44 个接口」的假报警。
        openapi() 是展开后的全量，且与 FastAPI 版本无关。
    """
    out = []
    spec = server.app.openapi()
    for path, ops in spec["paths"].items():
        if "get" not in ops:
            continue
        if not path.startswith("/api"):
            continue
        if any(d in path for d in DANGEROUS):
            continue
        out.append(path)
    return sorted(set(out))


def _fill_path(path):
    """把 /api/projects/{name}/{chapter} 这类占位符换成实际值。"""
    def repl(m):
        name = m.group(1)
        low = name.lower()
        if "project" in low or name == "name":
            return "冒烟测试项目"
        if "chapter" in low or name == "num":
            return "1"
        if "job" in low:
            return "不存在的任务"
        if "shot" in low:
            return "shot_01"
        if "id" in low:
            return "1"
        if "version" in low:
            return "1"
        return "1"

    return re.sub(r"\{([^}]+)\}", repl, path)


def test_all_get_endpoints_do_not_500(smoke_client):
    """所有 GET 接口都不该返回 5xx。

    允许的返回：200（正常）、400/403（参数或权限）、404（资源不存在）。
    不允许：500（服务端崩溃）—— 那说明代码有 bug。
    """
    c = smoke_client["client"]
    routes = _get_routes(smoke_client["server"])
    assert routes, "没找到任何 GET 路由"

    failures = []
    checked = 0
    for path in routes:
        url = _fill_path(path)
        try:
            r = c.get(url)
        except Exception as exc:  # noqa: BLE001
            failures.append((path, "EXC", repr(exc)[:100]))
            continue
        checked += 1
        if r.status_code >= 500:
            body = r.text[:150]
            failures.append((path, r.status_code, body))

    assert checked >= 50, "测到的接口太少（%d），路由表不对？" % checked
    assert not failures, (
        "有 %d 个 GET 接口返回了 5xx：\n%s"
        % (len(failures),
           "\n".join("  %s → %s %s" % f for f in failures[:10]))
    )


def test_all_get_endpoints_return_json_or_html(smoke_client):
    """能 200 的 GET 接口，返回内容不该是空的。"""
    c = smoke_client["client"]
    routes = _get_routes(smoke_client["server"])
    empty = []
    for path in routes:
        url = _fill_path(path)
        try:
            r = c.get(url)
        except Exception:  # noqa: BLE001
            continue
        if r.status_code == 200 and not r.content:
            empty.append(path)
    assert not empty, "这些接口返回了空内容：%s" % empty[:10]
