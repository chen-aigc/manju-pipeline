# -*- coding: utf-8 -*-
"""离线单元测试：core.rollback_guard 回滚前判断。

覆盖 7 类判断条件（版本存在、内容一致、完整性、任务运行、磁盘空间、
覆盖风险、已还原）以及 block/wait/cancel/force/未知策略的分支。

为什么全部在 tmp_path 构造：真实版本目录在 projects/ 下，测试不能碰；
运行中任务用 monkeypatch 替换 _running_jobs/_running_desc，避免依赖
runtime 全局注册表的当前状态，保证确定性。
"""
import hashlib
import json
from types import SimpleNamespace

import pytest

from manju.core import rollback_guard as rg
from manju.core import rollback_policy
from manju.core.versioning import FileVersions, ShotVersions

# 保存真实函数引用：autouse fixture 会把模块属性替换成"无运行中任务"，
# 但这两条探测 runtime 的薄封装仍需被直接验证。
_REAL_RUNNING_JOBS = rg._running_jobs
_REAL_RUNNING_DESC = rg._running_desc

# 大于 integrity.MIN_IMAGE_BYTES（64）的合法图片字节
_IMG = b"\x89PNG\r\n\x1a\n" + b"0" * 100

# 任务运行中时各策略的期望结果：(policy, 期望 code, 是否阻断)
_RUNNING_POLICIES = [
    ("block", "job_running", True),
    ("wait", "will_wait", False),
    ("cancel", "will_cancel", False),
    ("force", "forcing", False),
    ("weird", "job_running", True),
]


@pytest.fixture(autouse=True)
def _no_running_jobs(monkeypatch):
    """默认认为没有任务在跑。

    为什么要这道兜底：runtime 是进程级单例，同进程跑的其它测试可能留下
    未清理的任务；需要模拟运行中任务的用例会在内部再次覆盖 _running_jobs。
    """
    monkeypatch.setattr(rg, "_running_jobs", lambda: [])


def _script_env(tmp_path, target_text, current_text=None):
    """构造剧本版本历史 + 当前剧本；target_text=None 表示版本文件缺失。"""
    ch = tmp_path / "chapter_001"
    hist = ch / "history" / "script"
    hist.mkdir(parents=True, exist_ok=True)
    if target_text is not None:
        (hist / "v001.json").write_text(target_text, encoding="utf-8")
    if current_text is not None:
        (ch / "script.json").write_text(current_text, encoding="utf-8")
    fv = SimpleNamespace(history_dir=hist, path=ch / "script.json")
    fv.get = lambda vid: {"id": "v001", "file": "v001.json"} if vid == "v001" else None
    return fv, ch


def _shot_env(tmp_path, versions, payloads=None, chosen=None, chosen_raises=False):
    """构造镜头变体目录；payloads 是 {文件名: 字节}，chosen 是当前选用版本。"""
    d = tmp_path / "variants" / "shot_01"
    d.mkdir(parents=True, exist_ok=True)
    for name, data in (payloads or {}).items():
        (d / name).write_bytes(data)
    sv = SimpleNamespace(_dir=d)
    sv.list = lambda shot_id: list(versions)
    sv._shot_dir = lambda shot_id: d
    if chosen_raises:
        def _chosen(shot_id):
            raise RuntimeError("chosen.json 坏了")

        sv.chosen = _chosen
    else:
        sv.chosen = lambda shot_id: chosen
    return sv, d


def _run_policy_cases(monkeypatch):
    """统一替换运行中任务的查询，避免读到真实注册表。"""
    monkeypatch.setattr(rg, "_running_jobs", lambda: ["job1", "job2"])
    monkeypatch.setattr(rg, "_running_desc", lambda: "2 个任务运行中")


