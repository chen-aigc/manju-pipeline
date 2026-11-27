# -*- coding: utf-8 -*-
"""权限和用户管理测试。

API 要点（看源码确认过）：
    login(name, pwd)  → (token, 用户信息) 或 (None, 错误)
    verify(token)     → 用户信息 或 None
    logout(token)
    can(user, perm)   → 鉴权**关闭**时永远 True（本地单机模式的设计）

安全背景：2026-11-26 修过一个真漏洞 ——
危险操作的用户身份可以从请求体伪造（payload.get("user")），
任何人写 {"user": "admin"} 就能把责任推给别人。
"""
import json

import pytest


@pytest.fixture
def am(tmp_path):
    """干净的 AuthManager（用临时文件，不碰真实的 _users.json）。"""
    from manju.core.auth import AuthManager

    a = AuthManager(tmp_path / "_users.json")
    # 权限测试必须在鉴权开启状态下做，否则 can() 永远 True
    a.set_enabled(True)
    return a


def _login(am, name, pwd):
    """login 返回 (token, info)，这里只要 token。"""
    tok, _info = am.login(name, pwd)
    return tok


class TestRoleMatrix:
    def test_roles(self):
        from manju.core.auth import ROLE_INFO

        assert "admin" in ROLE_INFO
        assert "viewer" in ROLE_INFO
        assert len(ROLE_INFO) >= 3

    def test_permissions_structure(self):
        """PERMISSIONS 是 {权限点: [允许的角色]}。"""
        from manju.core.auth import PERMISSIONS

        assert PERMISSIONS
        for perm, roles in PERMISSIONS.items():
            assert isinstance(perm, str) and "." in perm
            assert isinstance(roles, (list, tuple, set))
            assert len(roles) > 0

    def test_admin_has_all(self):
        from manju.core.auth import PERMISSIONS

        for perm, roles in PERMISSIONS.items():
            assert "admin" in roles, "admin 缺权限: %s" % perm

    def test_viewer_has_subset(self):
        from manju.core.auth import PERMISSIONS

        admin_only = [p for p, rs in PERMISSIONS.items()
                      if set(rs) == {"admin"}]
        viewer_perms = [p for p, rs in PERMISSIONS.items() if "viewer" in rs]
        # viewer 不该有 admin 专属权限
        for p in admin_only:
            assert p not in viewer_perms


class TestPasswordHashing:
    def test_password_not_stored_plain(self, am):
        am.add_user("u1", "Secret123!", role="viewer", force=True)
        raw = am.store_path.read_text(encoding="utf-8")
        assert "Secret123!" not in raw

    def test_hash_uses_pbkdf2(self, am):
        am.add_user("u1", "Secret123!", role="viewer", force=True)
        data = json.loads(am.store_path.read_text(encoding="utf-8"))
        u = (data.get("users") or {}).get("u1") or {}
        assert u.get("hash")
        assert u.get("salt")
        assert int(u.get("iter") or 0) >= 100000, "迭代次数太少"

    def test_same_password_different_salt(self, am):
        am.add_user("u1", "SamePass123!", role="viewer", force=True)
        am.add_user("u2", "SamePass123!", role="viewer", force=True)
        data = json.loads(am.store_path.read_text(encoding="utf-8"))
        users = data["users"]
        assert users["u1"]["hash"] != users["u2"]["hash"]


