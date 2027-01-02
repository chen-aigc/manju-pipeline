# -*- coding: utf-8 -*-
"""鉴权/用户、单集与素材路由的离线分支测试（auth.py / chapters.py / assets.py）。

为什么补这一组：
    鉴权页的「谁能改谁」、单集的重做/删除/上传、素材替换与还原，
    都是会改动磁盘或账号的写操作。以前只测过接口存在，没有测
    「未登录/权限不足/确认 token 缺失/文件不合法」时是否真的被拦住，
    也没有验证写操作之后的磁盘状态。

测试边界：
    鉴权使用 tmp_path 下独立的 AuthManager（不动真实 _users.json）；
    项目、素材、回收站、审计日志全部落在 tmp_path；危险操作通知静默；
    LLM/TTS/ffmpeg/ComfyUI 等外部依赖要么不涉及，要么被 mock。
"""
import io
import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest


class _OffAuth:
    """关掉鉴权的替身，避免改动真实 _users.json。"""

    def enabled(self):
        return False

    def can(self, user, perm):
        return True

    def verify(self, token):
        return None


@pytest.fixture(autouse=True)
def _silence_danger(monkeypatch):
    """危险操作成功后的飞书通知/历史与测试无关，统一静默。"""
    from manju.core.danger import danger

    monkeypatch.setattr(danger, "notify", lambda *a, **k: None)
    monkeypatch.setattr(danger, "log", lambda *a, **k: None)


def _token(op, params):
    """在内存里申请一次性确认 token。"""
    from manju.core.danger import danger

    resp, err = danger.request(op, params)
    assert err == "", err
    return resp["token"]


def _png_bytes(width=32, height=32):
    """生成一张能被 integrity 校验通过的最小 PNG。"""
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (width, height), (10, 20, 30)).save(buf, "PNG")
    return buf.getvalue()


# ================================================================ auth.py
@pytest.fixture
def auth_env(tmp_path, monkeypatch):
    """独立用户库 + 开启鉴权 + TestClient。"""
    from manju.core import usage_db
    from manju.core.auth import AuthManager

    am = AuthManager(tmp_path / "_users.json")
    # AuthManager 初始化时会建一个随机密码的 admin；这里改成测试已知密码。
    am.set_password("admin", "AdminPass123!", force=True)
    am.add_user("viewer", "ViewerPass123!", role="viewer", force=True)
    am.set_enabled(True)
    admin_tok, _ = am.login("admin", "AdminPass123!")
    viewer_tok, _ = am.login("viewer", "ViewerPass123!")
    assert admin_tok and viewer_tok

    monkeypatch.setattr(usage_db, "_DB_PATH", tmp_path / "test.usage.db")
    monkeypatch.setattr(usage_db, "_CONN", None)
    monkeypatch.setenv("MANJU_AUDIT_LOG", str(tmp_path / "audit.jsonl"))
    try:
        usage_db._QUEUE.clear()
    except Exception:  # noqa: BLE001
        pass

    from manju.web import server
    from manju.web.routers import auth as auth_router

    # 路由和中间件各持有一个 auth 引用，两处都要换成临时用户库。
    monkeypatch.setattr(server, "auth", am)
    monkeypatch.setattr(auth_router, "auth", am)
    server.http_limiter._hits.clear()

    from fastapi.testclient import TestClient

    client = TestClient(server.app, raise_server_exceptions=False)
    yield {"client": client, "am": am, "admin": admin_tok,
           "viewer": viewer_tok}

    try:
        if usage_db._CONN is not None:
            usage_db._CONN.close()
    except Exception:  # noqa: BLE001
        pass
    monkeypatch.setattr(usage_db, "_CONN", None)


def _headers(tok):
    return {"Authorization": f"Bearer {tok}"}


class TestAuthLoginAndSelf:
    def test_status_is_public_and_reports_enabled(self, auth_env):
        r = auth_env["client"].get("/api/auth/status")
        assert r.status_code == 200
        d = r.json()
        assert d["enabled"] is True
        assert d["has_users"] is True
        assert {x["name"] for x in d["roles"]} == {
            "admin", "operator", "viewer", "guest"}

    def test_login_success_returns_token_and_user(self, auth_env):
        c = auth_env["client"]
        r = c.post("/api/auth/login", json={
            "username": "admin", "password": "AdminPass123!"})
        assert r.status_code == 200, r.text[:200]
        d = r.json()
        assert d["ok"] is True
        assert d["token"]
        assert d["user"]["name"] == "admin"
        assert d["user"]["role"] == "admin"

        r = c.get("/api/auth/me", headers=_headers(d["token"]))
        assert r.status_code == 200
        assert r.json()["name"] == "admin"

    def test_login_bad_credentials_and_disabled_account(self, auth_env):
        c = auth_env["client"]
        r = c.post("/api/auth/login", json={
            "username": "admin", "password": "wrong"})
        assert r.status_code == 401
        assert r.json()["detail"] == "用户名或密码错误"

        am = auth_env["am"]
        am.add_user("blocked", "BlockedPass123!", role="viewer", force=True)
        am.update_user("blocked", disabled=True)
        r = c.post("/api/auth/login", json={
            "username": "blocked", "password": "BlockedPass123!"})
        assert r.status_code == 401
        assert r.json()["detail"] == "账号已禁用"

    def test_me_requires_login(self, auth_env):
        r = auth_env["client"].get("/api/auth/me")
        assert r.status_code == 401
        assert r.json()["need_login"] is True

    def test_logout_revokes_token(self, auth_env):
        c = auth_env["client"]
        tok = auth_env["viewer"]
        assert c.get("/api/auth/me", headers=_headers(tok)).status_code == 200
        r = c.post("/api/auth/logout", headers=_headers(tok))
        assert r.status_code == 200
        assert r.json() == {"ok": True}
        assert c.get("/api/auth/me", headers=_headers(tok)).status_code == 401

    def test_change_own_password_validates_and_revokes_old_token(self, auth_env):
        c = auth_env["client"]
        tok = auth_env["viewer"]
        r = c.post("/api/auth/password", headers=_headers(tok),
                   json={"new_password": "123"})
        assert r.status_code == 400
        assert "密码" in r.json()["detail"]

        new_pw = "StrongPass987!"
        r = c.post("/api/auth/password", headers=_headers(tok),
                   json={"new_password": new_pw})
        assert r.status_code == 200, r.text[:200]
        assert r.json()["need_relogin"] is True
        # 改密码后旧会话立即失效。
        assert c.get("/api/auth/me", headers=_headers(tok)).status_code == 401
        r = c.post("/api/auth/login", json={
            "username": "viewer", "password": new_pw})
        assert r.status_code == 200

    def test_change_password_without_identity_is_401(self):
        """中间件正常情况下一定带 user；路由自身也要挡住匿名直调。"""
        from fastapi import HTTPException

        from manju.web.routers.auth import auth_change_password

        class _Req:
            state = SimpleNamespace()

        with pytest.raises(HTTPException) as ei:
            auth_change_password(_Req(), {"new_password": "StrongPass987!"})
        assert ei.value.status_code == 401
        assert ei.value.detail == "未登录"


