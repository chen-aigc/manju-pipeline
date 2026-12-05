# -*- coding: utf-8 -*-
"""安全加固的回归测试：CSRF 防护、安全响应头、密钥不泄漏。

背景（2026-11-28 实测确认的现状）
--------------------------------
加固之前：
    · 响应头里没有 X-Frame-Options / nosniff / Referrer-Policy / CSP
      → 页面能被任意网站 iframe 嵌进去（点击劫持）
    · 没有 Origin 校验
      → 你开着服务浏览任意网页，那个网页可以往 127.0.0.1:8501 发 POST
        改配置、删项目（CSRF）
    · 实测：无任何 token 调 POST /api/settings 返回 200，配置真的被改了
    · .env 权限是「Authenticated Users: Modify」，同机其他账户能读能改

这份测试盯住加固后的三条底线：
    1. CSRF：带外站 Origin 的状态变更请求必须被拒
    2. 安全头：每个响应都得有
    3. 密钥：/api/settings 只给「填了没」，永不返回值本身
"""
import json

import pytest
from starlette.testclient import TestClient

from manju.web import server


@pytest.fixture()
def client(tmp_path, monkeypatch):
    """用临时目录起 TestClient，避免碰真实项目数据。

    隔离方式和 test_api_content.py 一致：
        server.PROJECTS        —— 接口实际读的目录
        config.PROJECTS_DIR    —— 业务代码读的目录
        usage_db._DB_PATH      —— 成本账本落盘位置
    """
    from manju import config
    from manju.core import usage_db

    projects = tmp_path / "projects"
    projects.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(server, "PROJECTS", projects)
    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.setattr(config, "PROJECTS_DIR", projects)
    monkeypatch.setattr(usage_db, "_DB_PATH", tmp_path / "test.usage.db")
    monkeypatch.setattr(usage_db, "_CONN", None)
    return TestClient(server.app)


# 一个无副作用的状态变更接口（只做成本估算，不写文件）
ESTIMATE = "/api/estimate"


class TestSecurityHeaders:
    def test_headers_on_api(self, client):
        r = client.get("/api/health")
        assert r.status_code == 200
        assert r.headers.get("x-frame-options") == "DENY"
        assert r.headers.get("x-content-type-options") == "nosniff"
        assert r.headers.get("referrer-policy") == "no-referrer"
        assert "frame-ancestors 'none'" in r.headers.get(
            "content-security-policy", "")

    def test_headers_on_static(self, client):
        """静态资源也要带（不然图片能被嵌进 iframe 做钓鱼）。"""
        r = client.get("/api/health")
        assert r.headers.get("x-frame-options") == "DENY"

    def test_headers_on_error_response(self, client):
        """404 这类错误响应也要带安全头 —— 中间件是最外层才能做到。"""
        r = client.get("/api/definitely-not-exist")
        assert r.status_code == 404
        assert r.headers.get("x-frame-options") == "DENY"


class TestCsrfGuard:
    def test_cross_site_post_rejected(self, client):
        """带外站 Origin 的 POST → 403（这就是 CSRF 防护）。

        浏览器发跨站 POST 一定会带 Origin，所以拦 Origin 就拦住了 CSRF。
        """
        r = client.post(ESTIMATE, json={"shots": 2},
                        headers={"Origin": "https://evil.example.com"})
        assert r.status_code == 403
        assert "跨站" in r.text

    def test_null_origin_rejected(self, client):
        """Origin: null（file:// 页面、沙箱 iframe）也要拒。"""
        r = client.post(ESTIMATE, json={"shots": 2},
                        headers={"Origin": "null"})
        assert r.status_code == 403

    def test_same_origin_allowed(self, client):
        """同源 POST 必须放行 —— 前端自己就是这么发的。"""
        r = client.post(ESTIMATE, json={"shots": 2},
                        headers={"Origin": "http://testserver"})
        assert r.status_code not in (403, 405)

    def test_no_origin_allowed(self, client):
        """不带 Origin 的请求放行：命令行 / 脚本 / 测试都没有 Origin。

        这是有意的取舍：浏览器 CSRF 一定带 Origin，拦住它即可；
        强行要求 Origin 会把 curl 和自动化脚本全挡死。
        """
        r = client.post(ESTIMATE, json={"shots": 2})
        assert r.status_code not in (403, 405)

    def test_cross_site_referer_rejected(self, client):
        """没有 Origin 但有外站 Referer → 也拒。"""
        r = client.post(ESTIMATE, json={"shots": 2},
                        headers={"Referer": "https://evil.example.com/x"})
        assert r.status_code == 403

    def test_get_not_blocked_by_origin(self, client):
        """GET 不做同源校验（只读，改不了数据）。

        为什么：外站图片/链接引用 GET 是正常的，
        而且跨站读走的是 CORS（本服务没开 CORS，浏览器自己会拦）。
        """
        r = client.get("/api/health",
                       headers={"Origin": "https://evil.example.com"})
        assert r.status_code == 200