# ================================================================ 工具与结果
class TestHelpers:
    def test_sha1_file_missing_and_content(self, tmp_path):
        assert rg._sha1_file(tmp_path / "nope.bin") == ""
        a = tmp_path / "a.bin"
        a.write_bytes(b"abc")
        assert rg._sha1_file(a) == hashlib.sha1(b"abc").hexdigest()

    def test_free_mb_normal_and_error(self, tmp_path, monkeypatch):
        assert rg._free_mb(tmp_path) > 0

        # 磁盘查询失败时给一个足够大的兜底值，避免误报空间不足
        def boom(_path):
            raise OSError("disk_usage 失败")

        monkeypatch.setattr(rg.shutil, "disk_usage", boom)
        assert rg._free_mb(tmp_path) == 999999

    def test_running_desc_reads_runtime_describe(self, monkeypatch):
        from manju.core import runtime as runtime_mod

        # 只替换 describe，验证 _running_desc 确实从 runtime 单例取描述文本
        monkeypatch.setattr(runtime_mod.runtime, "describe",
                            lambda: "1 个任务运行中：abc（出图 1/2）")
        assert _REAL_RUNNING_DESC() == "1 个任务运行中：abc（出图 1/2）"

    def test_running_jobs_reads_runtime_registry(self, monkeypatch):
        from manju.core import runtime as runtime_mod

        monkeypatch.setattr(runtime_mod.runtime, "running_jobs", lambda: ["j1", "j2"])
        assert _REAL_RUNNING_JOBS() == ["j1", "j2"]


class TestCheckResult:
    def test_block_warn_chain_and_to_dict(self):
        r = rg.CheckResult()
        assert r.ok is True
        assert r.block("c1", "阻断", k=1) is r
        assert r.warn("c2", "警告", k=2) is r
        assert r.ok is False
        d = r.to_dict()
        assert set(d) == {"ok", "blockers", "warnings", "info", "skip",
                          "skip_reason", "policy", "job_running"}
        assert d["ok"] is False
        assert d["blockers"] == [{"code": "c1", "msg": "阻断", "k": 1}]
        assert d["warnings"] == [{"code": "c2", "msg": "警告", "k": 2}]
        assert d["skip"] is False and d["policy"] == ""
        assert d["job_running"] is False


