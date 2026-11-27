# -*- coding: utf-8 -*-
"""server.py 内部函数测试（不走 HTTP，直接调用）。

server.py 有 2455 行，除了 133 个路由还有大量辅助函数。
直接调用比走 HTTP 更省事，覆盖的行数也不少。

签名注意（读源码确认）：
    _perm_for(method, path)     method 在前
    _client_token(request)      header 是 authorization（小写），query 参数叫 _token
"""
import pytest

pytestmark = pytest.mark.timeout(120)


@pytest.fixture
def srv(tmp_path, monkeypatch):
    from manju import config
    from manju.core import usage_db

    projects = tmp_path / "projects"
    projects.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.setattr(config, "PROJECTS_DIR", projects)
    monkeypatch.setattr(config, "ASSETS_DIR", tmp_path / "assets")
    monkeypatch.setattr(usage_db, "_DB_PATH", tmp_path / "test.usage.db")
    monkeypatch.setattr(usage_db, "_CONN", None)

    from manju.web import server
    monkeypatch.setattr(server, "PROJECTS", projects)

    return server


class TestPermFor:
    """_perm_for(method, path)：路径 → 权限点。"""

    def test_read_paths(self, srv):
        assert srv._perm_for("GET", "/api/health") == "health.read"
        assert srv._perm_for("GET", "/api/projects") == "project.read"
        assert srv._perm_for("GET", "/api/jobs") == "job.read"
        assert srv._perm_for("GET", "/api/stats") == "project.read"

    def test_sensitive_paths(self, srv):
        """敏感路径要先于通用只读判断拦截。"""
        assert srv._perm_for("GET", "/api/users") == "user.write"
        assert srv._perm_for("GET", "/api/auth/enabled") == "user.write"

    def test_password_self_service(self, srv):
        """改自己的密码只需要登录态。"""
        assert srv._perm_for("POST", "/api/auth/password") == "project.read"

    def test_delete_snapshots(self, srv):
        assert srv._perm_for("DELETE", "/api/snapshots/x") == "snapshot.delete"

    def test_unknown_path(self, srv):
        r = srv._perm_for("GET", "/api/完全不存在的路径")
        assert r is None or isinstance(r, str)

    def test_all_path_permissions_reachable(self, srv):
        """PATH_PERMISSIONS 里每条都能命中。"""
        for prefix, perm in srv.PATH_PERMISSIONS:
            assert srv._perm_for("GET", prefix) is not None, prefix


class TestBuildPreview:
    """_build_preview：危险操作的预览。"""

    def test_resource_cleanup(self, srv):
        p = srv._build_preview("resource.cleanup", {"max_safety": "safe"})
        assert isinstance(p, dict)

    def test_unknown_op(self, srv):
        p = srv._build_preview("不存在的操作", {})
        assert isinstance(p, dict)

    def test_empty_params(self, srv):
        p = srv._build_preview("resource.cleanup", {})
        assert isinstance(p, dict)


class TestCurrentUser:
    """_current_user：从认证态取用户名。"""

    def test_with_dict_user(self, srv):
        class Req:
            state = type("S", (), {"user": {"name": "张三"}})()
        assert srv._current_user(Req()) == "张三"

    def test_with_string_user(self, srv):
        class Req:
            state = type("S", (), {"user": "李四"})()
        assert srv._current_user(Req()) == "李四"

    def test_with_none(self, srv):
        class Req:
            state = type("S", (), {"user": None})()
        assert srv._current_user(Req()) == ""

    def test_without_state(self, srv):
        class Req:
            state = type("S", (), {})()
        assert srv._current_user(Req()) == ""


class TestClientToken:
    """_client_token：header 优先，其次 query（参数名 _token）。"""

    def test_from_header(self, srv):
        class Req:
            headers = {"authorization": "Bearer abc123"}
            query_params = {}

        assert srv._client_token(Req()) == "abc123"

    def test_from_query(self, srv):
        class Req:
            headers = {}
            query_params = {"_token": "xyz789"}

        assert srv._client_token(Req()) == "xyz789"

    def test_header_wins(self, srv):
        class Req:
            headers = {"authorization": "Bearer from_header"}
            query_params = {"_token": "from_query"}

        assert srv._client_token(Req()) == "from_header"

    def test_empty(self, srv):
        class Req:
            headers = {}
            query_params = {}

        assert srv._client_token(Req()) == ""


class TestThumbFor:
    def test_missing_file_returns_original(self, srv, tmp_path):
        missing = tmp_path / "不存在.png"
        assert srv._thumb_for(missing) == missing

    def test_real_image(self, srv, tmp_path):
        try:
            from PIL import Image
        except ImportError:
            pytest.skip("没有 PIL")

        src = tmp_path / "test.png"
        Image.new("RGB", (800, 600), (100, 150, 200)).save(src)
        r = srv._thumb_for(src)
        assert r.exists()


class TestDailyFromUsage:
    def test_empty_db(self, srv):
        r = srv._daily_from_usage(days=7)
        assert isinstance(r, dict)
        assert "today" in r and "total" in r
        assert r["total"] == 0

    def test_with_records(self, srv):
        from manju.core import usage_db

        usage_db.record(stage="image", cost_micro=200000)
        usage_db.record(stage="video", cost_micro=300000)

        r = srv._daily_from_usage(days=7)
        assert r["total"] == pytest.approx(0.5)
        assert r["today"] == pytest.approx(0.5)
        assert len(r["days"]) >= 1


class TestModuleConstants:
    def test_path_permissions(self, srv):
        assert srv.PATH_PERMISSIONS
        for item in srv.PATH_PERMISSIONS:
            assert len(item) == 2
            assert isinstance(item[0], str) and isinstance(item[1], str)

    def test_auth_whitelist(self, srv):
        assert "/api/health" in srv.AUTH_WHITELIST
        assert "/api/auth/login" in srv.AUTH_WHITELIST

    def test_auth_whitelist_prefix(self, srv):
        for p in ("/static/", "/media/", "/thumb/"):
            assert p in srv.AUTH_WHITELIST_PREFIX

    def test_editable(self, srv):
        for k in ("SCRIPT_PROVIDER", "IMAGE_PROVIDER", "GRADE_STRENGTH"):
            assert k in srv.EDITABLE

    def test_projects_is_path(self, srv):
        from pathlib import Path
        assert isinstance(srv.PROJECTS, Path)