class TestAuthPermissions:
    def test_permission_matrix(self, auth_env):
        c = auth_env["client"]
        r = c.get("/api/auth/permissions",
                  headers=_headers(auth_env["viewer"]))
        assert r.status_code == 200
        d = r.json()
        assert d["matrix"]["project.read"]
        assert d["matrix"]["user.write"] == ["admin"]

    def test_viewer_cannot_manage_users_or_toggle_auth(self, auth_env):
        c = auth_env["client"]
        vh = _headers(auth_env["viewer"])
        r = c.get("/api/users", headers=vh)
        assert r.status_code == 403
        assert r.json()["perm"] == "user.write"

        r = c.post("/api/auth/enabled", headers=vh, json={"enabled": False})
        assert r.status_code == 403
        assert r.json()["perm"] == "user.write"
        # 被拒绝后鉴权状态不能被改动。
        assert auth_env["am"].enabled() is True

    def test_admin_toggle_auth_off_and_on(self, auth_env):
        c = auth_env["client"]
        ah = _headers(auth_env["admin"])
        r = c.post("/api/auth/enabled", headers=ah, json={"enabled": False})
        assert r.status_code == 200
        assert r.json() == {"ok": True, "enabled": False}
        # 关闭后不需要 token，me 返回本机管理员。
        r = c.get("/api/auth/me")
        assert r.status_code == 200
        assert r.json()["role"] == "admin"

        r = c.post("/api/auth/enabled", headers=ah, json={"enabled": True})
        assert r.status_code == 200
        assert r.json()["enabled"] is True
        assert c.get("/api/auth/me").status_code == 401


class TestUsersRoutes:
    def _create(self, auth_env, username="newuser"):
        c = auth_env["client"]
        r = c.post("/api/users", headers=_headers(auth_env["admin"]), json={
            "username": username, "password": "CreatePass456!",
            "role": "operator", "display": "新同事", "must_change": True})
        assert r.status_code == 200, r.text[:200]
        return r

    def test_list_admin_and_viewer_forbidden(self, auth_env):
        c = auth_env["client"]
        r = c.get("/api/users", headers=_headers(auth_env["admin"]))
        assert r.status_code == 200
        names = {u["name"] for u in r.json()["users"]}
        assert {"admin", "viewer"} <= names
        # 列表绝不返回密码哈希。
        raw = r.text
        assert "hash" not in raw and "salt" not in raw
        assert c.get("/api/users",
                     headers=_headers(auth_env["viewer"])).status_code == 403

    def test_create_user_and_validation(self, auth_env):
        c = auth_env["client"]
        ah = _headers(auth_env["admin"])
        self._create(auth_env)
        am = auth_env["am"]
        u = am.users["newuser"]
        assert u["role"] == "operator"
        assert u["display"] == "新同事"
        assert u["must_change"] is True

        # 重名。
        r = c.post("/api/users", headers=ah, json={
            "username": "newuser", "password": "CreatePass456!",
            "role": "viewer"})
        assert r.status_code == 400
        assert "已存在" in r.json()["detail"]
        # 弱密码。
        r = c.post("/api/users", headers=ah, json={
            "username": "weakling", "password": "123", "role": "viewer"})
        assert r.status_code == 400
        assert "weakling" not in am.users
        # 未知角色。
        r = c.post("/api/users", headers=ah, json={
            "username": "rooter", "password": "CreatePass456!",
            "role": "root"})
        assert r.status_code == 400
        assert "未知角色" in r.json()["detail"]
        # 观察者不能建用户。
        r = c.post("/api/users", headers=_headers(auth_env["viewer"]),
                   json={"username": "sneaky", "password": "CreatePass456!"})
        assert r.status_code == 403

    def test_partial_patch_keeps_other_fields(self, auth_env):
        """回归：PATCH 只带 role 时不能把 display/disabled 清成 None。"""
        am = auth_env["am"]
        am.add_user("newuser", "NewUserPass123!", role="viewer",
                    display="原显示", force=True)
        c = auth_env["client"]
        ah = _headers(auth_env["admin"])

        r = c.patch("/api/users/newuser", headers=ah,
                    json={"role": "operator"})
        assert r.status_code == 200, r.text[:200]
        u = am.users["newuser"]
        assert u["role"] == "operator"
        assert u["display"] == "原显示"
        assert u["disabled"] is False
        assert u["must_change"] is False

        r = c.patch("/api/users/newuser", headers=ah,
                    json={"display": "新显示", "disabled": True})
        assert r.status_code == 200
        u = am.users["newuser"]
        assert u["role"] == "operator"
        assert u["display"] == "新显示"
        assert u["disabled"] is True

    def test_update_user_errors(self, auth_env):
        c = auth_env["client"]
        ah = _headers(auth_env["admin"])
        r = c.patch("/api/users/nobody", headers=ah, json={"role": "viewer"})
        assert r.status_code == 400
        assert "用户不存在" in r.json()["detail"]

        auth_env["am"].add_user("newuser", "NewUserPass123!", role="viewer",
                                force=True)
        r = c.patch("/api/users/newuser", headers=ah,
                    json={"role": "superuser"})
        assert r.status_code == 400
        assert "未知角色" in r.json()["detail"]

    def test_set_user_password(self, auth_env):
        am = auth_env["am"]
        am.add_user("newuser", "NewUserPass123!", role="viewer", force=True)
        c = auth_env["client"]
        ah = _headers(auth_env["admin"])

        r = c.post("/api/users/newuser/password", headers=ah,
                   json={"new_password": "123"})
        assert r.status_code == 400
        new_pw = "AnotherPass789!"
        r = c.post("/api/users/newuser/password", headers=ah,
                   json={"new_password": new_pw})
        assert r.status_code == 200
        assert c.post("/api/auth/login", json={
            "username": "newuser", "password": new_pw}).status_code == 200
        # 不存在的用户给出 400，而不是悄悄成功。
        r = c.post("/api/users/nobody/password", headers=ah,
                   json={"new_password": "AnotherPass789!"})
        assert r.status_code == 400
        # 普通用户不能改别人的密码。
        r = c.post("/api/users/admin/password",
                   headers=_headers(auth_env["viewer"]),
                   json={"new_password": "AnotherPass789!"})
        assert r.status_code == 403

    def test_delete_user_guards_and_success(self, auth_env):
        am = auth_env["am"]
        am.add_user("newuser", "NewUserPass123!", role="viewer", force=True)
        c = auth_env["client"]
        ah = _headers(auth_env["admin"])

        # 没有确认 token。
        assert c.delete("/api/users/newuser", headers=ah).status_code == 403
        # 不能删 admin / 删不存在的人 → 400。
        tok = _token("user.delete", {"name": "admin"})
        r = c.delete("/api/users/admin", headers=ah,
                     params={"confirm_token": tok})
        assert r.status_code == 400
        assert "不能删除 admin" in r.json()["detail"]
        tok = _token("user.delete", {"name": "nobody"})
        r = c.delete("/api/users/nobody", headers=ah,
                     params={"confirm_token": tok})
        assert r.status_code == 400

        tok = _token("user.delete", {"name": "newuser"})
        r = c.delete("/api/users/newuser", headers=ah,
                     params={"confirm_token": tok})
        assert r.status_code == 200, r.text[:200]
        assert r.json()["ok"] is True
        assert "newuser" not in am.users

    def test_delete_user_requires_admin(self, auth_env):
        am = auth_env["am"]
        am.add_user("newuser", "NewUserPass123!", role="viewer", force=True)
        r = auth_env["client"].delete(
            "/api/users/newuser", headers=_headers(auth_env["viewer"]))
        assert r.status_code == 403
        assert "newuser" in am.users