# ================================================================ 剧本回滚
class TestScriptRollback:
    def test_version_missing(self, tmp_path):
        fv, _ = _script_env(tmp_path, json.dumps({"shots": []}))
        r = rg.check_script_rollback(fv, "不存在", policy="block")
        assert r.ok is False and r.policy == "block"
        assert r.blockers[0]["code"] == "version_missing"
        assert "不存在" in r.blockers[0]["msg"]

    def test_file_missing(self, tmp_path):
        fv, _ = _script_env(tmp_path, None)
        r = rg.check_script_rollback(fv, "v001")
        assert r.blockers[0]["code"] == "file_missing"
        assert "v001.json" in r.blockers[0]["msg"]

    @pytest.mark.parametrize("target_text,code", [
        ("{not json", "invalid_json"),
        ("[]", "invalid_content"),
        ('{"title": "x"}', "no_shots"),
        ('{"shots": "不是数组"}', "no_shots"),
    ])
    def test_bad_target_content(self, tmp_path, target_text, code):
        fv, _ = _script_env(tmp_path, target_text)
        r = rg.check_script_rollback(fv, "v001")
        assert r.ok is False
        assert r.blockers[0]["code"] == code

    def test_read_failed_when_target_is_directory(self, tmp_path):
        # 目录存在但 read_text 会抛异常 → 走通用 read_failed 分支
        fv, ch = _script_env(tmp_path, None)
        (ch / "history" / "script" / "v001.json").mkdir()
        r = rg.check_script_rollback(fv, "v001")
        assert r.blockers[0]["code"] == "read_failed"

    def test_happy_path_info(self, tmp_path, monkeypatch):
        target = json.dumps({"title": "旧版", "shots": [{"id": "s1"}, {"id": "s2"}]},
                            ensure_ascii=False)
        fv, _ = _script_env(tmp_path, target, current_text=None)
        monkeypatch.setattr(rg, "_running_jobs", lambda: [])
        r = rg.check_script_rollback(fv, "v001")
        assert r.ok is True and r.skip is False
        assert r.info["target_shots"] == 2
        assert r.info["target_title"] == "旧版"
        assert r.blockers == [] and r.warnings == []

    def test_title_missing_defaults_empty(self, tmp_path, monkeypatch):
        fv, _ = _script_env(tmp_path, json.dumps({"shots": []}))
        monkeypatch.setattr(rg, "_running_jobs", lambda: [])
        r = rg.check_script_rollback(fv, "v001")
        assert r.ok is True
        assert r.info["target_title"] == ""

    def test_identical_current_skips(self, tmp_path, monkeypatch):
        target = json.dumps({"title": "旧版", "shots": [{"id": "s1"}]}, ensure_ascii=False)
        fv, _ = _script_env(tmp_path, target, current_text=target)
        monkeypatch.setattr(rg, "_running_jobs", lambda: [])
        r = rg.check_script_rollback(fv, "v001")
        assert r.ok is True and r.skip is True
        assert "无需回滚" in r.skip_reason
        assert r.warnings == []

    def test_diff_counts_and_warns(self, tmp_path, monkeypatch):
        target = json.dumps({"title": "旧版", "shots": [{"id": "s1"}]}, ensure_ascii=False)
        current = json.dumps({"title": "新版", "shots": [{"id": "s1"}, {"id": "s2"}]},
                             ensure_ascii=False)
        fv, _ = _script_env(tmp_path, target, current_text=current)
        monkeypatch.setattr(rg, "_running_jobs", lambda: [])
        r = rg.check_script_rollback(fv, "v001")
        assert r.ok is True and r.skip is False
        assert r.info["current_shots"] == 2
        assert r.info["diff_shots"] == 1          # s2 只存在于当前版本
        warn = next(w for w in r.warnings if w["code"] == "content_differs")
        assert warn["count"] == 1

    def test_current_unreadable_warns(self, tmp_path, monkeypatch):
        target = json.dumps({"shots": [{"id": "s1"}]})
        fv, _ = _script_env(tmp_path, target, current_text="{坏 json")
        monkeypatch.setattr(rg, "_running_jobs", lambda: [])
        r = rg.check_script_rollback(fv, "v001")
        assert r.ok is True
        assert [w["code"] for w in r.warnings] == ["current_unreadable"]

    def test_low_disk_warning(self, tmp_path, monkeypatch):
        target = json.dumps({"shots": [{"id": "s1"}]})
        current = json.dumps({"shots": [{"id": "s2"}]})
        fv, _ = _script_env(tmp_path, target, current_text=current)
        monkeypatch.setattr(rg, "_running_jobs", lambda: [])
        monkeypatch.setattr(rg, "_free_mb", lambda _p: 0.0)
        r = rg.check_script_rollback(fv, "v001")
        low = [w for w in r.warnings if w["code"] == "low_disk"]
        assert len(low) == 1
        assert low[0]["free_mb"] == 0.0
        assert low[0]["need_mb"] >= 0

    def test_missing_current_uses_dot_for_disk_check(self, tmp_path, monkeypatch):
        fv, _ = _script_env(tmp_path, json.dumps({"shots": []}))
        # 当前文件所在目录也不存在时，退化为检查当前工作目录
        fv.path = tmp_path / "ghost" / "script.json"
        monkeypatch.setattr(rg, "_running_jobs", lambda: [])
        seen = []
        monkeypatch.setattr(rg, "_free_mb", lambda p: seen.append(p) or 999999)
        r = rg.check_script_rollback(fv, "v001")
        assert r.ok is True
        assert seen == ["."]

    @pytest.mark.parametrize("policy,code,blocked", _RUNNING_POLICIES)
    def test_running_jobs_policies(self, tmp_path, monkeypatch, policy, code, blocked):
        target = json.dumps({"shots": [{"id": "s1"}]})
        current = json.dumps({"shots": [{"id": "s2"}]})
        fv, _ = _script_env(tmp_path, target, current_text=current)
        _run_policy_cases(monkeypatch)
        r = rg.check_script_rollback(fv, "v001", policy=policy)
        assert r.job_running is True
        assert r.info["running_jobs"] == ["job1", "job2"]
        assert r.info["running_desc"] == "2 个任务运行中"
        if blocked:
            assert r.ok is False
            assert r.blockers[0]["code"] == "job_running"
            if policy == "block":
                assert r.blockers[0]["hint"]
            else:
                assert "未知策略" in r.blockers[0]["msg"]
        else:
            assert r.ok is True
            assert r.warnings[0]["code"] == code
            assert r.warnings[0]["count"] == 2
            assert "content_differs" in [w["code"] for w in r.warnings]


