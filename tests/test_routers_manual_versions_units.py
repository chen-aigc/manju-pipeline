# -*- coding: utf-8 -*-
"""人工素材与版本路由的离线分支测试（manual.py / versions.py）。

为什么单独补这一组：
    这两个路由文件此前的测试只覆盖了「顺利走通」的主流程。
    人工素材的认领/整理靠一堆文件名正则和冲突重命名，版本回滚靠
    运行态策略与确认 token 的组合 —— 这些分支一旦写错，症状是
    「文件没归位」或「回滚悄悄没执行」，从界面很难看出来。

测试边界：
    只使用 tmp_path 下的临时项目；危险操作的 token 通过核心
    danger.request 在内存里申请，通知/审计在 fixture 里静默掉，
    不碰真实 projects、_users.json 或任何外部服务。
"""
import json
import shutil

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
    """危险操作成功后的飞书通知/落库与测试无关，统一静默。"""
    from manju.core.danger import danger

    monkeypatch.setattr(danger, "notify", lambda *a, **k: None)
    monkeypatch.setattr(danger, "log", lambda *a, **k: None)


@pytest.fixture
def env(tmp_path, monkeypatch):
    """临时项目根 + 关掉鉴权的 TestClient。"""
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
    # 审计中间件每次写请求都会落盘，测试期间必须改到临时文件。
    monkeypatch.setenv("MANJU_AUDIT_LOG", str(tmp_path / "audit.jsonl"))
    try:
        usage_db._QUEUE.clear()
    except Exception:  # noqa: BLE001
        pass

    from manju.web import server

    monkeypatch.setattr(server, "PROJECTS", projects)
    monkeypatch.setattr(server, "auth", _OffAuth())

    # 回滚策略单例建在 import 时；换掉存储路径与当前值，避免读写真实项目。
    from manju.core.rollback_policy import policy

    monkeypatch.setattr(policy, "store_path", tmp_path / "_rollback_policy.json")
    monkeypatch.setattr(policy, "default", "block")
    monkeypatch.setattr(policy, "per_op", {})
    monkeypatch.setattr(policy, "wait_queue", [])

    # 运行态是进程级单例，默认无任务；需要「运行中」的用例会再次覆盖。
    from manju.core.runtime import runtime

    monkeypatch.setattr(runtime, "running_jobs", lambda: [])
    monkeypatch.setattr(runtime, "is_busy", lambda: False)
    monkeypatch.setattr(runtime, "describe", lambda: "")

    from fastapi.testclient import TestClient

    client = TestClient(server.app, raise_server_exceptions=False)

    yield {"client": client, "projects": projects, "tmp": tmp_path}

    try:
        if usage_db._CONN is not None:
            usage_db._CONN.close()
    except Exception:  # noqa: BLE001
        pass
    monkeypatch.setattr(usage_db, "_CONN", None)


def _make_project(projects, name="手工测试项目"):
    """建一个带基础目录的临时项目。"""
    proj = projects / name
    ch = proj / "chapter_001"
    for sub in ("images", "videos", "audio"):
        (ch / sub).mkdir(parents=True, exist_ok=True)
    for sub in ("_inbox", "_待确认", "images", "videos_ok", "audio"):
        (ch / "manual" / sub).mkdir(parents=True, exist_ok=True)
    return proj, ch


def _token(op, params):
    """在内存里申请一次性确认 token。"""
    from manju.core.danger import danger

    resp, err = danger.request(op, params)
    assert err == "", err
    return resp["token"]