# ================================================================ chapters.py
@pytest.fixture
def chap_env(tmp_path, monkeypatch):
    """临时项目 + chapter_001 + TestClient（鉴权关闭）。"""
    from manju import config
    from manju.core import usage_db

    projects = tmp_path / "projects"
    projects.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.setattr(config, "PROJECTS_DIR", projects)
    monkeypatch.setattr(config, "ASSETS_DIR", tmp_path / "assets")
    monkeypatch.setattr(usage_db, "_DB_PATH", tmp_path / "test.usage.db")
    monkeypatch.setattr(usage_db, "_CONN", None)
    monkeypatch.setenv("MANJU_AUDIT_LOG", str(tmp_path / "audit.jsonl"))
    try:
        usage_db._QUEUE.clear()
    except Exception:  # noqa: BLE001
        pass

    proj = projects / "章节测试项目"
    ch = proj / "chapter_001"
    for sub in ("images", "videos", "audio", "manual"):
        (ch / sub).mkdir(parents=True, exist_ok=True)

    from manju.web import server

    monkeypatch.setattr(server, "PROJECTS", projects)
    monkeypatch.setattr(server, "auth", _OffAuth())

    from manju.core.runtime import runtime

    monkeypatch.setattr(runtime, "running_jobs", lambda: [])
    monkeypatch.setattr(runtime, "is_busy", lambda: False)
    monkeypatch.setattr(runtime, "describe", lambda: "")

    from fastapi.testclient import TestClient

    client = TestClient(server.app, raise_server_exceptions=False)
    yield {"client": client, "projects": projects, "tmp": tmp_path,
           "proj": proj, "ch": ch, "name": "章节测试项目"}

    try:
        if usage_db._CONN is not None:
            usage_db._CONN.close()
    except Exception:  # noqa: BLE001
        pass
    monkeypatch.setattr(usage_db, "_CONN", None)


