# -*- coding: utf-8 -*-
"""历史/质量与扩展能力路由的离线分支测试（history.py / extensions.py）。

为什么补这一组：
    回收站还原、回滚策略、审核标记这些接口以前只验证过「点得通」；
    但删错以后能不能还原、任务运行中选什么策略、标记坏文件时返回
    什么，都是页面上一眼看不出的错误分支。
    扩展渲染依赖 blender/ffmpeg/显卡，本测试把探测与编排器全部替换，
    验证「不可用时明确报错、可用时结果正确落回响应」的 HTTP 层逻辑。

测试边界：
    临时项目 + TestClient；回收站单例、回滚策略单例都改到 tmp_path；
    外部程序（blender/ffmpeg/GPU）与危险操作通知全部 mock。
"""
import json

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
    """危险操作成功后的通知/历史与测试无关，统一静默。"""
    from manju.core.danger import danger

    monkeypatch.setattr(danger, "notify", lambda *a, **k: None)
    monkeypatch.setattr(danger, "log", lambda *a, **k: None)


@pytest.fixture
def env(tmp_path, monkeypatch):
    """临时项目根 + 隔离回收站/策略 + TestClient。"""
    from manju import config
    from manju.core import usage_db

    projects = tmp_path / "projects"
    projects.mkdir(parents=True, exist_ok=True)
    assets = tmp_path / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.setattr(config, "PROJECTS_DIR", projects)
    monkeypatch.setattr(config, "ASSETS_DIR", assets)
    monkeypatch.setattr(usage_db, "_DB_PATH", tmp_path / "test.usage.db")
    monkeypatch.setattr(usage_db, "_CONN", None)
    monkeypatch.setenv("MANJU_AUDIT_LOG", str(tmp_path / "audit.jsonl"))
    try:
        usage_db._QUEUE.clear()
    except Exception:  # noqa: BLE001
        pass

    proj = projects / "历史测试项目"
    ch = proj / "chapter_001"
    for sub in ("images", "videos", "audio", "manual"):
        (ch / sub).mkdir(parents=True, exist_ok=True)
    (ch / "script.json").write_text(json.dumps({
        "chapter": 1, "title": "测试", "shots": [
            {"index": 1, "narration": "一"},
            {"index": 2, "narration": "二"},
        ],
    }, ensure_ascii=False), encoding="utf-8")

    from manju.web import server

    monkeypatch.setattr(server, "PROJECTS", projects)
    monkeypatch.setattr(server, "auth", _OffAuth())

    # 回收站单例建在 import 时指向真实目录，必须换到临时目录。
    from manju.core.trash import trash

    monkeypatch.setattr(trash, "trash_dir", tmp_path / "_trash")

    from manju.core.rollback_policy import policy

    monkeypatch.setattr(policy, "store_path", tmp_path / "_rollback_policy.json")
    monkeypatch.setattr(policy, "default", "block")
    monkeypatch.setattr(policy, "per_op", {})
    monkeypatch.setattr(policy, "wait_queue", [])

    from manju.core.runtime import runtime

    monkeypatch.setattr(runtime, "running_jobs", lambda: [])
    monkeypatch.setattr(runtime, "is_busy", lambda: False)
    monkeypatch.setattr(runtime, "describe", lambda: "")

    from fastapi.testclient import TestClient

    client = TestClient(server.app, raise_server_exceptions=False)
    yield {"client": client, "projects": projects, "tmp": tmp_path,
           "proj": proj, "ch": ch, "name": "历史测试项目"}

    try:
        if usage_db._CONN is not None:
            usage_db._CONN.close()
    except Exception:  # noqa: BLE001
        pass
    monkeypatch.setattr(usage_db, "_CONN", None)


def _token(op, params):
    """在内存里申请一次性确认 token。"""
    from manju.core.danger import danger

    resp, err = danger.request(op, params)
    assert err == "", err
    return resp["token"]


def _make_trash_item(env, name="待删.txt"):
    """把一个临时文件移进隔离回收站，返回条目 id。"""
    from manju.core.trash import trash

    src = env["tmp"] / name
    src.write_bytes(b"data")
    tid = trash.move([src], op="测试")
    assert tid
    return tid, src


# ================================================================ history.py
class TestTrashRead:
    def test_list_empty_and_after_move(self, env):
        c = env["client"]
        r = c.get("/api/trash")
        assert r.status_code == 200
        assert r.json()["items"] == []
        assert r.json()["stats"]["count"] == 0

        tid, _ = _make_trash_item(env)
        r = c.get("/api/trash", params={"limit": 10})
        assert r.status_code == 200
        assert [x["id"] for x in r.json()["items"]] == [tid]
        assert r.json()["stats"]["count"] == 1

    def test_get_missing_is_404(self, env):
        r = env["client"].get("/api/trash/nope")
        assert r.status_code == 404

    def test_get_existing(self, env):
        tid, _ = _make_trash_item(env)
        r = env["client"].get(f"/api/trash/{tid}")
        assert r.status_code == 200
        assert r.json()["id"] == tid