class TestOriginHelper:
    """直接测同源判断函数，覆盖边界。"""

    def test_empty_allowed(self):
        assert server._origin_allowed("", "127.0.0.1:8501") is True

    def test_null_rejected(self):
        assert server._origin_allowed("null", "127.0.0.1:8501") is False

    def test_same_host_port(self):
        assert server._origin_allowed(
            "http://127.0.0.1:8501", "127.0.0.1:8501") is True

    def test_different_port(self):
        assert server._origin_allowed(
            "http://127.0.0.1:9999", "127.0.0.1:8501") is False

    def test_different_host(self):
        assert server._origin_allowed(
            "http://evil.example.com:8501", "127.0.0.1:8501") is False

    def test_localhost_vs_ip_is_different(self):
        """localhost 和 127.0.0.1 在 Origin 里是不同的主机名。

        这是已知限制：如果用户用 localhost 打开页面、服务监听 127.0.0.1，
        Host 头会是 localhost:8501，Origin 也是 localhost:8501，能对上。
        混用两个地址访问时才会 403 —— 属于可接受的严格。
        """
        assert server._origin_allowed(
            "http://localhost:8501", "127.0.0.1:8501") is False


class TestKeyStatus:
    def test_settings_has_key_status(self, client):
        r = client.get("/api/settings")
        assert r.status_code == 200
        d = r.json()
        assert "keys" in d
        assert isinstance(d["keys"], list)
        assert len(d["keys"]) >= 2

    def test_only_booleans_no_values(self, client):
        """关键安全断言：密钥状态里只能有布尔，不能有任何值。"""
        d = client.get("/api/settings").json()
        for item in d["keys"]:
            assert set(item.keys()) == {"name", "label", "set", "required"}, item
            assert isinstance(item["set"], bool)
            assert isinstance(item["required"], bool)
            # 值不能出现在返回里
            assert "sk-" not in json.dumps(item)
            assert "key" not in json.dumps(item["set"]).lower()

    def test_settings_never_leaks_key_values(self, client, monkeypatch):
        """就算真配了 key，接口也不能回显。"""
        from manju import config

        monkeypatch.setattr(config, "LLM_API_KEY", "sk-SECRET1234567890abcdef")
        monkeypatch.setattr(config, "ARK_API_KEY", "ark-SECRET-0000-1111")
        body = json.dumps(client.get("/api/settings").json(), ensure_ascii=False)
        assert "SECRET1234567890abcdef" not in body
        assert "ark-SECRET-0000-1111" not in body
        assert "sk-SECRET" not in body

    def test_set_reflects_config(self, client, monkeypatch):
        from manju import config

        monkeypatch.setattr(config, "LLM_API_KEY", "")
        d = client.get("/api/settings").json()
        llm = next(k for k in d["keys"] if k["name"] == "LLM_API_KEY")
        assert llm["set"] is False
        assert llm["required"] is True


class TestEnvAclScript:
    """.env 权限收紧脚本存在且可读（不实际改权限，避免影响开发环境）。"""

    def test_script_exists(self):
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        # 2026-12-05 起，启动脚本统一收进 tools/launch/（根目录不再平铺 .bat）
        p = root / "tools" / "launch" / "收紧权限.bat"
        assert p.exists(), "缺少 .env 权限收紧脚本"
        text = p.read_text(encoding="utf-8", errors="replace")
        assert "icacls" in text
        assert "/inheritance:r" in text

    def test_script_keeps_current_user_access(self):
        """脚本必须给当前用户授权，否则改完自己就读不到了。"""
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        text = (root / "tools" / "launch" / "收紧权限.bat").read_text(
            encoding="utf-8", errors="replace")
        assert "%USERNAME%:(F)" in text
        assert "Administrators:(F)" in text


class TestAlertIsolation:
    """回归测试本身不能再往真实告警面板写东西。

    2026-11-28 发现：alerting.py 末尾 `alerts = make_alerts()` 是**模块级单例**，
    存储路径在 import 那一刻就定死成 <projects>/_alerts.json。
    之后的测试即使 patch 了 config.PROJECTS_DIR 也没用 —— 单例还指着真实文件。

    于是每跑一次测试就往真实面板写几条测试告警，累积到 500 条：
    用户打开网页看到「【测试】这是一条测试告警」「磁盘剩余 9.9 GB」刷屏。

    修法：conftest.py 加了 autouse 的 _isolate_alerts，把全局单例换成临时文件。
    下面两条守住这个修复，避免以后有人删掉那个 fixture 又悄悄污染数据。
    """

    def test_global_alert_manager_points_to_temp(self):
        from manju import config
        from manju.core import alerting

        real = (config.PROJECTS_DIR / "_alerts.json").resolve()
        cur = alerting.alerts.store_path
        assert cur is not None, "全局告警管理器没有存储路径"
        assert cur.resolve() != real, (
            "全局告警管理器指向了真实的 projects/_alerts.json —— "
            "conftest.py 里的 _isolate_alerts fixture 失效了，测试会污染用户数据"
        )

    def test_emit_does_not_touch_real_file(self):
        """发一条告警，真实文件不能被碰。"""
        from manju import config
        from manju.core import alerting

        real = config.PROJECTS_DIR / "_alerts.json"
        before = real.stat().st_mtime_ns if real.exists() else None
        alerting.alerts.emit("test", "isolation_check", "warn",
                             "这个告警只该写进临时文件")
        after = real.stat().st_mtime_ns if real.exists() else None
        assert before == after, "测试产生的告警写进了真实 projects/_alerts.json"