class TestChapterDetail:
    def _prepare(self, env):
        ch = env["ch"]
        (ch / "chapter_001.mp4").write_bytes(b"0" * 2048)
        (ch / "images" / "shot_01.png").write_bytes(b"png")
        (ch / "videos" / "shot_01.mp4").write_bytes(b"mp4")
        (ch / "script.json").write_text(json.dumps({
            "chapter": 1, "title": "测试集",
            "shots": [
                {"index": 1, "shot_type": "远景", "scene": "院子",
                 "narration": "旁白", "characters": ["甲"],
                 "sub_shots": [{"duration": 1.5}, {"duration": 2.0}],
                 "dialogues": [{"role": "甲", "text": "台词"}]},
                {"index": 2, "shot_type": "特写", "scene": "灯下",
                 "narration": "", "_duration": 2.0,
                 "dialogues": [{"role": "乙", "text": "回答"}]},
            ],
        }, ensure_ascii=False), encoding="utf-8")
        (ch / "state.json").write_text(json.dumps({"items": {
            "image_01": {"status": "ok"},
            "video_01": {"status": "failed"},
            "image_02": {"status": "degraded"},
        }}), encoding="utf-8")
        (ch / "chapter_001.srt").write_text(
            "1\n00:00:00,000 --> 00:00:01,000\n第一句\n\n"
            "2\n00:00:01,000 --> 00:00:02,000\n第二句\n",
            encoding="utf-8")

    def test_detail_full_payload(self, chap_env, monkeypatch):
        import subprocess

        from manju import tts

        self._prepare(chap_env)
        monkeypatch.setattr(tts, "probe_duration", lambda p: 12.34)
        monkeypatch.setattr(tts, "ffmpeg_path", lambda: "ffmpeg")
        monkeypatch.setattr(subprocess, "run", lambda *a, **k: SimpleNamespace(
            stderr="Stream #0:0: Video: h264, yuv420p, 1080x1920", stdout=""))

        r = chap_env["client"].get("/api/projects/章节测试项目/1")
        assert r.status_code == 200, r.text[:400]
        d = r.json()
        assert d["name"] == "章节测试项目" and d["chapter"] == 1
        assert d["video"] is True
        assert d["video_url"] == "/media/章节测试项目/chapter_001/chapter_001.mp4"
        assert d["video_duration"] == 12.34
        assert d["video_size"] == 2048
        assert d["video_w"] == 1080 and d["video_h"] == 1920
        assert d["is_4k"] is False and d["upscaled"] is False
        assert d["shot_count"] == 2
        assert d["total_duration"] == 5.5
        first, second = d["shots"]
        assert first["duration"] == 3.5
        assert first["start"] == 0.0
        assert first["sub_shots"] == 2
        assert first["text"] == "旁白 / 甲：台词"
        assert first["image"] is True and first["video"] is True
        assert first["status"] == "ok" and first["vstatus"] == "failed"
        assert second["duration"] == 2.0
        assert second["start"] == 3.5
        assert second["text"] == "乙：回答"
        assert second["status"] == "degraded"
        assert d["shot_stats"] == {"ok": 1, "degraded": 1}
        assert d["srt"] is True
        assert d["srt_preview"] == [
            {"time": "00:00:00,000 --> 00:00:01,000", "text": "第一句"},
            {"time": "00:00:01,000 --> 00:00:02,000", "text": "第二句"},
        ]
        assert d["todos"] == []
        assert d["cost"] == {}
        assert d["pack"] is False and d["report"] is False

    def test_detail_without_video_or_script(self, chap_env):
        r = chap_env["client"].get("/api/projects/章节测试项目/1")
        assert r.status_code == 200
        d = r.json()
        assert d["video"] is False
        assert d["video_url"] is None
        assert d["video_duration"] == 0.0
        assert d["shots"] == []
        assert d["total_duration"] == 0.0
        assert d["srt"] is False


class TestChapterDelete:
    def test_wrong_confirm_is_400(self, chap_env):
        r = chap_env["client"].delete(
            "/api/projects/章节测试项目/1", params={"confirm": "2"})
        assert r.status_code == 400
        assert "需要 confirm=1" in r.json()["detail"]

    def test_missing_chapter_is_404(self, chap_env):
        r = chap_env["client"].delete("/api/projects/章节测试项目/9",
                                      params={"confirm": "9"})
        assert r.status_code == 404

    def test_delete_moves_to_project_trash(self, chap_env):
        ch = chap_env["ch"]
        # 放一个文件，确认整集目录被搬走而不是只删状态。
        (ch / "images" / "shot_01.png").write_bytes(b"x")
        r = chap_env["client"].delete(
            "/api/projects/章节测试项目/1", params={"confirm": "1"})
        assert r.status_code == 200, r.text[:300]
        moved_to = r.json()["moved_to"]
        assert Path(moved_to).parts[:2] == ("章节测试项目", "_trash")
        assert not ch.exists()
        assert (chap_env["proj"] / "_trash" / Path(moved_to).name
                / "images" / "shot_01.png").exists()

    def test_rename_failure_is_500(self, chap_env, monkeypatch):
        def boom(self, target):
            raise OSError("文件被占用")

        monkeypatch.setattr(Path, "rename", boom)
        r = chap_env["client"].delete(
            "/api/projects/章节测试项目/1", params={"confirm": "1"})
        assert r.status_code == 500
        assert "删除失败" in r.json()["detail"]
        assert chap_env["ch"].exists()


class TestChapterRetry:
    def _fake_manager(self, chap_env, monkeypatch):
        import manju.web.routers.chapters as chapters

        class FakeManager:
            def __init__(self):
                self.calls = []

            def submit(self, name, chapter, stages=None):
                self.calls.append({"name": name, "chapter": chapter,
                                   "stages": list(stages or [])})
                return SimpleNamespace(to_dict=lambda: {
                    "id": "job-fake", "status": "queued"})

        mgr = FakeManager()
        monkeypatch.setattr(chapters, "manager", mgr)
        return mgr

    def test_resets_failed_and_bad_shots(self, chap_env, monkeypatch):
        ch = chap_env["ch"]
        mgr = self._fake_manager(chap_env, monkeypatch)
        (ch / "state.json").write_text(json.dumps({"items": {
            "image_01": {"status": "failed"},
            "image_02": {"status": "degraded"},
            "image_03": {"status": "ok"},
            "audio_01": {"status": "unknown"},
            "image_04": {"status": "pending"},
        }}), encoding="utf-8")
        from manju.core.review import BadShots

        for shot in (1, 2, 5):
            BadShots(ch).mark(shot, "人工废图")

        r = chap_env["client"].post("/api/projects/章节测试项目/1/retry",
                                    json={})
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        assert d["ok"] is True
        # failed/degraded/unknown 共 3 个被重置。
        assert d["reset_failed"] == 3
        # 1、2 已被失败清理顺带置为 pending，只有缺失的第 5 镜新增一项。
        assert d["reset_bad"] == 1
        assert d["reset"] == 4
        assert d["bad_cleared"] == 3
        assert d["job"]["id"] == "job-fake"
        state = json.loads((ch / "state.json").read_text(encoding="utf-8"))
        items = state["items"]
        assert items["image_01"]["status"] == "pending"
        assert items["image_02"]["status"] == "pending"
        assert items["image_03"]["status"] == "ok"
        assert items["audio_01"]["status"] == "pending"
        assert items["image_04"]["status"] == "pending"
        assert items["image_05"] == {"status": "pending"}
        assert BadShots(ch).all() == []
        # 重跑要提交完整阶段链，而不是只补图。
        assert mgr.calls[0]["stages"] == [
            "image", "video", "audio", "bgm", "edit", "report"]

    def test_only_bad_does_not_touch_failed(self, chap_env, monkeypatch):
        ch = chap_env["ch"]
        mgr = self._fake_manager(chap_env, monkeypatch)
        (ch / "state.json").write_text(json.dumps({"items": {
            "image_01": {"status": "failed"},
            "image_02": {"status": "ok"},
        }}), encoding="utf-8")
        from manju.core.review import BadShots

        BadShots(ch).mark(2, "人工废图")
        r = chap_env["client"].post("/api/projects/章节测试项目/1/retry",
                                    json={"only_bad": True})
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        assert d["reset_failed"] == 0
        assert d["reset_bad"] == 1
        assert d["reset"] == 1
        state = json.loads((ch / "state.json").read_text(encoding="utf-8"))
        assert state["items"]["image_01"]["status"] == "failed"
        assert state["items"]["image_02"]["status"] == "pending"
        assert mgr.calls

    def test_nothing_to_reset_does_not_rewrite_state(self, chap_env,
                                                    monkeypatch):
        ch = chap_env["ch"]
        mgr = self._fake_manager(chap_env, monkeypatch)
        before = json.dumps({"items": {"image_01": {"status": "ok"}}})
        (ch / "state.json").write_text(before, encoding="utf-8")
        r = chap_env["client"].post("/api/projects/章节测试项目/1/retry",
                                    json={})
        assert r.status_code == 200
        d = r.json()
        assert d["reset"] == 0 and d["bad_cleared"] == 0
        # 没有变化时不应重写 state.json（保留原来的格式/内容）。
        assert (ch / "state.json").read_text(encoding="utf-8") == before
        assert mgr.calls