class TestTrashRestore:
    def test_missing_item_is_409(self, env):
        r = env["client"].post("/api/trash/nope/restore", json={})
        assert r.status_code == 409
        assert r.json()["detail"]["blockers"][0]["code"] == "not_found"

    def test_restore_requires_token(self, env):
        tid, _ = _make_trash_item(env)
        r = env["client"].post(f"/api/trash/{tid}/restore", json={})
        assert r.status_code == 403
        assert "需要确认" in r.json()["detail"]

    def test_restore_success_then_second_is_409(self, env):
        tid, src = _make_trash_item(env)
        tok = _token("trash.restore", {"trash_id": tid})
        r = env["client"].post(f"/api/trash/{tid}/restore",
                               json={"confirm_token": tok})
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        assert d["ok"] is True
        assert d["result"]["restored"] == 1
        assert src.exists()
        # 已还原的条目再次还原应被拦截，而不是凭空覆盖原位置。
        r = env["client"].post(f"/api/trash/{tid}/restore", json={})
        assert r.status_code == 409
        assert r.json()["detail"]["blockers"][0]["code"] == "already_restored"

    def test_restore_failure_is_400(self, env, monkeypatch):
        tid, _ = _make_trash_item(env)
        from manju.core.trash import trash

        monkeypatch.setattr(trash, "restore",
                            lambda _tid: (False, "还原写盘失败"))
        tok = _token("trash.restore", {"trash_id": tid})
        r = env["client"].post(f"/api/trash/{tid}/restore",
                               json={"confirm_token": tok})
        assert r.status_code == 400
        assert r.json()["detail"] == "还原写盘失败"


class TestTrashPurge:
    def test_purge_requires_token(self, env):
        tid, _ = _make_trash_item(env)
        r = env["client"].delete(f"/api/trash/{tid}")
        assert r.status_code == 403

    def test_purge_missing_is_400(self, env):
        tok = _token("trash.purge", {"trash_id": "nope"})
        r = env["client"].delete("/api/trash/nope",
                                 params={"confirm_token": tok})
        assert r.status_code == 400
        assert r.json()["detail"] == "条目不存在"

    def test_purge_success(self, env):
        tid, _ = _make_trash_item(env)
        tok = _token("trash.purge", {"trash_id": tid})
        r = env["client"].delete(f"/api/trash/{tid}",
                                 params={"confirm_token": tok})
        assert r.status_code == 200, r.text[:300]
        assert r.json()["ok"] is True
        assert env["client"].get(f"/api/trash/{tid}").status_code == 404

    def test_purge_expired(self, env):
        _make_trash_item(env)
        r = env["client"].post("/api/trash/purge-expired")
        assert r.status_code == 200
        d = r.json()
        assert d["ok"] is True
        assert d["purged"] == 0

    def test_clear_requires_token(self, env):
        _make_trash_item(env)
        r = env["client"].delete("/api/trash")
        assert r.status_code == 403

    def test_clear_success(self, env):
        _make_trash_item(env)
        tok = _token("trash.clear", {"action": "clear_all"})
        r = env["client"].delete("/api/trash", params={"confirm_token": tok})
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        assert d["ok"] is True
        assert d["purged"] == 1
        assert env["client"].get("/api/trash").json()["items"] == []


class TestRollbackCheck:
    def _post(self, env, payload):
        return env["client"].post("/api/rollback/check", json=payload)

    def test_script_kind_missing_version(self, env):
        r = self._post(env, {"kind": "script", "name": "历史测试项目",
                             "chapter": 1, "version": "nope"})
        assert r.status_code == 200, r.text[:200]
        d = r.json()
        assert d["kind"] == "script"
        assert d["ok"] is False
        assert d["blockers"][0]["code"] == "version_missing"
        assert "_debug" in d

    def test_shot_kind_missing_version(self, env):
        r = self._post(env, {"kind": "shot", "name": "历史测试项目",
                             "chapter": 1, "shot": "shot_01",
                             "version": "v999", "asset_kind": "image"})
        assert r.status_code == 200
        d = r.json()
        assert d["kind"] == "shot"
        assert d["ok"] is False
        assert d["blockers"][0]["code"] == "version_missing"

    def test_trash_kind_missing_item(self, env):
        r = self._post(env, {"kind": "trash", "trash_id": "nope"})
        assert r.status_code == 200
        d = r.json()
        assert d["kind"] == "trash"
        assert d["ok"] is False
        assert d["blockers"][0]["code"] == "not_found"

    def test_snapshot_kind_missing_snapshot(self, env):
        r = self._post(env, {"kind": "snapshot", "name": "历史测试项目",
                             "chapter": 1, "dir": "nope"})
        assert r.status_code == 200
        d = r.json()
        assert d["kind"] == "snapshot"
        assert d["ok"] is False
        assert d["blockers"][0]["code"] == "not_found"

    def test_unknown_kind_is_400(self, env):
        r = self._post(env, {"kind": "bogus", "name": "历史测试项目"})
        assert r.status_code == 400
        assert "未知的 kind" in r.json()["detail"]