def _write_script(ch, shots=1, title="旧版"):
    """写一份最小 script.json。"""
    data = {
        "chapter": 1,
        "title": title,
        "shots": [
            {"index": i, "narration": f"旁白{i}", "shots": []}
            for i in range(1, shots + 1)
        ],
    }
    (ch / "script.json").write_text(
        json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


# ================================================================ manual.py
class TestManualPendingFile:
    def test_requires_project_and_file(self, env):
        c = env["client"]
        assert c.get("/api/manual/pending/file").status_code == 400
        assert c.get("/api/manual/pending/file",
                     params={"project": "p"}).status_code == 400

    def test_rejects_path_in_filename(self, env):
        _make_project(env["projects"])
        r = env["client"].get("/api/manual/pending/file", params={
            "project": "手工测试项目", "file": "../secret.txt"})
        assert r.status_code == 400
        assert "文件名不允许带路径" in r.json()["detail"]

    def test_missing_file_is_404(self, env):
        _make_project(env["projects"])
        r = env["client"].get("/api/manual/pending/file", params={
            "project": "手工测试项目", "file": "不存在.png"})
        assert r.status_code == 404

    def test_serves_pending_file(self, env):
        _, ch = _make_project(env["projects"])
        (ch / "manual" / "_待确认" / "待定.png").write_bytes(b"png-bytes")
        r = env["client"].get("/api/manual/pending/file", params={
            "project": "手工测试项目", "file": "待定.png"})
        assert r.status_code == 200
        assert r.content == b"png-bytes"


class TestManualPending:
    def test_requires_project(self, env):
        assert env["client"].get("/api/manual/pending").status_code == 400

    def test_missing_and_empty_pending_dir(self, env):
        proj = env["projects"] / "手工测试项目"
        (proj / "chapter_001").mkdir(parents=True)
        c = env["client"]
        r = c.get("/api/manual/pending", params={"project": "手工测试项目"})
        assert r.status_code == 200
        assert r.json()["count"] == 0

        (proj / "chapter_001" / "manual" / "_待确认").mkdir(parents=True)
        r = c.get("/api/manual/pending", params={"project": "手工测试项目"})
        assert r.status_code == 200
        assert r.json()["items"] == []

    def test_suggests_image_and_video_and_survives_broken_fingerprint(
            self, env, monkeypatch):
        """图片/视频都推荐最像的镜号；单个文件指纹失败不能拖垮整个列表。"""
        import tempfile

        _, ch = _make_project(env["projects"])
        pending = ch / "manual" / "_待确认"
        img_dir = ch / "images"
        (img_dir / "shot_01.png").write_bytes(b"ref1")
        (img_dir / "shot_02.png").write_bytes(b"ref2")
        (pending / "a.png").write_bytes(b"new")
        (pending / "b.mp4").write_bytes(b"video")
        (pending / "坏图.png").write_bytes(b"broken")
        (pending / "c.mp3").write_bytes(b"ID3audio")

        from manju.core import consistency, video_check

        def fake_fingerprint(path):
            if path.name == "坏图.png":
                raise RuntimeError("坏图")
            return "fp:" + path.name

        monkeypatch.setattr(consistency, "fingerprint", fake_fingerprint)
        monkeypatch.setattr(consistency, "similarity",
                            lambda a, b: 0.9 if "a.png" in a else 0.5)

        # 路由会 mkdtemp 抽帧；把临时目录也圈进 tmp_path，避免写系统临时目录。
        tmp_dir = env["tmp"] / "_pnd_fake"

        def fake_mkdtemp(prefix=""):
            tmp_dir.mkdir(parents=True, exist_ok=True)
            return str(tmp_dir)

        def fake_extract(_f, _t, frame):
            frame.write_bytes(b"frame")
            return True

        monkeypatch.setattr(tempfile, "mkdtemp", fake_mkdtemp)
        monkeypatch.setattr(video_check, "_extract_frame", fake_extract)

        r = env["client"].get("/api/manual/pending", params={
            "project": "手工测试项目", "chapter": 1})
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        assert d["count"] == 4
        assert d["total_shots"] == 2
        by_name = {x["file"]: x for x in d["items"]}
        assert by_name["a.png"]["suggest"] == 1
        assert by_name["a.png"]["similarity"] == 0.9
        assert by_name["a.png"]["thumb_ok"] is True
        # 坏图指纹抛错后仍返回，thumb_ok 保持 False。
        assert by_name["坏图.png"]["thumb_ok"] is False
        assert by_name["坏图.png"]["suggest"] is None
        # 视频走抽帧，抽帧成功才标记 thumb_ok。
        assert by_name["b.mp4"]["thumb_ok"] is True
        assert by_name["b.mp4"]["kind"] == "video"
        # 音频不做相似度。
        assert by_name["c.mp3"]["kind"] == "audio"
        assert by_name["c.mp3"]["thumb_ok"] is False

    def test_video_extract_failure_is_tolerated(self, env, monkeypatch):
        """抽帧失败时整个待确认列表仍应成功返回。"""
        import tempfile

        _, ch = _make_project(env["projects"])
        (ch / "images" / "shot_01.png").write_bytes(b"ref")
        (ch / "manual" / "_待确认" / "b.mp4").write_bytes(b"video")

        from manju.core import consistency, video_check

        monkeypatch.setattr(consistency, "fingerprint", lambda p: "fp")
        monkeypatch.setattr(consistency, "similarity", lambda a, b: 0.9)
        tmp_dir = env["tmp"] / "_pnd_fail"
        monkeypatch.setattr(
            tempfile, "mkdtemp",
            lambda prefix="": (tmp_dir.mkdir(exist_ok=True), str(tmp_dir))[1])
        monkeypatch.setattr(video_check, "_extract_frame",
                            lambda *a: False)

        r = env["client"].get("/api/manual/pending", params={
            "project": "手工测试项目"})
        assert r.status_code == 200
        item = r.json()["items"][0]
        assert item["kind"] == "video"
        assert item["thumb_ok"] is False


class TestManualClaim:
    def test_validation_errors(self, env):
        _, ch = _make_project(env["projects"])
        c = env["client"]
        assert c.post("/api/manual/claim", json={}).status_code == 400
        assert c.post("/api/manual/claim",
                      json={"project": "手工测试项目"}).status_code == 400
        assert c.post("/api/manual/claim", json={
            "project": "手工测试项目", "file": "../x.png"}).status_code == 400
        assert c.post("/api/manual/claim", json={
            "project": "手工测试项目", "file": "a.png",
            "chapter": "第一集"}).status_code == 400
        assert c.post("/api/manual/claim", json={
            "project": "手工测试项目", "file": "a.png",
            "shot": 1000}).status_code == 400
        assert c.post("/api/manual/claim", json={
            "project": "手工测试项目", "file": "a.png",
            "shot": 0}).status_code == 400

    def test_missing_source_is_404(self, env):
        _make_project(env["projects"])
        r = env["client"].post("/api/manual/claim", json={
            "project": "手工测试项目", "file": "无此文件.png", "shot": 1})
        assert r.status_code == 404

    def test_target_exists_is_409(self, env):
        _, ch = _make_project(env["projects"])
        (ch / "manual" / "_待确认" / "a.png").write_bytes(b"new")
        (ch / "manual" / "images" / "shot_02.png").write_bytes(b"old")
        r = env["client"].post("/api/manual/claim", json={
            "project": "手工测试项目", "file": "a.png",
            "shot": 2, "kind": "auto"})
        assert r.status_code == 409
        assert "目标已存在" in r.json()["detail"]
        # 冲突时源文件不能被移走。
        assert (ch / "manual" / "_待确认" / "a.png").exists()

    def test_claim_auto_image_video_and_audio(self, env):
        _, ch = _make_project(env["projects"])
        pending = ch / "manual" / "_待确认"
        (pending / "a.png").write_bytes(b"img")
        (pending / "v.mov").write_bytes(b"vid")
        (pending / "voice.mp3").write_bytes(b"aud")
        c = env["client"]

        r = c.post("/api/manual/claim", json={
            "project": "手工测试项目", "file": "a.png", "shot": 3})
        assert r.status_code == 200, r.text[:200]
        assert r.json()["rel"] == "images/shot_03.png"
        assert (ch / "manual" / "images" / "shot_03.png").exists()
        assert not (pending / "a.png").exists()

        r = c.post("/api/manual/claim", json={
            "project": "手工测试项目", "file": "v.mov", "shot": 4})
        assert r.status_code == 200
        assert (ch / "manual" / "videos_ok" / "shot_04.mov").exists()

        r = c.post("/api/manual/claim", json={
            "project": "手工测试项目", "file": "voice.mp3",
            "shot": 5, "line": 2})
        assert r.status_code == 200
        assert r.json()["rel"] == "audio/s05_02.mp3"
        assert (ch / "manual" / "audio" / "s05_02.mp3").exists()

    def test_explicit_unknown_kind_falls_into_audio(self, env):
        """kind 非 auto 且不是 image/video 时按音频落位（老前端兼容）。"""
        _, ch = _make_project(env["projects"])
        (ch / "manual" / "_待确认" / "x.wav").write_bytes(b"wav")
        r = env["client"].post("/api/manual/claim", json={
            "project": "手工测试项目", "file": "x.wav",
            "shot": 1, "kind": "something"})
        assert r.status_code == 200
        assert (ch / "manual" / "audio" / "s01_01.wav").exists()

    def test_move_failure_is_500(self, env, monkeypatch):
        _, ch = _make_project(env["projects"])
        (ch / "manual" / "_待确认" / "a.png").write_bytes(b"img")

        def boom(*a, **k):
            raise OSError("磁盘只读")

        monkeypatch.setattr(shutil, "move", boom)
        r = env["client"].post("/api/manual/claim", json={
            "project": "手工测试项目", "file": "a.png", "shot": 1})
        assert r.status_code == 500
        assert "移动失败" in r.json()["detail"]


class TestManualPendingClear:
    def test_validation_errors(self, env):
        c = env["client"]
        assert c.post("/api/manual/pending/clear", json={}).status_code == 400
        assert c.post("/api/manual/pending/clear", json={
            "project": "手工测试项目", "chapter": "x"}).status_code == 400

    def test_missing_pending_returns_zero(self, env):
        proj = env["projects"] / "手工测试项目"
        (proj / "chapter_001").mkdir(parents=True)
        r = env["client"].post("/api/manual/pending/clear", json={
            "project": "手工测试项目", "chapter": 1})
        assert r.status_code == 200
        assert r.json() == {"ok": True, "deleted": 0}

    def test_moves_files_to_trash(self, env):
        _, ch = _make_project(env["projects"])
        pending = ch / "manual" / "_待确认"
        (pending / "a.png").write_bytes(b"a")
        (pending / "b.png").write_bytes(b"b")
        r = env["client"].post("/api/manual/pending/clear", json={
            "project": "手工测试项目", "chapter": 1})
        assert r.status_code == 200
        assert r.json() == {"ok": True, "deleted": 2}
        assert list(pending.iterdir()) == []
        # 走回收站：项目根下应出现一个带 manifest 的条目目录。
        manifests = list(env["projects"].glob("*/manifest.json"))
        assert len(manifests) == 1

    def test_trash_failure_falls_back_to_rmtree(self, env, monkeypatch):
        _, ch = _make_project(env["projects"])
        pending = ch / "manual" / "_待确认"
        (pending / "a.png").write_bytes(b"a")

        from manju.core import trash as trash_mod

        class _Boom:
            def __init__(self, *a, **k):
                raise RuntimeError("回收站不可用")

        monkeypatch.setattr(trash_mod, "TrashManager", _Boom)
        r = env["client"].post("/api/manual/pending/clear", json={
            "project": "手工测试项目", "chapter": 1})
        assert r.status_code == 200
        assert r.json()["deleted"] == 1
        assert not pending.exists()


class TestManualOrganize:
    def _inbox(self, env):
        _, ch = _make_project(env["projects"])
        # 预置一个已存在的目标文件，验证冲突不覆盖而是改名。
        (ch / "manual" / "images" / "shot_01.png").write_bytes(b"old")
        # 预置待确认同名文件，验证改名避让。
        (ch / "manual" / "_待确认" / "乱名.png").write_bytes(b"old-pending")
        inbox = ch / "manual" / "_inbox"
        files = {
            "shot_01.png": b"img1",
            "s01_02.mp3": b"aud1",
            "第3镜.png": b"img3",
            "镜4.png": b"img4",
            "07.mp4": b"vid7",
            "x_08.jpg": b"img8",
            "09_10.wav": b"aud9",
            "s11_12.mp3": b"aud11",
            "12_3.m4a": b"aud12",
            "shot_013.png": b"img13",
            "SHOT-14.png": b"img14",
            "s 15_1.mp4": b"vid15",
            "乱名.png": b"pending",
            "bad.xyz": b"unsupported",
            "clip.mov": b"unknown-shot",
            "unknown_no_ext": b"noext",
        }
        for name, data in files.items():
            (inbox / name).write_bytes(data)
        return ch, inbox

    def test_validation_and_missing_project(self, env):
        c = env["client"]
        assert c.post("/api/manual/organize", json={}).status_code == 400
        assert c.post("/api/manual/organize", json={
            "project": "手工测试项目", "chapter": "x"}).status_code == 400
        assert c.post("/api/manual/organize", json={
            "project": "不存在的项目", "chapter": 1}).status_code == 404

    def test_empty_inbox(self, env):
        _make_project(env["projects"])
        r = env["client"].post("/api/manual/organize", json={
            "project": "手工测试项目", "chapter": 1})
        assert r.status_code == 200
        d = r.json()
        assert d["moved"] == 0 and d["pending"] == 0 and d["conflicts"] == 0
        assert "inbox 是空的" in d["detail"]

    def test_organizes_all_name_patterns_and_conflicts(self, env):
        ch, inbox = self._inbox(env)
        r = env["client"].post("/api/manual/organize", json={
            "project": "手工测试项目", "chapter": 1})
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        assert d["ok"] is True
        assert d["moved"] == 12, d["details"]
        assert d["conflicts"] == 1
        assert d["pending"] == 4
        manual = ch / "manual"
        # 冲突改名，不覆盖旧图。
        assert (manual / "images" / "shot_01.png").read_bytes() == b"old"
        assert (manual / "images" / "shot_01_2.png").read_bytes() == b"img1"
        assert (manual / "audio" / "s01_02.mp3").exists()
        assert (manual / "images" / "shot_03.png").exists()
        assert (manual / "images" / "shot_04.png").exists()
        assert (manual / "videos_ok" / "shot_07.mp4").exists()
        assert (manual / "images" / "shot_08.jpg").exists()
        # 09_10.wav 同时能解析出镜号和台词号，音频目标名要两段都用上。
        assert (manual / "audio" / "s09_10.wav").exists()
        assert (manual / "audio" / "s11_12.mp3").exists()
        assert (manual / "audio" / "s12_03.m4a").exists()
        assert (manual / "images" / "shot_13.png").exists()
        assert (manual / "images" / "shot_14.png").exists()
        assert (manual / "videos_ok" / "shot_15.mp4").exists()
        # 认不出镜号/后缀的进待确认；同名文件避让成 _2。
        assert (manual / "_待确认" / "bad.xyz").exists()
        assert (manual / "_待确认" / "clip.mov").exists()
        assert (manual / "_待确认" / "unknown_no_ext").exists()
        assert (manual / "_待确认" / "乱名.png").read_bytes() == b"old-pending"
        assert (manual / "_待确认" / "乱名_2.png").read_bytes() == b"pending"
        assert list(inbox.iterdir()) == []

    def test_dry_run_does_not_move(self, env):
        _, ch = _make_project(env["projects"])
        inbox = ch / "manual" / "_inbox"
        (inbox / "shot_01.png").write_bytes(b"a")
        (inbox / "乱名.png").write_bytes(b"b")
        r = env["client"].post("/api/manual/organize", json={
            "project": "手工测试项目", "chapter": 1, "dry": True})
        assert r.status_code == 200
        d = r.json()
        assert d["dry"] is True
        assert d["moved"] == 0
        assert d["pending"] == 1
        assert len(d["details"]) == 2
        assert any("会移到" in x["result"] for x in d["details"])
        # dry_run 只预览，源文件必须原地不动。
        assert (inbox / "shot_01.png").exists()
        assert (inbox / "乱名.png").exists()

    def test_move_failure_is_reported_per_file(self, env, monkeypatch):
        _, ch = _make_project(env["projects"])
        inbox = ch / "manual" / "_inbox"
        (inbox / "s01_01.mp3").write_bytes(b"a")

        def boom(*a, **k):
            raise OSError("权限不足")

        monkeypatch.setattr(shutil, "move", boom)
        r = env["client"].post("/api/manual/organize", json={
            "project": "手工测试项目", "chapter": 1})
        assert r.status_code == 200
        d = r.json()
        assert d["moved"] == 0
        assert "失败" in d["details"][0]["result"]
        # 失败时文件留在 inbox，交给用户重试。
        assert (inbox / "s01_01.mp3").exists()


class TestManualInbox:
    def test_requires_project(self, env):
        assert env["client"].get("/api/manual/inbox").status_code == 400

    def test_missing_inbox(self, env):
        proj = env["projects"] / "手工测试项目"
        (proj / "chapter_001").mkdir(parents=True)
        r = env["client"].get("/api/manual/inbox", params={
            "project": "手工测试项目"})
        assert r.status_code == 200
        assert r.json()["exists"] is False
        assert r.json()["count"] == 0

    def test_lists_at_most_twenty_names(self, env):
        _, ch = _make_project(env["projects"])
        inbox = ch / "manual" / "_inbox"
        for i in range(25):
            (inbox / f"f{i:02d}.png").write_bytes(b"x")
        r = env["client"].get("/api/manual/inbox", params={
            "project": "手工测试项目", "chapter": 1})
        assert r.status_code == 200
        d = r.json()
        assert d["exists"] is True
        assert d["count"] == 25
        assert len(d["files"]) == 20


# ================================================================ versions.py
@pytest.fixture
def ver_env(env):
    """在公共 env 上建好「版本测试项目 / chapter_001」。"""
    proj, ch = _make_project(env["projects"], "版本测试项目")
    (ch / "history").mkdir(parents=True, exist_ok=True)
    env.update({"project": "版本测试项目", "proj": proj, "ch": ch})
    return env


class TestVersionRead:
    def test_overview_and_list(self, ver_env):
        _write_script(ver_env["ch"])
        c = ver_env["client"]
        r = c.get("/api/versions/版本测试项目/1")
        assert r.status_code == 200
        assert "script_versions" in r.json()
        r = c.get("/api/versions/版本测试项目/1/script")
        assert r.status_code == 200
        assert r.json()["versions"] == []

    def test_missing_project_is_404(self, ver_env):
        r = ver_env["client"].get("/api/versions/不存在的项目/1")
        assert r.status_code == 404

    def test_archive_read_and_diff(self, ver_env):
        ch = ver_env["ch"]
        c = ver_env["client"]
        _write_script(ch, title="第一版")
        r = c.post("/api/versions/版本测试项目/1/script/archive",
                   json={"reason": "首版", "source": "test"})
        assert r.status_code == 200, r.text[:200]
        v1 = r.json()["version"]["id"]
        # 改内容后再归档一次，形成两个版本。
        _write_script(ch, title="第二版")
        r = c.post("/api/versions/版本测试项目/1/script/archive", json={})
        assert r.status_code == 200
        v2 = r.json()["version"]["id"]
        assert v1 != v2

        r = c.get(f"/api/versions/版本测试项目/1/script/{v1}")
        assert r.status_code == 200
        assert "第一版" in r.json()["content"]

        r = c.get(f"/api/versions/版本测试项目/1/script/{v1}/diff/{v2}")
        assert r.status_code == 200
        assert isinstance(r.json()["diff"], str)

        r = c.get("/api/versions/版本测试项目/1/script/没有这个版本")
        assert r.status_code == 404

    def test_archive_without_script_is_404(self, ver_env):
        # chapter_009 没有 script.json；归档应返回 404，不应创建空版本。
        r = ver_env["client"].post(
            "/api/versions/版本测试项目/9/script/archive", json={})
        assert r.status_code == 404
        assert "剧本文件不存在" in r.json()["detail"]


class TestVersionRollback:
    def test_missing_version_is_409(self, ver_env):
        _write_script(ver_env["ch"])
        r = ver_env["client"].post(
            "/api/versions/版本测试项目/1/script/不存在的版本/rollback", json={})
        assert r.status_code == 409
        assert r.json()["detail"]["detail"] == "回滚被拒绝"
        assert r.json()["detail"]["blockers"][0]["code"] == "version_missing"

    def test_same_content_is_skipped(self, ver_env):
        ch = ver_env["ch"]
        c = ver_env["client"]
        _write_script(ch, title="旧版")
        v1 = c.post("/api/versions/版本测试项目/1/script/archive",
                    json={}).json()["version"]["id"]
        # 当前文件与目标版本内容一致 → 无需回滚。
        r = c.post(f"/api/versions/版本测试项目/1/script/{v1}/rollback",
                   json={})
        assert r.status_code == 200
        assert r.json()["skipped"] is True
        assert "无需回滚" in r.json()["msg"]

    def test_missing_confirm_token_is_403(self, ver_env):
        ch = ver_env["ch"]
        c = ver_env["client"]
        _write_script(ch, title="旧版")
        v1 = c.post("/api/versions/版本测试项目/1/script/archive",
                    json={}).json()["version"]["id"]
        _write_script(ch, title="新版")
        r = c.post(f"/api/versions/版本测试项目/1/script/{v1}/rollback",
                   json={"confirm_token": "wrong"})
        assert r.status_code == 403
        assert "需要确认" in r.json()["detail"]

    def test_rollback_success_and_state(self, ver_env):
        ch = ver_env["ch"]
        c = ver_env["client"]
        _write_script(ch, title="旧版")
        v1 = c.post("/api/versions/版本测试项目/1/script/archive",
                    json={}).json()["version"]["id"]
        _write_script(ch, title="新版")
        tok = _token("script.rollback",
                     {"project": "版本测试项目", "version": v1})
        r = c.post(f"/api/versions/版本测试项目/1/script/{v1}/rollback",
                   json={"confirm_token": tok})
        assert r.status_code == 200, r.text[:300]
        assert r.json()["ok"] is True
        # 回滚后磁盘上的剧本真的回到了旧版。
        data = json.loads((ch / "script.json").read_text(encoding="utf-8"))
        assert data["title"] == "旧版"

    def test_rollback_failure_is_400(self, ver_env, monkeypatch):
        ch = ver_env["ch"]
        c = ver_env["client"]
        _write_script(ch, title="旧版")
        v1 = c.post("/api/versions/版本测试项目/1/script/archive",
                    json={}).json()["version"]["id"]
        _write_script(ch, title="新版")

        from manju.core.versioning import VersionManager

        monkeypatch.setattr(VersionManager, "rollback_script",
                            lambda self, vid: (False, "回滚写盘失败"))
        tok = _token("script.rollback",
                     {"project": "版本测试项目", "version": v1})
        r = c.post(f"/api/versions/版本测试项目/1/script/{v1}/rollback",
                   json={"confirm_token": tok})
        assert r.status_code == 400
        assert r.json()["detail"] == "回滚写盘失败"

    def test_running_job_blocks_by_default(self, ver_env, monkeypatch):
        ch = ver_env["ch"]
        c = ver_env["client"]
        _write_script(ch, title="旧版")
        v1 = c.post("/api/versions/版本测试项目/1/script/archive",
                    json={}).json()["version"]["id"]
        _write_script(ch, title="新版")

        from manju.core.runtime import runtime

        monkeypatch.setattr(runtime, "running_jobs", lambda: ["job-1"])
        monkeypatch.setattr(runtime, "describe", lambda: "任务运行中")
        r = c.post(f"/api/versions/版本测试项目/1/script/{v1}/rollback",
                   json={})
        assert r.status_code == 409
        assert r.json()["detail"]["blockers"][0]["code"] == "job_running"

    def test_running_job_cancel_success(self, ver_env, monkeypatch):
        ch = ver_env["ch"]
        c = ver_env["client"]
        _write_script(ch, title="旧版")
        v1 = c.post("/api/versions/版本测试项目/1/script/archive",
                    json={}).json()["version"]["id"]
        _write_script(ch, title="新版")

        from manju.core.runtime import runtime

        monkeypatch.setattr(runtime, "running_jobs", lambda: ["job-1"])
        monkeypatch.setattr(runtime, "describe", lambda: "任务运行中")
        monkeypatch.setattr(
            "manju.web.routers.versions._cancel_all_running",
            lambda: (True, "已取消 1 个任务", ["job-1"]))
        tok = _token("script.rollback",
                     {"project": "版本测试项目", "version": v1})
        r = c.post(f"/api/versions/版本测试项目/1/script/{v1}/rollback",
                   json={"policy": "cancel", "confirm_token": tok})
        assert r.status_code == 200, r.text[:300]
        assert r.json()["ok"] is True
        assert r.json()["check"]["info"]["cancelled_jobs"] == ["job-1"]
        assert json.loads((ch / "script.json").read_text(
            encoding="utf-8"))["title"] == "旧版"

    def test_running_job_cancel_failure_is_409(self, ver_env, monkeypatch):
        ch = ver_env["ch"]
        c = ver_env["client"]
        _write_script(ch, title="旧版")
        v1 = c.post("/api/versions/版本测试项目/1/script/archive",
                    json={}).json()["version"]["id"]
        _write_script(ch, title="新版")

        from manju.core.runtime import runtime

        monkeypatch.setattr(runtime, "running_jobs", lambda: ["job-1"])
        monkeypatch.setattr(runtime, "describe", lambda: "任务运行中")
        monkeypatch.setattr(
            "manju.web.routers.versions._cancel_all_running",
            lambda: (False, "取消超时", []))
        r = c.post(f"/api/versions/版本测试项目/1/script/{v1}/rollback",
                   json={"policy": "cancel"})
        assert r.status_code == 409
        assert "取消任务失败" in r.json()["detail"]["detail"]
        assert r.json()["detail"]["cancelled"] == []

    def test_running_job_wait_queues(self, ver_env, monkeypatch):
        ch = ver_env["ch"]
        c = ver_env["client"]
        _write_script(ch, title="旧版")
        v1 = c.post("/api/versions/版本测试项目/1/script/archive",
                    json={}).json()["version"]["id"]
        _write_script(ch, title="新版")

        from manju.core.rollback_policy import policy
        from manju.core.runtime import runtime

        monkeypatch.setattr(runtime, "running_jobs", lambda: ["job-1"])
        monkeypatch.setattr(runtime, "describe", lambda: "任务运行中")
        captured = {}
        monkeypatch.setattr(
            policy, "enqueue",
            lambda op, payload, cb, user="": (
                captured.update({"op": op, "payload": payload, "user": user}),
                "wq_test")[1])
        r = c.post(f"/api/versions/版本测试项目/1/script/{v1}/rollback",
                   json={"policy": "wait", "user": "张三"})
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        assert d["queued"] is True and d["queue_id"] == "wq_test"
        assert captured["op"] == "script.rollback"
        assert captured["payload"]["version"] == v1
        assert captured["user"] == "张三"

    def test_running_job_force_rolls_back(self, ver_env, monkeypatch):
        ch = ver_env["ch"]
        c = ver_env["client"]
        _write_script(ch, title="旧版")
        v1 = c.post("/api/versions/版本测试项目/1/script/archive",
                    json={}).json()["version"]["id"]
        _write_script(ch, title="新版")

        from manju.core.runtime import runtime

        monkeypatch.setattr(runtime, "running_jobs", lambda: ["job-1"])
        monkeypatch.setattr(runtime, "describe", lambda: "任务运行中")
        tok = _token("script.rollback",
                     {"project": "版本测试项目", "version": v1})
        r = c.post(f"/api/versions/版本测试项目/1/script/{v1}/rollback",
                   json={"policy": "force", "confirm_token": tok})
        assert r.status_code == 200, r.text[:300]
        assert r.json()["ok"] is True
        assert json.loads((ch / "script.json").read_text(
            encoding="utf-8"))["title"] == "旧版"


class TestShotVersions:
    def _add_version(self, ver_env):
        img = ver_env["ch"] / "images" / "shot_01.png"
        img.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 200)
        from manju.core.versioning import VersionManager

        meta = VersionManager(ver_env["proj"], chapter=1).add_shot_version(
            "shot_01", img, reason="测试版本")
        return meta["version"]

    def test_list_and_choose_flow(self, ver_env):
        v1 = self._add_version(ver_env)
        c = ver_env["client"]
        r = c.get("/api/versions/版本测试项目/1/shots/shot_01")
        assert r.status_code == 200
        assert [x["version"] for x in r.json()["versions"]] == [v1]
        assert r.json()["chosen"] is None

        # 缺 version → 400。
        assert c.post("/api/versions/版本测试项目/1/shots/shot_01/choose",
                      json={}).status_code == 400
        # 没有确认 token → 403。
        r = c.post("/api/versions/版本测试项目/1/shots/shot_01/choose",
                   json={"version": v1, "confirm_token": "wrong"})
        assert r.status_code == 403
        # 版本不存在 → 400（但 token 参数要先匹配）。
        tok = _token("asset.choose", {
            "project": "版本测试项目", "chapter": 1,
            "shot": "shot_01", "version": "v999", "kind": "image"})
        r = c.post("/api/versions/版本测试项目/1/shots/shot_01/choose",
                   json={"version": "v999", "confirm_token": tok})
        assert r.status_code == 400
        assert "版本不存在" in r.json()["detail"]

        # 正常选用。
        tok = _token("asset.choose", {
            "project": "版本测试项目", "chapter": 1,
            "shot": "shot_01", "version": v1, "kind": "image"})
        r = c.post("/api/versions/版本测试项目/1/shots/shot_01/choose",
                   json={"version": v1, "confirm_token": tok})
        assert r.status_code == 200, r.text[:300]
        r = c.get("/api/versions/版本测试项目/1/shots/shot_01")
        assert r.json()["chosen"] == v1