class TestChapterUpload:
    def test_unknown_kind_and_extension(self, chap_env):
        c = chap_env["client"]
        r = c.post("/api/projects/章节测试项目/1/upload?kind=weird",
                   files={"file": ("x.png", _png_bytes(), "image/png")})
        assert r.status_code == 400
        assert "未知类型" in r.json()["detail"]
        r = c.post("/api/projects/章节测试项目/1/upload?kind=image",
                   files={"file": ("x.gif", b"GIF89a", "image/gif")})
        assert r.status_code == 400
        assert "不支持的格式" in r.json()["detail"]

    def test_invalid_image_is_rejected_and_temp_removed(self, chap_env):
        c = chap_env["client"]
        r = c.post("/api/projects/章节测试项目/1/upload?kind=image&shot=2",
                   files={"file": ("shot_02.png", b"not-a-real-png",
                                   "image/png")})
        assert r.status_code == 400
        assert "文件校验失败" in r.json()["detail"]
        target = chap_env["ch"] / "manual" / "images" / "shot_02.png"
        assert not target.exists()
        # 校验失败后不能留下临时文件。
        assert not list(target.parent.glob("*.tmp*"))

    def test_upload_valid_image(self, chap_env):
        c = chap_env["client"]
        data = _png_bytes(48, 48)
        r = c.post("/api/projects/章节测试项目/1/upload?kind=image&shot=2",
                   files={"file": ("shot_02.png", data, "image/png")})
        assert r.status_code == 200, r.text[:300]
        target = chap_env["ch"] / "manual" / "images" / "shot_02.png"
        assert target.exists() and target.read_bytes() == data
        assert Path(r.json()["path"]).parts[-3:] == (
            "manual", "images", "shot_02.png")

    def test_upload_script_json(self, chap_env):
        c = chap_env["client"]
        data = b'{"a": 1}'
        r = c.post("/api/projects/章节测试项目/1/upload?kind=script",
                   files={"file": ("custom.json", data, "application/json")})
        assert r.status_code == 200, r.text[:300]
        target = chap_env["ch"] / "manual" / "script.json"
        assert target.exists() and target.read_bytes() == data

    def test_upload_invalid_script_json(self, chap_env):
        r = chap_env["client"].post(
            "/api/projects/章节测试项目/1/upload?kind=script",
            files={"file": ("s.json", b"{bad json", "application/json")})
        assert r.status_code == 400
        assert "文件校验失败" in r.json()["detail"]


class TestChapterLogs:
    def test_filters_status_and_limits(self, chap_env):
        ch = chap_env["ch"]
        logs = ch / "logs"
        logs.mkdir()
        (logs / "events.jsonl").write_text("\n".join([
            json.dumps({"status": "ok", "msg": "a"}),
            "",
            "{bad json",
            json.dumps({"status": "failed", "msg": "b"}),
            json.dumps({"status": "ok", "msg": "c"}),
        ]), encoding="utf-8")
        (ch / "cost.json").write_text("{}", encoding="utf-8")
        c = chap_env["client"]

        r = c.get("/api/projects/章节测试项目/1/logs", params={"limit": 2})
        assert r.status_code == 200
        d = r.json()
        # 坏行被跳过，空白行被忽略；limit 只截断返回的 events。
        assert d["total"] == 3
        assert [e["msg"] for e in d["events"]] == ["b", "c"]
        assert d["files"]["events"].endswith("events.jsonl")
        assert d["files"]["cost"].endswith("cost.json")
        assert d["files"]["report"] is None

        r = c.get("/api/projects/章节测试项目/1/logs",
                  params={"status": "ok"})
        d = r.json()
        assert d["total"] == 2
        assert [e["msg"] for e in d["events"]] == ["a", "c"]

    def test_no_log_file(self, chap_env):
        r = chap_env["client"].get("/api/projects/章节测试项目/1/logs")
        assert r.status_code == 200
        d = r.json()
        assert d["total"] == 0
        assert d["events"] == []
        assert d["files"]["events"] is None