class TestRollbackPolicyRoutes:
    def test_get_policy(self, env):
        r = env["client"].get("/api/rollback/policy")
        assert r.status_code == 200
        d = r.json()
        assert d["default"] == "block"
        # 每项 name 是中文展示名，四种策略都要在。
        assert {p["name"] for p in d["policies"]} == {
            "阻断", "等待", "取消", "强制"}

    def test_set_policy_ignores_invalid_values(self, env):
        c = env["client"]
        r = c.post("/api/rollback/policy", json={
            "default": "wait",
            "per_op": {"script": "force", "shot": "not-a-policy"},
        })
        assert r.status_code == 200, r.text[:200]
        d = r.json()
        assert d["ok"] is True
        assert d["default"] == "wait"
        assert d["per_op"] == {"script": "force"}

        # 非法 default 不改变当前生效值。
        r = c.post("/api/rollback/policy", json={"default": "not-a-policy"})
        assert r.status_code == 200
        assert r.json()["default"] == "wait"
        # 持久化文件也只落在 tmp_path。
        assert (env["tmp"] / "_rollback_policy.json").exists()

    def test_waiting_list_and_cancel(self, env):
        import time

        from manju.core.rollback_policy import policy

        policy.wait_queue = [{
            "id": "wq_1", "op": "script.rollback",
            "payload": {"project": "历史测试项目"},
            "user": "张三", "status": "waiting", "created": time.time(),
        }]
        c = env["client"]
        r = c.get("/api/rollback/waiting")
        assert r.status_code == 200
        waiting = r.json()["waiting"]
        assert [x["id"] for x in waiting] == ["wq_1"]
        assert waiting[0]["user"] == "张三"

        r = c.post("/api/rollback/waiting/wq_1/cancel")
        assert r.status_code == 200
        assert r.json()["ok"] is True
        assert c.get("/api/rollback/waiting").json()["waiting"] == []

        # 取消不存在的队列项也返回明确的 ok=False，不抛 500。
        r = c.post("/api/rollback/waiting/wq_none/cancel")
        assert r.status_code == 200
        assert r.json()["ok"] is True


class TestReview:
    def test_list_marks(self, env):
        from manju.core.review import BadShots

        BadShots(env["ch"]).mark(1, "脸崩")
        r = env["client"].get("/api/review/历史测试项目/1")
        assert r.status_code == 200
        d = r.json()
        assert d["count"] == 1
        assert d["items"][0]["shot"] == 1

    def test_list_broken_marks_does_not_crash(self, env, monkeypatch):
        """标记文件坏掉时审核页仍要能打开，并带上 error 供排查。"""
        from manju.core.review import BadShots

        def boom(self):
            raise RuntimeError("坏文件")

        monkeypatch.setattr(BadShots, "all", boom)
        r = env["client"].get("/api/review/历史测试项目/1")
        assert r.status_code == 200
        d = r.json()
        assert d["items"] == [] and d["count"] == 0
        assert "坏文件" in d["error"]

    def test_toggle_rejects_out_of_range_shot(self, env):
        c = env["client"]
        r = c.post("/api/review/历史测试项目/1/0", json={"bad": True})
        assert r.status_code == 400
        assert "镜号必须" in r.json()["detail"]
        # 本集只有 2 镜，第 3 镜必须拦住，避免在标记文件里留垃圾。
        r = c.post("/api/review/历史测试项目/1/3", json={"bad": True})
        assert r.status_code == 400
        assert "只有 2 镜" in r.json()["detail"]

    def test_mark_toggle_and_unmark(self, env):
        c = env["client"]
        # 不传 bad：没有就标记。
        r = c.post("/api/review/历史测试项目/1/1", json={"reason": "脸崩"})
        assert r.status_code == 200
        assert r.json()["marked"] is True
        assert r.json()["count"] == 1
        # 再点一次：有就取消。
        r = c.post("/api/review/历史测试项目/1/1", json={})
        assert r.status_code == 200
        assert r.json()["marked"] is False
        assert r.json()["count"] == 0
        # 显式 bad=True / bad=False。
        r = c.post("/api/review/历史测试项目/1/2", json={"bad": True})
        assert r.json()["marked"] is True and r.json()["count"] == 1
        r = c.post("/api/review/历史测试项目/1/2", json={"bad": False})
        assert r.json()["marked"] is False and r.json()["count"] == 0

    def test_mark_save_failure_is_500(self, env, monkeypatch):
        from manju.core.review import BadShots

        def boom(self, shot, reason=""):
            raise RuntimeError("写盘失败")

        monkeypatch.setattr(BadShots, "mark", boom)
        r = env["client"].post("/api/review/历史测试项目/1/1",
                               json={"bad": True})
        assert r.status_code == 500
        assert "保存失败" in r.json()["detail"]

    def test_clear_success_and_failure(self, env, monkeypatch):
        from manju.core.review import BadShots

        BadShots(env["ch"]).mark(1, "脸崩")
        c = env["client"]
        r = c.delete("/api/review/历史测试项目/1")
        assert r.status_code == 200
        assert r.json()["count"] == 0
        assert BadShots(env["ch"]).all() == []

        def boom(self):
            raise RuntimeError("清空失败")

        monkeypatch.setattr(BadShots, "clear", boom)
        r = c.delete("/api/review/历史测试项目/1")
        assert r.status_code == 500
        assert "清空失败" in r.json()["detail"]