# ================================================================ 镜头变体还原
class TestShotRestore:
    def test_version_missing(self, tmp_path):
        sv, _ = _shot_env(tmp_path, [{"version": "v002", "file": "v002.png"}])
        r = rg.check_shot_restore(sv, "shot_01", "v001")
        assert r.ok is False and r.blockers[0]["code"] == "version_missing"

    def test_file_missing(self, tmp_path):
        sv, _ = _shot_env(tmp_path, [{"version": "v001", "file": "v001.png"}])
        r = rg.check_shot_restore(sv, "shot_01", "v001")
        assert r.blockers[0]["code"] == "file_missing"

    def test_image_too_small(self, tmp_path):
        sv, _ = _shot_env(tmp_path, [{"version": "v001", "file": "v001.png"}],
                          {"v001.png": b"x" * 10})
        r = rg.check_shot_restore(sv, "shot_01", "v001")
        assert r.ok is False and r.blockers[0]["code"] == "too_small"
        assert "64" in r.blockers[0]["msg"]

    def test_video_uses_larger_minimum(self, tmp_path):
        sv, _ = _shot_env(tmp_path, [{"version": "v001", "file": "v001.mp4"}],
                          {"v001.mp4": b"v" * 100})
        r = rg.check_shot_restore(sv, "shot_01", "v001")
        assert r.blockers[0]["code"] == "too_small"
        assert "4096" in r.blockers[0]["msg"]

    def test_success_fills_info(self, tmp_path):
        sv, _ = _shot_env(
            tmp_path,
            [{"version": "v001", "file": "v001.png", "seed": 42, "ts": "2026-01-01T00:00:00"}],
            {"v001.png": _IMG}, chosen="v000")
        r = rg.check_shot_restore(sv, "shot_01", "v001")
        assert r.ok is True and r.skip is False
        assert r.info["target_size"] == len(_IMG)
        assert r.info["target_seed"] == 42
        assert r.info["target_ts"] == "2026-01-01T00:00:00"
        assert r.info["current_chosen"] == "v000"

    def test_success_defaults_for_missing_meta(self, tmp_path):
        sv, _ = _shot_env(tmp_path, [{"version": "v001", "file": "v001.png"}],
                          {"v001.png": _IMG})
        r = rg.check_shot_restore(sv, "shot_01", "v001")
        assert r.ok is True
        assert r.info["target_seed"] is None
        assert r.info["target_ts"] == ""
        assert r.info["current_chosen"] is None

    @pytest.mark.parametrize("policy,code,blocked", _RUNNING_POLICIES)
    def test_running_jobs_policies(self, tmp_path, monkeypatch, policy, code, blocked):
        sv, _ = _shot_env(tmp_path, [{"version": "v001", "file": "v001.png"}],
                          {"v001.png": _IMG})
        _run_policy_cases(monkeypatch)
        r = rg.check_shot_restore(sv, "shot_01", "v001", policy=policy)
        assert r.job_running is True
        if blocked:
            assert r.ok is False
            assert r.blockers[0]["code"] == "job_running"
        else:
            assert r.ok is True
            assert r.warnings[0]["code"] == code

    def test_target_same_hash_skips(self, tmp_path):
        target = tmp_path / "shot_01.png"
        target.write_bytes(_IMG)
        sv, _ = _shot_env(tmp_path, [{"version": "v001", "file": "v001.png"}],
                          {"v001.png": _IMG}, chosen="v000")
        r = rg.check_shot_restore(sv, "shot_01", "v001", target_path=target)
        assert r.ok is True and r.skip is True
        assert "就是这个版本" in r.skip_reason

    def test_target_differs_records_sizes(self, tmp_path):
        target = tmp_path / "shot_01.png"
        target.write_bytes(b"z" * 100)
        sv, _ = _shot_env(tmp_path, [{"version": "v001", "file": "v001.png"}],
                          {"v001.png": _IMG}, chosen="v000")
        r = rg.check_shot_restore(sv, "shot_01", "v001", target_path=target)
        assert r.ok is True and r.skip is False
        assert r.info["current_size"] == 100
        assert r.info["size_delta"] == len(_IMG) - 100

    def test_target_missing_is_ignored(self, tmp_path):
        sv, _ = _shot_env(tmp_path, [{"version": "v001", "file": "v001.png"}],
                          {"v001.png": _IMG})
        r = rg.check_shot_restore(sv, "shot_01", "v001",
                                  target_path=tmp_path / "ghost.png")
        assert r.ok is True and r.skip is False
        assert "current_size" not in r.info

    def test_compare_failure_is_swallowed(self, tmp_path, monkeypatch):
        # 读哈希失败时不能阻断还原，只是不提供 current_size
        target = tmp_path / "shot_01.png"
        target.write_bytes(b"z" * 100)
        sv, _ = _shot_env(tmp_path, [{"version": "v001", "file": "v001.png"}],
                          {"v001.png": _IMG})
        monkeypatch.setattr(rg, "_sha1_file",
                            lambda _p: (_ for _ in ()).throw(OSError("hash boom")))
        r = rg.check_shot_restore(sv, "shot_01", "v001", target_path=target)
        assert r.ok is True
        assert "current_size" not in r.info

    def test_chosen_same_skips(self, tmp_path):
        sv, _ = _shot_env(tmp_path, [{"version": "v001", "file": "v001.png"}],
                          {"v001.png": _IMG}, chosen="v001")
        r = rg.check_shot_restore(sv, "shot_01", "v001")
        assert r.ok is True and r.skip is True
        assert "当前选用" in r.skip_reason

    def test_chosen_read_error_is_swallowed(self, tmp_path):
        sv, _ = _shot_env(tmp_path, [{"version": "v001", "file": "v001.png"}],
                          {"v001.png": _IMG}, chosen_raises=True)
        r = rg.check_shot_restore(sv, "shot_01", "v001")
        assert r.ok is True and r.skip is False
        assert "current_chosen" not in r.info

    def test_stat_failure_blocks(self, tmp_path, monkeypatch):
        # pathlib 的 exists() 内部也调用 stat()，直接 patch Path.stat 会连
        # exists 一起打断，走不到 stat_failed；这里用假路径让 exists 为真、
        # stat 单独抛错，精确覆盖「文件能看见但读不到元信息」的异常分支。
        class _BoomPath:
            suffix = ".png"

            def exists(self):
                return True

            def stat(self):
                raise OSError("stat boom")

        class _FakeDir:
            def __truediv__(self, _name):
                return _BoomPath()

        sv, _ = _shot_env(tmp_path, [{"version": "v001", "file": "v001.png"}])
        sv._shot_dir = lambda shot_id: _FakeDir()
        r = rg.check_shot_restore(sv, "shot_01", "v001")
        assert r.ok is False and r.blockers[0]["code"] == "stat_failed"