class TestChapterStory:
    def _write_story(self, env):
        ch = env["ch"]
        story = {"chapter": 1, "shots": {
            "shot_001": {
                "characters": {"林越": {"clothing": "黑衣", "wounds": []}},
                "scene": "院子", "light": "冷蓝", "time_of_day": "night",
            },
        }}
        (ch / "story_state.json").write_text(
            json.dumps(story, ensure_ascii=False), encoding="utf-8")

    def test_read_story_and_single_shot(self, chap_env):
        self._write_story(chap_env)
        c = chap_env["client"]
        r = c.get("/api/projects/章节测试项目/1/story")
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        assert d["exists"] is True
        assert "shot_001" in d["shots"]
        assert isinstance(d["summary"], str)
        assert "rules" in d

        r = c.get("/api/projects/章节测试项目/1/story",
                  params={"shot": "shot_001"})
        assert r.status_code == 200
        assert r.json()["record"]["scene"] == "院子"
        r = c.get("/api/projects/章节测试项目/1/story",
                  params={"shot": "shot_999"})
        assert r.status_code == 404
        assert "没有 shot_999" in r.json()["detail"]

    def test_story_inherit_and_reset(self, chap_env):
        self._write_story(chap_env)
        ch = chap_env["ch"]
        (ch / "story_state.json.bak").write_text("{}", encoding="utf-8")
        c = chap_env["client"]
        r = c.get("/api/projects/章节测试项目/1/story/inherit",
                  params={"chars": "林越, 月白,"})
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        assert "inherit" in d and isinstance(d["warnings"], list)

        r = c.delete("/api/projects/章节测试项目/1/story")
        assert r.status_code == 200
        assert r.json() == {"ok": True, "removed": True}
        assert not (ch / "story_state.json").exists()
        assert not (ch / "story_state.json.bak").exists()
        # 再删一次应当明确告知「本来就没有」。
        r = c.delete("/api/projects/章节测试项目/1/story")
        assert r.json() == {"ok": True, "removed": False}

    def test_story_inherit_without_state(self, chap_env):
        r = chap_env["client"].get(
            "/api/projects/章节测试项目/1/story/inherit",
            params={"chars": "林越"})
        assert r.status_code == 200
        assert r.json()["inherit"] == ""


class TestChapterAudit:
    def test_audit_404_branches(self, chap_env):
        ch = chap_env["ch"]
        c = chap_env["client"]
        shutil.rmtree(ch / "images")
        r = c.post("/api/projects/章节测试项目/1/audit")
        assert r.status_code == 404
        assert "没有图片目录" in r.json()["detail"]

        (ch / "images").mkdir()
        r = c.post("/api/projects/章节测试项目/1/audit")
        assert r.status_code == 404
        assert "没有找到 shot_" in r.json()["detail"]

    def test_audit_runs_and_writes_report(self, chap_env, monkeypatch):
        from manju.core import consistency

        ch = chap_env["ch"]
        (ch / "images" / "shot_01.png").write_bytes(b"a")
        (ch / "images" / "shot_02.jpg").write_bytes(b"b")
        calls = []

        class FakeReport:
            def to_dict(self):
                return {"ok": True, "shots": ["shot_01", "shot_02"]}

            def summary(self):
                return {"total": 2}

        class FakeChecker:
            def __init__(self, provider=None):
                pass

            def audit_batch(self, shots, cutoff=None, mode="relative"):
                calls.append({"shots": [s["id"] for s in shots],
                              "cutoff": cutoff, "mode": mode})
                return FakeReport()

        monkeypatch.setattr(consistency, "ConsistencyChecker", FakeChecker)
        c = chap_env["client"]
        r = c.post("/api/projects/章节测试项目/1/audit")
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        assert d["scanned"] == 2
        assert d["mode"] == "relative"
        assert d["summary"] == {"total": 2}
        assert d["report"]["ok"] is True
        # cutoff=0 表示用默认值，传给 checker 的应是 None。
        assert calls[0]["cutoff"] is None
        assert calls[0]["shots"] == ["shot_01", "shot_02"]
        rp = Path(d["path"])
        assert rp.exists()
        assert json.loads(rp.read_text(encoding="utf-8"))["ok"] is True

        # 显式参数要原样传下去。
        r = c.post("/api/projects/章节测试项目/1/audit",
                   params={"mode": "absolute", "cutoff": 0.7})
        assert r.status_code == 200
        assert calls[1] == {"shots": ["shot_01", "shot_02"],
                            "cutoff": 0.7, "mode": "absolute"}


class TestChapterAuditRead:
    def test_missing_report(self, chap_env):
        r = chap_env["client"].get("/api/projects/章节测试项目/1/audit")
        assert r.status_code == 200
        assert r.json() == {"exists": False}

    def test_valid_report(self, chap_env):
        ch = chap_env["ch"]
        (ch / "consistency_report.json").write_text(
            json.dumps({"ok": True, "n": 2}), encoding="utf-8")
        r = chap_env["client"].get("/api/projects/章节测试项目/1/audit")
        assert r.status_code == 200
        d = r.json()
        assert d["exists"] is True
        assert d["ok"] is True and d["n"] == 2
        assert d["path"].endswith("consistency_report.json")

    def test_corrupt_report_is_500(self, chap_env):
        ch = chap_env["ch"]
        (ch / "consistency_report.json").write_text("{broken",
                                                    encoding="utf-8")
        r = chap_env["client"].get("/api/projects/章节测试项目/1/audit")
        assert r.status_code == 500
        assert "报告解析失败" in r.json()["detail"]


# ================================================================ assets.py
@pytest.fixture
def asset_env(tmp_path, monkeypatch):
    """临时项目 + 一个可用的图片/视频目录 + TestClient（鉴权关闭）。"""
    from manju import config
    from manju.core import usage_db

    projects = tmp_path / "projects"
    projects.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.setattr(config, "PROJECTS_DIR", projects)
    monkeypatch.setattr(config, "ASSETS_DIR", tmp_path / "assets")
    monkeypatch.setattr(usage_db, "_DB_PATH", tmp_path / "test.usage.db")
    monkeypatch.setattr(usage_db, "_CONN", None)
    monkeypatch.setenv("MANJU_AUDIT_LOG", str(tmp_path / "audit.jsonl"))
    try:
        usage_db._QUEUE.clear()
    except Exception:  # noqa: BLE001
        pass

    proj = projects / "素材测试项目"
    ch = proj / "chapter_001"
    for sub in ("images", "videos", "audio", "manual"):
        (ch / sub).mkdir(parents=True, exist_ok=True)

    from manju.web import server

    monkeypatch.setattr(server, "PROJECTS", projects)
    monkeypatch.setattr(server, "auth", _OffAuth())

    from manju.core.runtime import runtime

    monkeypatch.setattr(runtime, "running_jobs", lambda: [])
    monkeypatch.setattr(runtime, "is_busy", lambda: False)
    monkeypatch.setattr(runtime, "describe", lambda: "")

    from fastapi.testclient import TestClient

    client = TestClient(server.app, raise_server_exceptions=False)
    yield {"client": client, "projects": projects, "tmp": tmp_path,
           "proj": proj, "ch": ch, "name": "素材测试项目"}

    try:
        if usage_db._CONN is not None:
            usage_db._CONN.close()
    except Exception:  # noqa: BLE001
        pass
    monkeypatch.setattr(usage_db, "_CONN", None)