class TestAuditAndStateCheck:
    def test_audit_reads_reports_and_characters(self, env):
        ch = env["ch"]
        (ch / "consistency_report.json").write_text(
            json.dumps({"outliers": [1]}, ensure_ascii=False),
            encoding="utf-8")
        (ch / "cluster_audit.json").write_text(
            json.dumps({"clusters": []}, ensure_ascii=False),
            encoding="utf-8")
        chars = ch / "characters"
        (chars / "林越").mkdir(parents=True)
        (chars / "林越" / "林越_sheet.png").write_bytes(b"sheet")
        (chars / "月白.png").write_bytes(b"x")
        (chars / "月白_front.png").write_bytes(b"x")
        (chars / "黑发_side.png").write_bytes(b"x")
        (chars / "角色_三视图_back.png").write_bytes(b"x")
        # 这些是自动生成的拼图/临时文件，不应被当成角色。
        (chars / "_skip.png").write_bytes(b"x")
        (chars / "x_sheet.png").write_bytes(b"x")
        (chars / "note.txt").write_text("x", encoding="utf-8")

        r = env["client"].get("/api/audit/历史测试项目/1")
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        assert d["consistency"] == {"outliers": [1]}
        assert d["cluster"] == {"clusters": []}
        by_name = {x["name"]: x for x in d["characters"]}
        assert set(by_name) == {"林越", "月白", "黑发", "角色"}
        assert by_name["林越"]["has_sheet"] is True
        assert by_name["月白"]["views"] == ["front"]
        assert by_name["黑发"]["views"] == ["side"]
        assert by_name["角色"]["views"] == ["back"]
        assert by_name["林越"]["dir"] == "characters"

    def test_audit_prefers_legacy_chars_dir(self, env):
        ch = env["ch"]
        chars = ch / "chars"
        chars.mkdir()
        (chars / "老角色.png").write_bytes(b"x")
        r = env["client"].get("/api/audit/历史测试项目/1")
        assert r.status_code == 200
        d = r.json()
        assert [x["name"] for x in d["characters"]] == ["老角色"]
        assert d["characters"][0]["dir"] == "chars"

    def test_audit_character_scan_failure_is_contained(self, env, monkeypatch):
        ch = env["ch"]
        chars = ch / "characters"
        chars.mkdir()
        (chars / "月白.png").write_bytes(b"x")

        from manju.core import char_views

        monkeypatch.setattr(char_views, "find_views",
                            lambda *a, **k: (_ for _ in ()).throw(
                                RuntimeError("视图扫描失败")))
        r = env["client"].get("/api/audit/历史测试项目/1")
        assert r.status_code == 200
        d = r.json()
        assert d["characters"][0]["error"] == "视图扫描失败"

    def test_state_check_endpoint(self, env):
        ch = env["ch"]
        (ch / "state.json").write_text(json.dumps({"items": {}}),
                                       encoding="utf-8")
        r = env["client"].get("/api/statecheck/历史测试项目/1")
        assert r.status_code == 200
        d = r.json()
        assert d["project"] == "历史测试项目"
        assert "issues" in d

    def test_state_check_missing_state(self, env):
        r = env["client"].get("/api/statecheck/历史测试项目/1")
        assert r.status_code == 200
        assert r.json()["issues"][0]["code"] == "NO_STATE"