# ================================================================ 回收站还原
class TestTrashRestore:
    def test_not_found(self):
        for bad in (None, {}):
            r = rg.check_trash_restore(bad)
            assert r.ok is False
            assert r.blockers[0]["code"] == "not_found"

    def test_already_restored_with_timestamp(self):
        r = rg.check_trash_restore({"restored": True, "restored_at": "2026-01-01T12:00:00"})
        assert r.ok is False
        assert r.blockers[0]["code"] == "already_restored"
        assert "2026-01-01T12:00:00" in r.blockers[0]["msg"]

    def test_already_restored_without_timestamp(self):
        r = rg.check_trash_restore({"restored": True})
        assert r.blockers[0]["code"] == "already_restored"
        assert "?" in r.blockers[0]["msg"]

    def test_no_items(self):
        for item in ({"items": []}, {"items": None}):
            r = rg.check_trash_restore(item)
            assert r.blockers[0]["code"] == "no_items"

    def test_ok_without_original_path(self, tmp_path):
        missing = tmp_path / "gone.txt"
        r = rg.check_trash_restore({"items": [
            {"name": "a.txt", "orig": str(missing)},
            {"name": "b.txt"},
            {"name": "", "orig": str(tmp_path / "also-gone.txt")},
        ]})
        assert r.ok is True and r.warnings == []
        assert r.info["total"] == 3
        assert r.info["items"] == ["a.txt", "b.txt", ""]
        assert r.info["occupied"] == []

    def test_occupied_original_warns(self, tmp_path):
        occupied = tmp_path / "a.txt"
        occupied.write_text("新文件占位", encoding="utf-8")
        r = rg.check_trash_restore({"items": [
            {"name": "a.txt", "orig": str(occupied)},
            {"name": "b.txt", "orig": str(tmp_path / "b.txt")},
        ]})
        assert r.ok is True
        warn = r.warnings[0]
        assert warn["code"] == "target_occupied" and warn["count"] == 1
        assert r.info["occupied"][0]["name"] == "a.txt"
        assert "时间戳后缀" in r.info["occupied"][0]["note"]