class TestLogin:
    def test_login_success(self, am):
        am.add_user("u1", "Secret123!", role="viewer", force=True)
        tok, info = am.login("u1", "Secret123!")
        assert tok
        assert info is None or isinstance(info, (dict, str))

    def test_login_wrong_password(self, am):
        am.add_user("u1", "Secret123!", role="viewer", force=True)
        tok, err = am.login("u1", "错误密码")
        assert tok is None
        assert err

    def test_login_unknown_user(self, am):
        tok, err = am.login("不存在", "x")
        assert tok is None
        assert err

    def test_login_disabled_user(self, am):
        am.add_user("u1", "Secret123!", role="viewer", force=True)
        am.update_user("u1", disabled=True)
        tok, err = am.login("u1", "Secret123!")
        assert tok is None
        assert "禁用" in (err or "") or err

    def test_verify_token(self, am):
        am.add_user("u1", "Secret123!", role="viewer", force=True)
        tok = _login(am, "u1", "Secret123!")
        u = am.verify(tok)
        assert u is not None
        assert u.get("name") == "u1"

    def test_verify_bad_token(self, am):
        assert am.verify("随便一个假token") is None

    def test_verify_tampered_token(self, am):
        """改一个字符的 token 必须失效（HMAC 校验）。"""
        am.add_user("u1", "Secret123!", role="viewer", force=True)
        tok = _login(am, "u1", "Secret123!")
        tampered = tok[:-1] + ("a" if tok[-1] != "a" else "b")
        assert am.verify(tampered) is None

    def test_logout_revokes(self, am):
        am.add_user("u1", "Secret123!", role="viewer", force=True)
        tok = _login(am, "u1", "Secret123!")
        am.logout(tok)
        assert am.verify(tok) is None

    def test_password_change_invalidates_old_tokens(self, am):
        """改密码之后，旧 token 必须失效。"""
        am.add_user("u1", "OldPass123!", role="viewer", force=True)
        tok = _login(am, "u1", "OldPass123!")
        assert am.verify(tok) is not None

        am.set_password("u1", "NewPass456!", force=True)
        assert am.verify(tok) is None, "改密码后旧 token 还能用，是安全漏洞"


class TestUserManagement:
    def test_list_users(self, am):
        am.add_user("u1", "Secret123!", role="viewer", force=True)
        users = am.list_users()
        assert any(u.get("name") == "u1" for u in users)

    def test_list_users_no_secrets(self, am):
        """列表接口不能把 hash / salt 返回出去。"""
        am.add_user("u1", "Secret123!", role="viewer", force=True)
        users = am.list_users()
        u = next(x for x in users if x.get("name") == "u1")
        assert "hash" not in u
        assert "salt" not in u

    def test_get_user(self, am):
        am.add_user("u1", "Secret123!", role="viewer", force=True)
        u = am.get_user("u1")
        assert u and u.get("name") == "u1"

    def test_set_password(self, am):
        am.add_user("u1", "OldPass123!", role="viewer", force=True)
        am.set_password("u1", "NewPass456!", force=True)
        assert _login(am, "u1", "NewPass456!")
        assert am.login("u1", "OldPass123!")[0] is None

    def test_delete_user(self, am):
        am.add_user("u1", "Secret123!", role="viewer", force=True)
        am.delete_user("u1")
        assert am.get_user("u1") is None


class TestPermissions:
    def test_admin_can_all(self, am):
        from manju.core.auth import PERMISSIONS

        am.add_user("a1", "Secret123!", role="admin", force=True)
        u = am.get_user("a1")
        for perm in PERMISSIONS:
            assert am.can(u, perm), "admin 缺权限: %s" % perm

    def test_viewer_cannot_admin_only(self, am):
        from manju.core.auth import PERMISSIONS

        am.add_user("v1", "Secret123!", role="viewer", force=True)
        u = am.get_user("v1")
        admin_only = [p for p, rs in PERMISSIONS.items()
                      if set(rs) == {"admin"}]
        assert admin_only, "应该有 admin 专属权限"
        for perm in admin_only:
            assert not am.can(u, perm), "viewer 不该有 %s" % perm

    def test_viewer_can_read(self, am):
        am.add_user("v1", "Secret123!", role="viewer", force=True)
        u = am.get_user("v1")
        assert am.can(u, "project.read")

    def test_disabled_auth_allows_all(self, am):
        """鉴权关闭时任何人都当 admin（本地单机模式的设计）。"""
        am.set_enabled(False)
        assert am.can(None, "settings.write")


class TestEnabled:
    def test_toggle(self, am):
        am.set_enabled(False)
        assert not am.enabled()
        am.set_enabled(True)
        assert am.enabled()