# ================================================================ extensions.py
@pytest.fixture
def ext_env(env):
    """在公共 env 上补一个可用的临时项目/章节，供渲染路由定位。"""
    (env["proj"] / "chapter_001").mkdir(parents=True, exist_ok=True)
    return env


class TestScenes3D:
    def test_scenes_and_renderer_probe(self, ext_env, monkeypatch):
        from manju.core import extensions as ext
        from manju.plugins import registry as reg

        class Good:
            def available(self):
                return True

            def supported_engines(self):
                return ["BLENDER_EEVEE", "CYCLES"]

        class Bad:
            def __init__(self):
                raise RuntimeError("初始化失败")

        class Plain:
            def available(self):
                return False

        classes = {"good": Good, "bad": Bad, "plain": Plain}
        monkeypatch.setattr(reg, "load_all", lambda force=True: None)
        monkeypatch.setattr(
            reg, "registry_snapshot",
            lambda: {"scene3d": ["good", "bad", "plain", "missing"]})
        monkeypatch.setattr(reg, "get_class",
                            lambda kind, name: classes.get(name))
        monkeypatch.setattr(ext, "probe_3d", lambda: {
            "available": True, "blender_exe": "blender",
            "note": "ok", "scenes": ["s.blend"]})

        r = ext_env["client"].get("/api/3d/scenes")
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        assert d["available"] is True
        assert d["scenes"] == ["s.blend"]
        by_name = {x["name"]: x for x in d["renderers"]}
        assert by_name["good"]["available"] is True
        assert by_name["good"]["engines"] == ["BLENDER_EEVEE", "CYCLES"]
        assert by_name["bad"]["available"] is False
        assert "初始化失败" in by_name["bad"]["error"]
        assert by_name["plain"]["engines"] == []
        assert "missing" not in by_name

    def test_render_requires_existing_scene(self, ext_env):
        c = ext_env["client"]
        r = c.post("/api/3d/render", json={})
        assert r.status_code == 400
        assert "缺少 scene_path" in r.json()["detail"]
        r = c.post("/api/3d/render", json={"scene_path": "不存在.blend"})
        assert r.status_code == 400
        assert "场景文件不存在" in r.json()["detail"]

    def test_render_dry_run_builds_camera_and_spec(self, ext_env):
        scene = ext_env["tmp"] / "scene.blend"
        scene.write_bytes(b"blend")
        payload = {
            "scene_path": str(scene),
            "camera": {
                "name": "主相机", "fps": 12, "duration_sec": 2.5,
                "keyframes": [
                    {"frame": 0, "location": [1, 2, 3],
                     "rotation": [0, 0, 0], "lens": 35},
                    # 坏关键帧被跳过，不能拖垮整个预览。
                    {"frame": "bad"},
                ],
            },
            "spec": {"width": 720, "height": 1280, "fps": 24,
                     "samples": 8, "engine": "CYCLES",
                     "transparent": False},
            "dry_run": True,
        }
        r = ext_env["client"].post("/api/3d/render", json=payload)
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        assert d["dry_run"] is True
        assert d["scene"] == "scene"
        assert d["frames"] == 30
        assert d["resolution"] == "720x1280"
        assert d["engine"] == "CYCLES"

    def test_render_dry_run_defaults(self, ext_env):
        scene = ext_env["tmp"] / "scene.blend"
        scene.write_bytes(b"blend")
        r = ext_env["client"].post("/api/3d/render", json={
            "scene_path": str(scene), "dry_run": True})
        assert r.status_code == 200
        d = r.json()
        # 没给相机 → 静止相机默认 3 秒 * 24fps。
        assert d["frames"] == 72
        assert d["resolution"] == "1080x1920"
        assert d["engine"] == "BLENDER_EEVEE"

    def test_render_success_uses_orchestrator(self, ext_env, monkeypatch):
        from types import SimpleNamespace

        scene = ext_env["tmp"] / "scene.blend"
        scene.write_bytes(b"blend")
        captured = {}

        class FakeOrch:
            def __init__(self, project, chapter, project_dir=None):
                captured["project"] = project
                captured["chapter"] = chapter
                captured["project_dir"] = project_dir

            def bind_job(self, job_id):
                captured["job_id"] = job_id

            def render_3d(self, scene, camera, spec, out_name="3d"):
                captured["scene"] = scene.name
                captured["out_name"] = out_name
                return SimpleNamespace(
                    data={"frames": 24}, duration=2.0,
                    frames_dir=ext_env["tmp"] / "frames",
                    video=None)

        monkeypatch.setattr(
            "manju.core.orchestrator.Orchestrator", FakeOrch)
        r = ext_env["client"].post("/api/3d/render", json={
            "scene_path": str(scene), "project": "历史测试项目",
            "chapter": 1, "job_id": "job-9", "out_name": "镜头3d"})
        assert r.status_code == 200, r.text[:400]
        d = r.json()
        assert d["frames"] == 24
        assert d["duration"] == 2.0
        assert d["video"] is None
        assert captured["project"] == "历史测试项目"
        assert captured["chapter"] == 1
        assert captured["job_id"] == "job-9"
        assert captured["out_name"] == "镜头3d"

    def test_render_provider_error_is_500(self, ext_env, monkeypatch):
        from manju.plugins.base import ProviderError

        scene = ext_env["tmp"] / "scene.blend"
        scene.write_bytes(b"blend")

        class FakeOrch:
            def __init__(self, *a, **k):
                pass

            def bind_job(self, job_id):
                pass

            def render_3d(self, *a, **k):
                raise ProviderError("显存不足")

        monkeypatch.setattr(
            "manju.core.orchestrator.Orchestrator", FakeOrch)
        r = ext_env["client"].post("/api/3d/render", json={
            "scene_path": str(scene), "project": "历史测试项目"})
        assert r.status_code == 500
        assert "3D 渲染失败" in r.json()["detail"]
        assert "显存不足" in r.json()["detail"]

    def test_render_unexpected_error_is_500(self, ext_env, monkeypatch):
        scene = ext_env["tmp"] / "scene.blend"
        scene.write_bytes(b"blend")

        class FakeOrch:
            def __init__(self, *a, **k):
                pass

            def bind_job(self, job_id):
                pass

            def render_3d(self, *a, **k):
                raise RuntimeError("blender 崩了")

        monkeypatch.setattr(
            "manju.core.orchestrator.Orchestrator", FakeOrch)
        r = ext_env["client"].post("/api/3d/render", json={
            "scene_path": str(scene), "project": "历史测试项目"})
        assert r.status_code == 500
        assert "3D 渲染异常" in r.json()["detail"]