def _install_fake_replacer(monkeypatch, ok=True, payload=None):
    """替换素材路由里的 AssetReplacer，记录调用并可控成功/失败。"""
    from manju.core import assets_mgr

    recorded = {}

    class FakeReplacer:
        def __init__(self, chapter_dir):
            recorded["chapter_dir"] = str(chapter_dir)

        def replace_still(self, idx, src, backup=True):
            recorded.update(op="still", idx=idx, backup=backup,
                            content=Path(src).read_bytes())
            return ok, (payload if payload is not None else {"target": "t"})

        def replace_video(self, idx, src, backup=True):
            recorded.update(op="video", idx=idx, backup=backup,
                            content=Path(src).read_bytes())
            return ok, (payload if payload is not None else {"target": "t"})

        def restore_variant(self, idx, version, kind="image"):
            recorded.update(op="restore", idx=idx, version=version, kind=kind)
            return ok, (payload if payload is not None else "已还原")

    monkeypatch.setattr(assets_mgr, "AssetReplacer", FakeReplacer)
    return recorded


class TestAssetsList:
    def test_corrupt_reports_are_ignored(self, asset_env):
        ch = asset_env["ch"]
        # 三个读取入口都放坏 JSON：页面应仍返回 200，只是丢掉对应附加信息。
        (ch / "script.json").write_text("{bad", encoding="utf-8")
        (ch / "story_state.json").write_text("{bad", encoding="utf-8")
        (ch / "consistency_report.json").write_text("{bad", encoding="utf-8")
        r = asset_env["client"].get("/api/assets/素材测试项目/1")
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        assert d["name"] == "素材测试项目" and d["chapter"] == 1
        assert d["shots"] == []
        assert d["summary"]["total"] == 0

    def test_list_includes_disk_shots(self, asset_env):
        ch = asset_env["ch"]
        (ch / "images" / "shot_03.png").write_bytes(b"img")
        (ch / "story_state.json").write_text("{}", encoding="utf-8")
        (ch / "consistency_report.json").write_text("{}", encoding="utf-8")
        (ch / "script.json").write_text(json.dumps({
            "shots": [{"index": 3, "shot_type": "特写"}]}), encoding="utf-8")
        r = asset_env["client"].get("/api/assets/素材测试项目/1")
        assert r.status_code == 200
        d = r.json()
        assert d["summary"]["total"] == 1
        assert d["shots"][0]["index"] == 3


class TestAssetsShot:
    def test_invalid_shot_name_is_400(self, asset_env):
        r = asset_env["client"].get("/api/assets/素材测试项目/1/abc")
        assert r.status_code == 400
        assert "镜头名格式错误" in r.json()["detail"]

    def test_missing_shot_reports_not_exists(self, asset_env):
        r = asset_env["client"].get("/api/assets/素材测试项目/1/shot_009")
        assert r.status_code == 200
        d = r.json()
        assert d["exists"] is False
        assert d["shot"] is None
        assert d["variants"] == []

    def test_found_shot_with_variants(self, asset_env):
        ch = asset_env["ch"]
        img = ch / "images" / "shot_003.png"
        img.write_bytes(_png_bytes())
        from manju.core.versioning import VersionManager

        vm = VersionManager(asset_env["proj"], chapter=1)
        meta = vm.add_shot_version("shot_003", img, reason="v1")

        r = asset_env["client"].get("/api/assets/素材测试项目/1/shot_003")
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        assert d["exists"] is True
        assert d["index"] == 3
        assert d["shot"]["index"] == 3
        assert [v["version"] for v in d["variants"]] == [meta["version"]]
        assert d["chosen"] is None
        assert d["video_variants"] == []


class TestAssetsReplace:
    def test_invalid_name_and_source(self, asset_env):
        c = asset_env["client"]
        r = c.post("/api/assets/素材测试项目/1/abc/replace", json={})
        assert r.status_code == 400
        assert "镜头名格式错误" in r.json()["detail"]

        r = c.post("/api/assets/素材测试项目/1/shot_001/replace", json={})
        assert r.status_code == 400
        assert "缺少 source_path" in r.json()["detail"]

        r = c.post("/api/assets/素材测试项目/1/shot_001/replace", json={
            "source_path": str(asset_env["tmp"] / "nope.png")})
        assert r.status_code == 400
        assert "源文件不存在" in r.json()["detail"]

    def test_replace_still_and_video(self, asset_env, monkeypatch):
        src = asset_env["tmp"] / "new.png"
        src.write_bytes(_png_bytes())
        recorded = _install_fake_replacer(monkeypatch, ok=True)
        c = asset_env["client"]

        r = c.post("/api/assets/素材测试项目/1/shot_002/replace",
                   json={"source_path": str(src), "backup": False})
        assert r.status_code == 200, r.text[:300]
        assert r.json() == {"ok": True, "result": {"target": "t"}}
        assert recorded["op"] == "still"
        assert recorded["idx"] == 2
        assert recorded["backup"] is False
        assert recorded["content"] == src.read_bytes()

        r = c.post("/api/assets/素材测试项目/1/shot_002/replace", json={
            "kind": "video", "source_path": str(src)})
        assert r.status_code == 200
        assert recorded["op"] == "video"
        # 不传 backup 时默认备份旧素材。
        assert recorded["backup"] is True

    def test_replace_failure_is_400(self, asset_env, monkeypatch):
        src = asset_env["tmp"] / "new.png"
        src.write_bytes(_png_bytes())
        _install_fake_replacer(monkeypatch, ok=False, payload="源文件损坏")
        r = asset_env["client"].post(
            "/api/assets/素材测试项目/1/shot_002/replace",
            json={"source_path": str(src)})
        assert r.status_code == 400
        assert r.json()["detail"] == "源文件损坏"