class TestSnapshots:
    def _create(self, ver_env):
        _write_script(ver_env["ch"])
        r = ver_env["client"].post("/api/snapshots/版本测试项目",
                                   json={"chapter": 1, "name": "测试快照"})
        assert r.status_code == 200, r.text[:300]
        return r.json()["manifest"]["dir"]

    def test_list_empty(self, ver_env):
        r = ver_env["client"].get("/api/snapshots/版本测试项目")
        assert r.status_code == 200
        assert r.json() == {"snapshots": []}

    def test_create_success_and_list(self, ver_env):
        snap_dir = self._create(ver_env)
        assert (ver_env["proj"] / "snapshots" / snap_dir
                / "manifest.json").exists()
        r = ver_env["client"].get("/api/snapshots/版本测试项目")
        assert [x["dir"] for x in r.json()["snapshots"]] == [snap_dir]

    def test_create_missing_chapter_is_400(self, ver_env):
        r = ver_env["client"].post("/api/snapshots/版本测试项目",
                                   json={"chapter": 9})
        assert r.status_code == 400
        assert "目录不存在" in r.json()["detail"]

    def test_restore_missing_snapshot_is_409(self, ver_env):
        r = ver_env["client"].post(
            "/api/snapshots/版本测试项目/没有快照/restore", json={})
        assert r.status_code == 409
        assert r.json()["detail"]["blockers"][0]["code"] == "not_found"

    def test_restore_without_token_is_403(self, ver_env):
        snap_dir = self._create(ver_env)
        r = ver_env["client"].post(
            f"/api/snapshots/版本测试项目/{snap_dir}/restore",
            json={"confirm_token": "wrong"})
        assert r.status_code == 403

    def test_restore_success(self, ver_env):
        ch = ver_env["ch"]
        _write_script(ch, title="旧版")
        snap_dir = self._create(ver_env)
        _write_script(ch, title="被改坏的版本")
        tok = _token("snapshot.restore",
                     {"project": "版本测试项目", "dir": snap_dir})
        r = ver_env["client"].post(
            f"/api/snapshots/版本测试项目/{snap_dir}/restore",
            json={"chapter": 1, "confirm_token": tok})
        assert r.status_code == 200, r.text[:300]
        assert r.json()["ok"] is True
        assert json.loads((ch / "script.json").read_text(
            encoding="utf-8"))["title"] == "旧版"

    def test_restore_failure_is_400(self, ver_env, monkeypatch):
        snap_dir = self._create(ver_env)
        from manju.core.versioning import ProjectSnapshots

        monkeypatch.setattr(ProjectSnapshots, "restore",
                            lambda self, d, **k: (False, "还原写盘失败"))
        tok = _token("snapshot.restore",
                     {"project": "版本测试项目", "dir": snap_dir})
        r = ver_env["client"].post(
            f"/api/snapshots/版本测试项目/{snap_dir}/restore",
            json={"chapter": 1, "confirm_token": tok})
        assert r.status_code == 400
        assert r.json()["detail"] == "还原写盘失败"

    def test_delete_without_token_is_403(self, ver_env):
        snap_dir = self._create(ver_env)
        r = ver_env["client"].delete(
            f"/api/snapshots/版本测试项目/{snap_dir}",
            params={"confirm_token": "wrong"})
        assert r.status_code == 403

    def test_delete_missing_snapshot_is_400(self, ver_env):
        tok = _token("snapshot.delete",
                     {"project": "版本测试项目", "dir": "missing-dir"})
        r = ver_env["client"].delete(
            "/api/snapshots/版本测试项目/missing-dir",
            params={"confirm_token": tok})
        assert r.status_code == 400
        assert r.json()["detail"] == "快照不存在"

    def test_delete_success(self, ver_env):
        snap_dir = self._create(ver_env)
        tok = _token("snapshot.delete",
                     {"project": "版本测试项目", "dir": snap_dir})
        r = ver_env["client"].delete(
            f"/api/snapshots/版本测试项目/{snap_dir}",
            params={"confirm_token": tok})
        assert r.status_code == 200, r.text[:300]
        assert r.json()["ok"] is True
        assert not (ver_env["proj"] / "snapshots" / snap_dir).exists()