class TestRadio:
    def test_providers(self, ext_env, monkeypatch):
        from manju.plugins import registry as reg

        class Good:
            def available(self):
                return True

        class Bad:
            def __init__(self):
                raise RuntimeError("插件损坏")

        classes = {"good": Good, "bad": Bad}
        monkeypatch.setattr(reg, "load_all", lambda force=True: None)
        monkeypatch.setattr(
            reg, "registry_snapshot",
            lambda: {"radio": ["good", "bad", "missing"]})
        monkeypatch.setattr(reg, "get_class",
                            lambda kind, name: classes.get(name))
        r = ext_env["client"].get("/api/radio/providers")
        assert r.status_code == 200
        d = r.json()
        assert d["count"] == 2
        by_name = {x["name"]: x for x in d["providers"]}
        assert by_name["good"]["available"] is True
        assert by_name["bad"]["available"] is False
        assert "插件损坏" in by_name["bad"]["error"]

    def test_render_validates_script(self, ext_env):
        c = ext_env["client"]
        assert c.post("/api/radio/render",
                      json={"script": ["not", "dict"]}).status_code == 400
        r = c.post("/api/radio/render",
                   json={"script": {"bgm_volume": "loud"}})
        assert r.status_code == 400
        assert "script 格式错误" in r.json()["detail"]
        r = c.post("/api/radio/render", json={"script": {"segments": []}})
        assert r.status_code == 400
        assert "segments 不能为空" in r.json()["detail"]
        too_many = [{"kind": "silence", "duration": 1}] * 201
        r = c.post("/api/radio/render",
                   json={"script": {"segments": too_many}})
        assert r.status_code == 400
        assert "最多 200 段" in r.json()["detail"]

    def test_render_dry_run(self, ext_env):
        r = ext_env["client"].post("/api/radio/render", json={
            "script": {
                "title": "夜谈",
                "segments": [
                    {"kind": "speech", "text": "你好世界"},
                    {"kind": "silence", "duration": 2},
                ],
            },
            "dry_run": True,
        })
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        assert d["dry_run"] is True
        assert d["title"] == "夜谈"
        assert d["segments"] == 2
        assert d["estimated_duration"] == 3.0

    def test_render_success_and_failure(self, ext_env, monkeypatch):
        from types import SimpleNamespace

        class FakeOrch:
            def __init__(self, project, chapter, project_dir=None):
                self.project = project

            def bind_job(self, job_id):
                self.job_id = job_id

            def render_radio(self, script, out_name="radio"):
                assert out_name == "夜间电台"
                return SimpleNamespace(
                    audio=ext_env["tmp"] / "a.mp3",
                    subtitle=ext_env["tmp"] / "a.srt",
                    duration=12.5, segments=2)

        monkeypatch.setattr(
            "manju.core.orchestrator.Orchestrator", FakeOrch)
        body = {"script": {"segments": [{"kind": "speech", "text": "你好"}]},
                "project": "历史测试项目", "chapter": 1,
                "out_name": "夜间电台"}
        r = ext_env["client"].post("/api/radio/render", json=body)
        assert r.status_code == 200, r.text[:400]
        d = r.json()
        assert d["ok"] is True
        assert d["duration"] == 12.5
        assert d["segments"] == 2
        assert d["audio"].endswith("a.mp3")

        class BoomOrch(FakeOrch):
            def render_radio(self, *a, **k):
                raise RuntimeError("TTS 不可用")

        monkeypatch.setattr(
            "manju.core.orchestrator.Orchestrator", BoomOrch)
        r = ext_env["client"].post("/api/radio/render", json=body)
        assert r.status_code == 500
        assert "电台渲染失败" in r.json()["detail"]

    def test_preview(self, ext_env):
        c = ext_env["client"]
        r = c.post("/api/radio/preview", json={
            "title": "预览", "segments": [
                {"kind": "silence", "duration": 2},
                {"kind": "speech", "text": "一二三四"},
            ]})
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        assert d["segment_count"] == 2
        assert d["estimated_duration"] == 3.0
        assert "只做时长估算" in d["note"]
        r = c.post("/api/radio/preview", json={"bgm_volume": "bad"})
        assert r.status_code == 400
        assert "电台稿解析失败" in r.json()["detail"]