class TestPasswordStrength:
    def test_weak_password_rejected(self):
        from manju.core.auth import validate_password

        ok, _why = validate_password("123")
        assert not ok, "弱密码该被拒"

    def test_strong_password_accepted(self):
        from manju.core.auth import validate_password

        ok, why = validate_password("Str0ng!Pass#2026")
        assert ok, why

    def test_strength_score(self):
        from manju.core.auth import password_strength

        weak = password_strength("123")
        strong = password_strength("Str0ng!Pass#2026")
        assert strong > weak

class TestAuthEnabledConfig:
    """AUTH_ENABLED 环境变量的三态行为。

    这个开关有三种取值，语义不同：
        ""（留空）→ None  → 沿用 _users.json 里存的值（Web 端开关按钮写的那份）
        "0"       → False → 强制关闭
        "1"       → True  → 强制开启

    为什么重要：
        原来只有 _users.json 一个来源，换台机器部署时 .env 里改了不生效，
        还得手工改 JSON；而且鉴权关闭时改 JSON 要停服务才不会被内存覆盖。
        加上这一层后，部署只改 .env 就行，页面开关也还能用。
    """

    @staticmethod
    def _reload_config(monkeypatch, value):
        """按指定 AUTH_ENABLED 值重新加载 config 模块。"""
        import importlib

        if value is None:
            monkeypatch.delenv("AUTH_ENABLED", raising=False)
        else:
            monkeypatch.setenv("AUTH_ENABLED", value)

        from manju import config
        importlib.reload(config)
        return config

    def test_empty_means_none(self, monkeypatch):
        """留空 → None（表示「不强制，用文件里的值」）。"""
        cfg = self._reload_config(monkeypatch, "")
        assert cfg.AUTH_ENABLED is None

    def test_zero_means_false(self, monkeypatch):
        cfg = self._reload_config(monkeypatch, "0")
        assert cfg.AUTH_ENABLED is False

    def test_one_means_true(self, monkeypatch):
        cfg = self._reload_config(monkeypatch, "1")
        assert cfg.AUTH_ENABLED is True

    def test_boolean_words(self, monkeypatch):
        """支持 true/false/no/off 这些常见写法。"""
        for word, expect in (("true", True), ("false", False),
                            ("no", False), ("off", False),
                            ("yes", True)):
            cfg = self._reload_config(monkeypatch, word)
            assert cfg.AUTH_ENABLED is expect, word

    def test_make_auth_forces_enabled(self, monkeypatch, tmp_path):
        """.env 写 1 → make_auth 把文件里的 false 覆盖成 true。"""
        from manju import config
        from manju.core.auth import AuthManager
        from manju.core import auth as auth_mod

        store = tmp_path / "_users.json"
        AuthManager(store).set_enabled(False)     # 文件里先放 false

        monkeypatch.setattr(config, "PROJECTS_DIR", tmp_path)
        monkeypatch.setattr(config, "AUTH_ENABLED", True)

        a = auth_mod.make_auth()
        assert a.enabled() is True, ".env 强制开启没生效"
        # 文件也要跟着改，否则重启后又被读回 false
        assert AuthManager(store).enabled() is True, "没写回文件"

    def test_make_auth_forces_disabled(self, monkeypatch, tmp_path):
        """.env 写 0 → make_auth 把文件里的 true 覆盖成 false。"""
        from manju import config
        from manju.core.auth import AuthManager
        from manju.core import auth as auth_mod

        store = tmp_path / "_users.json"
        AuthManager(store).set_enabled(True)

        monkeypatch.setattr(config, "PROJECTS_DIR", tmp_path)
        monkeypatch.setattr(config, "AUTH_ENABLED", False)

        a = auth_mod.make_auth()
        assert a.enabled() is False
        assert AuthManager(store).enabled() is False

    def test_make_auth_keeps_file_value_when_none(self, monkeypatch, tmp_path):
        """.env 留空 → 不改文件里的值（Web 端开关才能生效）。"""
        from manju import config
        from manju.core.auth import AuthManager
        from manju.core import auth as auth_mod

        store = tmp_path / "_users.json"
        AuthManager(store).set_enabled(True)

        monkeypatch.setattr(config, "PROJECTS_DIR", tmp_path)
        monkeypatch.setattr(config, "AUTH_ENABLED", None)

        a = auth_mod.make_auth()
        assert a.enabled() is True, "留空时不该动文件里的值"