# ================================================================ 快照还原
class TestSnapshotRestore:
    def test_not_found(self):
        r = rg.check_snapshot_restore(None, None)
        assert r.ok is False and r.blockers[0]["code"] == "not_found"

    def test_no_files(self, tmp_path):
        # 空字典本身被当作「快照不存在」；有字典但 files 为空才是 no_files
        r = rg.check_snapshot_restore({}, tmp_path)
        assert r.blockers[0]["code"] == "not_found"
        for manifest in ({"files": []}, {"files": None}):
            r = rg.check_snapshot_restore(manifest, tmp_path)
            assert r.blockers[0]["code"] == "no_files"

    @pytest.mark.parametrize("policy,code,blocked", _RUNNING_POLICIES)
    def test_running_jobs_policies(self, tmp_path, monkeypatch, policy, code, blocked):
        ch = tmp_path / "chapter_001"
        ch.mkdir()
        _run_policy_cases(monkeypatch)
        r = rg.check_snapshot_restore({"files": ["script.json"]}, ch, policy=policy)
        assert r.job_running is True
        if blocked:
            assert r.ok is False and r.blockers[0]["code"] == "job_running"
        else:
            assert r.ok is True and r.warnings[0]["code"] == code

    def test_overwrite_warning_skips_index_files(self, tmp_path):
        ch = tmp_path / "chapter_001"
        ch.mkdir()
        for name in ("script.json", "cost.json", "images.json", "config.json",
                     "manifest.json"):
            (ch / name).write_text("{}", encoding="utf-8")
        manifest = {
            "files": ["script.json", "cost.json", "images.json", "config.json",
                      "manifest.json", "not_there.json"],
            "image_count": 3,
            "ts": "2026-01-02T03:04:05",
        }
        r = rg.check_snapshot_restore(manifest, ch)
        assert r.ok is True
        assert r.info["total_files"] == 6
        assert r.info["images"] == 3
        assert r.info["created"] == "2026-01-02T03:04:05"
        # 三个索引文件由还原逻辑单独处理，不算覆盖风险
        assert r.info["will_overwrite"] == ["script.json", "cost.json"]
        warn = r.warnings[0]
        assert warn["code"] == "will_overwrite" and warn["count"] == 2
        assert warn["files"] == ["script.json", "cost.json"]

    def test_no_overwrite_when_chapter_missing(self, tmp_path):
        r = rg.check_snapshot_restore(
            {"files": ["script.json"]}, tmp_path / "not_created", policy="block")
        assert r.ok is True and r.warnings == []
        assert r.info["will_overwrite"] == []

    def test_no_overwrite_when_chapter_is_none(self):
        r = rg.check_snapshot_restore({"files": ["script.json"]}, None)
        assert r.ok is True and r.warnings == []
        assert r.info["total_files"] == 1
        assert r.info["images"] == 0 and r.info["created"] == ""