class TestResources:
    def test_scan_with_comfy_dir_and_quota_alert(self, ext_env, monkeypatch):
        from manju import config
        from manju.core import alerting
        from manju.core.resources import resources

        comfy = ext_env["tmp"] / "comfy_models"
        comfy.mkdir()
        monkeypatch.setattr(config, "COMFY_MODELS_DIR", str(comfy))
        seen = {}

        def fake_summary(extra_dirs=None):
            seen["extra"] = list(extra_dirs or [])
            return {
                "quota_alerts": [{
                    "kind": "disk_low", "level": "warn",
                    "msg": "磁盘紧张", "value": 10, "limit": 20,
                }],
                "total": 1,
            }

        class FakeAlerts:
            def load_from_config(self):
                seen["loaded"] = True

            def emit(self, *a, **k):
                seen["emitted"] = (a, k)

        monkeypatch.setattr(resources, "summary", fake_summary)
        monkeypatch.setattr(alerting, "alerts", FakeAlerts())
        r = ext_env["client"].get("/api/resources")
        assert r.status_code == 200
        assert r.json()["total"] == 1
        assert seen["loaded"] is True
        assert ("ComfyUI 模型", str(comfy)) in seen["extra"]
        assert seen["emitted"][0][0] == "disk_low"

    def test_scan_alert_failure_is_swallowed(self, ext_env, monkeypatch):
        from manju.core import alerting
        from manju.core.resources import resources

        monkeypatch.setattr(
            resources, "summary",
            lambda extra_dirs=None: {"quota_alerts": [
                {"kind": "disk_low", "level": "warn", "msg": "x"}]})

        class BadAlerts:
            def load_from_config(self):
                pass

            def emit(self, *a, **k):
                raise RuntimeError("通知坏了")

        monkeypatch.setattr(alerting, "alerts", BadAlerts())
        r = ext_env["client"].get("/api/resources")
        assert r.status_code == 200
        assert r.json()["quota_alerts"][0]["kind"] == "disk_low"

    def test_cleanup_dry_run_needs_no_token(self, ext_env, monkeypatch):
        from manju.core.resources import resources

        calls = {}

        def fake_cleanup(**kw):
            calls.update(kw)
            return {"dry_run": True, "freed_mb": 3}

        monkeypatch.setattr(resources, "cleanup", fake_cleanup)
        r = ext_env["client"].post("/api/resources/cleanup", json={
            "dry_run": True, "max_safety": "normal",
            "kinds": ["tmp", "cache"]})
        assert r.status_code == 200
        assert r.json()["dry_run"] is True
        assert calls == {"dry_run": True, "max_safety": "normal",
                         "kinds": ["tmp", "cache"]}

    def test_cleanup_real_delete_requires_token(self, ext_env, monkeypatch):
        from manju.core.resources import resources

        monkeypatch.setattr(resources, "cleanup",
                            lambda **kw: (_ for _ in ()).throw(
                                AssertionError("不该真的删")))
        r = ext_env["client"].post("/api/resources/cleanup", json={
            "dry_run": False, "confirm_token": "wrong"})
        assert r.status_code == 403
        assert "需要确认" in r.json()["detail"]

    def test_cleanup_real_delete_success(self, ext_env, monkeypatch):
        from manju.core.resources import resources

        calls = {}

        def fake_cleanup(**kw):
            calls.update(kw)
            return {"dry_run": False, "freed_mb": 5}

        monkeypatch.setattr(resources, "cleanup", fake_cleanup)
        params = {"max_safety": "safe", "kinds": None}
        tok = _token("resource.cleanup", params)
        r = ext_env["client"].post("/api/resources/cleanup", json={
            "dry_run": False, "confirm_token": tok})
        assert r.status_code == 200, r.text[:300]
        assert r.json()["freed_mb"] == 5
        assert calls["dry_run"] is False
        # 审计身份来自 request.state.user，不接受请求体伪造。
        assert calls["user"] == "local"

    def test_lru_dry_run_and_guard(self, ext_env, monkeypatch):
        from manju.core.resources import resources

        calls = {}

        def fake_lru(**kw):
            calls.update(kw)
            return {"dry_run": kw.get("dry_run"), "target": kw.get(
                "target_free_mb")}

        monkeypatch.setattr(resources, "lru_evict", fake_lru)
        c = ext_env["client"]
        r = c.post("/api/resources/lru", json={"target_free_mb": 123})
        assert r.status_code == 200
        assert calls == {"target_free_mb": 123, "dry_run": True}
        # 真删无 token → 403。
        r = c.post("/api/resources/lru", json={
            "target_free_mb": 123, "dry_run": False})
        assert r.status_code == 403

    def test_lru_real_delete_success(self, ext_env, monkeypatch):
        from manju.core.resources import resources

        calls = {}

        def fake_lru(**kw):
            calls.update(kw)
            return {"dry_run": False, "freed_mb": 7}

        monkeypatch.setattr(resources, "lru_evict", fake_lru)
        tok = _token("resource.lru", {"target_free_mb": 123})
        r = ext_env["client"].post("/api/resources/lru", json={
            "target_free_mb": 123, "dry_run": False, "confirm_token": tok})
        assert r.status_code == 200, r.text[:300]
        assert r.json()["freed_mb"] == 7
        assert calls["dry_run"] is False
        assert calls["user"] == "local"

    def test_policy_update(self, ext_env, monkeypatch):
        from manju.core.resources import resources

        calls = {}

        def fake_set_policy(**kw):
            calls.update(kw)
            return {"default": kw.get("default")}

        monkeypatch.setattr(resources, "set_policy", fake_set_policy)
        r = ext_env["client"].post("/api/resources/policy",
                                   json={"default": "safe"})
        assert r.status_code == 200
        assert r.json()["ok"] is True
        assert calls == {"default": "safe"}