class TestAssetsUpload:
    def test_upload_bad_name(self, asset_env):
        r = asset_env["client"].post(
            "/api/assets/素材测试项目/1/abc/upload",
            files={"file": ("x.png", _png_bytes(), "image/png")})
        assert r.status_code == 400
        assert "镜头名格式错误" in r.json()["detail"]

    def test_upload_image_and_video(self, asset_env, monkeypatch):
        import tempfile

        # 上传路由会 mkdtemp 存临时文件；把临时目录也放进 tmp_path。
        temp_root = asset_env["tmp"] / "_uploads"
        temp_root.mkdir()

        def fake_mkdtemp(prefix=None, suffix=None, dir=None):
            d = temp_root / "run"
            d.mkdir(parents=True, exist_ok=True)
            return str(d)

        monkeypatch.setattr(tempfile, "mkdtemp", fake_mkdtemp)
        recorded = _install_fake_replacer(monkeypatch, ok=True)
        c = asset_env["client"]
        data = _png_bytes(40, 40)

        r = c.post("/api/assets/素材测试项目/1/shot_004/upload",
                   files={"file": ("x.png", data, "image/png")})
        assert r.status_code == 200, r.text[:300]
        assert r.json()["ok"] is True
        assert recorded["op"] == "still"
        assert recorded["idx"] == 4
        assert recorded["content"] == data
        # 临时文件用完必须删掉，不能留在上传目录里。
        assert not list(temp_root.rglob("upload.png"))

        r = c.post("/api/assets/素材测试项目/1/shot_004/upload?kind=video",
                   files={"file": ("v.mp4", b"video-bytes", "video/mp4")})
        assert r.status_code == 200
        assert recorded["op"] == "video"
        assert recorded["content"] == b"video-bytes"
        assert not list(temp_root.rglob("upload.mp4"))

    def test_upload_failure_is_400(self, asset_env, monkeypatch):
        import tempfile

        temp_root = asset_env["tmp"] / "_uploads2"
        temp_root.mkdir()
        monkeypatch.setattr(
            tempfile, "mkdtemp",
            lambda *a, **k: (temp_root / "run").mkdir(
                exist_ok=True) or str(temp_root / "run"))
        _install_fake_replacer(monkeypatch, ok=False, payload="上传内容损坏")
        r = asset_env["client"].post(
            "/api/assets/素材测试项目/1/shot_004/upload",
            files={"file": ("x.png", b"bad", "image/png")})
        assert r.status_code == 400
        assert r.json()["detail"] == "上传内容损坏"
        assert not list(temp_root.rglob("upload.png"))


def _add_shot_version(asset_env, idx=1):
    """给某镜加一个真实版本，返回 (version, 当前正式图片路径)。"""
    img = asset_env["ch"] / "images" / f"shot_{idx:02d}.png"
    img.write_bytes(_png_bytes())
    from manju.core.versioning import VersionManager

    meta = VersionManager(asset_env["proj"], chapter=1).add_shot_version(
        f"shot_{idx:03d}", img, reason="旧版")
    return meta["version"], img


class TestAssetsRestore:
    def test_validation_and_guard(self, asset_env):
        c = asset_env["client"]
        r = c.post("/api/assets/素材测试项目/1/abc/restore",
                   json={"version": "v1"})
        assert r.status_code == 400
        assert "镜头名格式错误" in r.json()["detail"]

        r = c.post("/api/assets/素材测试项目/1/shot_001/restore", json={})
        assert r.status_code == 400
        assert "缺少 version" in r.json()["detail"]

        # 版本不存在 → 回滚前置检查直接 409，不进入确认流程。
        r = c.post("/api/assets/素材测试项目/1/shot_001/restore",
                   json={"version": "v999"})
        assert r.status_code == 409
        assert r.json()["detail"]["blockers"][0]["code"] == "version_missing"

    def test_current_version_is_skipped(self, asset_env):
        v1, _ = _add_shot_version(asset_env)
        from manju.core.versioning import VersionManager

        VersionManager(asset_env["proj"], chapter=1).choose_shot_version(
            "shot_001", v1)
        r = asset_env["client"].post(
            "/api/assets/素材测试项目/1/shot_001/restore",
            json={"version": v1})
        assert r.status_code == 200
        assert r.json()["skipped"] is True
        assert "无需还原" in r.json()["msg"]

    def test_restore_requires_token(self, asset_env):
        v1, img = _add_shot_version(asset_env)
        # 正式素材改成不同内容，避免触发「内容相同跳过」。
        img.write_bytes(b"different-current")
        r = asset_env["client"].post(
            "/api/assets/素材测试项目/1/shot_001/restore",
            json={"version": v1, "confirm_token": "wrong"})
        assert r.status_code == 403
        assert "需要确认" in r.json()["detail"]

    def test_restore_success(self, asset_env, monkeypatch):
        v1, img = _add_shot_version(asset_env)
        img.write_bytes(b"different-current")
        recorded = _install_fake_replacer(monkeypatch, ok=True,
                                          payload="已还原到旧版")
        params = {"project": "素材测试项目", "chapter": 1,
                  "shot": "shot_001", "version": v1, "kind": "image"}
        tok = _token("asset.restore", params)
        r = asset_env["client"].post(
            "/api/assets/素材测试项目/1/shot_001/restore",
            json={"version": v1, "confirm_token": tok})
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        assert d["ok"] is True
        assert d["msg"] == "已还原到旧版"
        assert recorded == {
            "chapter_dir": str(asset_env["ch"]), "op": "restore",
            "idx": 1, "version": v1, "kind": "image"}

    def test_restore_failure_is_400(self, asset_env, monkeypatch):
        v1, img = _add_shot_version(asset_env)
        img.write_bytes(b"different-current")
        _install_fake_replacer(monkeypatch, ok=False, payload="还原写盘失败")
        params = {"project": "素材测试项目", "chapter": 1,
                  "shot": "shot_001", "version": v1, "kind": "image"}
        tok = _token("asset.restore", params)
        r = asset_env["client"].post(
            "/api/assets/素材测试项目/1/shot_001/restore",
            json={"version": v1, "confirm_token": tok})
        assert r.status_code == 400
        assert r.json()["detail"] == "还原写盘失败"