# ================================================================ 统一入口
class TestRollbackGuard:
    def test_policy_explicit_wins(self, monkeypatch):
        def boom(op=""):
            raise AssertionError("显式策略不该再读全局配置")

        monkeypatch.setattr(rollback_policy.policy, "get", boom)
        assert rg.RollbackGuard._policy("script", explicit="force") == "force"

    def test_policy_reads_global_manager(self, monkeypatch):
        monkeypatch.setattr(rollback_policy.policy, "get", lambda op="": "wait")
        assert rg.RollbackGuard._policy("shot") == "wait"

    def test_policy_falls_back_to_block_on_error(self, monkeypatch):
        def boom(op=""):
            raise RuntimeError("策略文件坏了")

        monkeypatch.setattr(rollback_policy.policy, "get", boom)
        assert rg.RollbackGuard._policy("snapshot") == "block"

    def test_script_through_guard(self, tmp_path, monkeypatch):
        ch = tmp_path / "chapter_001"
        ch.mkdir()
        path = ch / "script.json"
        path.write_text(json.dumps({"title": "旧", "shots": [{"id": "s1"}]},
                                   ensure_ascii=False), encoding="utf-8")
        vid = FileVersions(path).archive("v1")["id"]
        path.write_text(json.dumps({"title": "新", "shots": [{"id": "s1"}, {"id": "s2"}]},
                                   ensure_ascii=False), encoding="utf-8")
        monkeypatch.setattr(rg, "_running_jobs", lambda: [])
        r = rg.RollbackGuard.script(ch, vid, policy="force")
        assert r.ok is True and r.policy == "force"
        assert r.info["target_shots"] == 1 and r.info["diff_shots"] == 1
        assert any(w["code"] == "content_differs" for w in r.warnings)

    def test_script_uses_global_policy_when_running(self, tmp_path, monkeypatch):
        ch = tmp_path / "chapter_001"
        ch.mkdir()
        path = ch / "script.json"
        path.write_text(json.dumps({"shots": [{"id": "s1"}]}), encoding="utf-8")
        vid = FileVersions(path).archive("v1")["id"]
        path.write_text(json.dumps({"shots": [{"id": "s9"}]}), encoding="utf-8")
        _run_policy_cases(monkeypatch)
        monkeypatch.setattr(rollback_policy.policy, "get", lambda op="": "wait")
        r = rg.RollbackGuard.script(ch, vid)
        assert r.policy == "wait" and r.job_running is True
        assert any(w["code"] == "will_wait" for w in r.warnings)

    def test_shot_through_guard_image_and_same_content(self, tmp_path, monkeypatch):
        ch = tmp_path / "chapter_001"
        target = ch / "images" / "shot_01.png"
        target.parent.mkdir(parents=True)
        target.write_bytes(_IMG)
        meta = ShotVersions(ch, kind="image").add("shot_01", target, seed=7)
        monkeypatch.setattr(rg, "_running_jobs", lambda: [])

        r = rg.RollbackGuard.shot(ch, "shot_01", meta["version"], policy="force")
        assert r.ok is True and r.info["target_seed"] == 7
        assert r.skip is True                 # 当前素材与版本文件字节相同

        target.write_bytes(b"z" * 100)
        r2 = rg.RollbackGuard.shot(ch, "shot_01", meta["version"], policy="force")
        assert r2.ok is True and r2.skip is False
        assert r2.info["current_size"] == 100

    def test_shot_through_guard_without_shot_number(self, tmp_path, monkeypatch):
        ch = tmp_path / "chapter_001"
        src = tmp_path / "src.png"
        src.write_bytes(_IMG)
        meta = ShotVersions(ch).add("hero", src, seed=1)
        monkeypatch.setattr(rg, "_running_jobs", lambda: [])
        # shot id 里没有数字 → 找不到正式文件，只能按版本本身判断
        r = rg.RollbackGuard.shot(ch, "hero", meta["version"], policy="force")
        assert r.ok is True and r.skip is False
        assert "current_size" not in r.info
        assert r.info["target_size"] == len(_IMG)

    def test_shot_through_guard_video(self, tmp_path, monkeypatch):
        ch = tmp_path / "chapter_001"
        src = tmp_path / "src.mp4"
        src.write_bytes(b"v" * 5000)
        meta = ShotVersions(ch, kind="video").add("shot_02", src)
        monkeypatch.setattr(rg, "_running_jobs", lambda: [])
        r = rg.RollbackGuard.shot(ch, "shot_02", meta["version"],
                                  kind="video", policy="force")
        assert r.ok is True and r.skip is False
        assert r.info["target_size"] == 5000
        # 正式视频文件还没生成，不应出现 current_size
        assert "current_size" not in r.info

    def test_trash_through_guard(self, tmp_path):
        r = rg.guard.trash({})
        assert r.ok is False and r.blockers[0]["code"] == "not_found"
        occupied = tmp_path / "a.txt"
        occupied.write_text("x", encoding="utf-8")
        r2 = rg.guard.trash({"items": [{"name": "a.txt", "orig": str(occupied)}]})
        assert r2.ok is True and r2.warnings[0]["code"] == "target_occupied"

    def test_snapshot_through_guard(self, tmp_path, monkeypatch):
        ch = tmp_path / "chapter_001"
        ch.mkdir()
        manifest = {"files": ["script.json"], "image_count": 2, "ts": "2026-01-01"}
        r = rg.guard.snapshot(manifest, ch, policy="force")
        assert r.ok is True and r.policy == "force"
        assert r.info["images"] == 2

        _run_policy_cases(monkeypatch)
        monkeypatch.setattr(rollback_policy.policy, "get", lambda op="": "cancel")
        r2 = rg.guard.snapshot(manifest, ch)
        assert r2.policy == "cancel" and r2.job_running is True
        assert any(w["code"] == "will_cancel" for w in r2.warnings)