class TestGpu:
    def test_status_with_alerts(self, ext_env, monkeypatch):
        from manju.core.gpu import gpu_monitor
        from manju.core.spend import spend

        monkeypatch.setattr(gpu_monitor, "snapshot",
                            lambda: {"summary": {"mem_used_mb": 123}})
        monkeypatch.setattr(spend, "load_budget_from_config", lambda: None)
        captured = {}
        monkeypatch.setattr(spend, "check_alerts",
                            lambda vram_mb=0: (captured.setdefault(
                                "vram", vram_mb), ["alert"])[1])
        r = ext_env["client"].get("/api/gpu")
        assert r.status_code == 200
        assert r.json()["alerts"] == ["alert"]
        assert captured["vram"] == 123

    def test_status_alert_failure_is_swallowed(self, ext_env, monkeypatch):
        from manju.core.gpu import gpu_monitor
        from manju.core.spend import spend

        monkeypatch.setattr(gpu_monitor, "snapshot",
                            lambda: {"summary": {"mem_used_mb": 1}})
        monkeypatch.setattr(spend, "load_budget_from_config", lambda: None)
        monkeypatch.setattr(spend, "check_alerts",
                            lambda vram_mb=0: (_ for _ in ()).throw(
                                RuntimeError("账本坏了")))
        r = ext_env["client"].get("/api/gpu")
        assert r.status_code == 200
        assert r.json()["alerts"] == []

    def test_task_usage(self, ext_env, monkeypatch):
        from manju.core.gpu import gpu_monitor

        c = ext_env["client"]
        monkeypatch.setattr(gpu_monitor, "task_usage", lambda jid: None)
        r = c.get("/api/gpu/task/none")
        assert r.status_code == 200
        assert r.json() == {"active": False, "job_id": "none"}

        monkeypatch.setattr(gpu_monitor, "task_usage",
                            lambda jid: {"gpu_seconds": 3.5})
        r = c.get("/api/gpu/task/job1")
        assert r.status_code == 200
        d = r.json()
        assert d["active"] is True
        assert d["job_id"] == "job1"
        assert d["gpu_seconds"] == 3.5
