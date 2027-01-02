# -*- coding: utf-8 -*-
"""缓存与资源管理（core/resources.py）单元测试。

全部在 tmp_path 构造项目目录树；文件年龄用 os.utime 改 mtime；
`_remove` 默认禁回收站走真实删除或 mock。
"""
import os
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from manju import config
from manju.core import resources
from manju.core import trash as trash_mod


def _set_age(path, days):
    t = time.time() - days * 86400
    os.utime(path, (t, t))


def _touch(path, size=10, age_days=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    if age_days is not None:
        _set_age(path, age_days)
    return path


class TestModels:
    def test_policy_defaults(self):
        p = resources.CleanupPolicy()
        assert p.remove_tmp is True
        assert (p.log_keep_days, p.frames_keep_days) == (14, 7)
        assert (p.script_versions_keep, p.shot_variants_keep, p.snapshots_keep) == (10, 5, 10)
        assert (p.quota_project_mb, p.quota_total_mb) == (2048, 8192)

    def test_scan_entry_and_report(self):
        e1 = resources.ScanEntry(kind="tmp", path="a", size=3 * 1024 * 1024, safe="safe")
        e2 = resources.ScanEntry(kind="tmp", path="b", size=1 * 1024 * 1024, safe="safe")
        e3 = resources.ScanEntry(kind="snapshot", path="c", size=2 * 1024 * 1024, safe="aggressive")
        rep = resources.ScanReport(entries=[e1, e2, e3], dirs=[{"name": "A"}])
        assert rep.total() == 6 * 1024 * 1024
        assert rep.by_kind() == {"tmp": 4 * 1024 * 1024, "snapshot": 2 * 1024 * 1024}
        assert rep.by_safety() == {"safe": 4 * 1024 * 1024, "aggressive": 2 * 1024 * 1024}
        d = rep.to_dict()
        assert [x["path"] for x in d["entries"]] == ["a", "c", "b"]      # 按大小降序
        assert d["total_size"] == 6 * 1024 * 1024 and d["total_mb"] == 6.0
        assert d["by_kind"] == {"tmp": 4.0, "snapshot": 2.0}
        assert d["by_safety"] == {"safe": 4.0, "aggressive": 2.0}
        assert d["dirs"] == [{"name": "A"}]
        assert d["entries"][0]["size_mb"] == 3.0
        assert resources.ScanReport().to_dict()["total_size"] == 0


class TestHelpers:
    def test_size(self, tmp_path):
        assert resources._size(tmp_path / "nope") == 0
        f = tmp_path / "a.bin"
        f.write_bytes(b"x" * 123)
        assert resources._size(f) == 123
        d = tmp_path / "d"
        (d / "sub").mkdir(parents=True)
        (d / "sub" / "b.bin").write_bytes(b"y" * 7)
        assert resources._size(d) == 7
        assert resources.size_of is resources._size

    def test_mtime_and_age(self, tmp_path):
        assert resources._mtime(tmp_path / "nope") == 0
        f = tmp_path / "f"
        f.write_bytes(b"x")
        _set_age(f, 2)
        assert resources._age_days(f) == pytest.approx(2.0, abs=0.05)

    def test_remove_missing_and_real(self, tmp_path):
        assert resources._remove(tmp_path / "nope", use_trash=False) == (False, "路径不存在")
        f = tmp_path / "f.txt"
        f.write_bytes(b"x")
        ok, msg = resources._remove(f, use_trash=False)
        assert ok is True and msg == "已删除" and not f.exists()
        d = tmp_path / "dd"
        d.mkdir()
        (d / "x").write_bytes(b"x")
        ok, msg = resources._remove(d, use_trash=False)
        assert ok is True and not d.exists()

    def test_remove_trash_paths(self, tmp_path, monkeypatch):
        f = tmp_path / "f.txt"
        f.write_bytes(b"x")
        monkeypatch.setattr(config, "TRASH_ENABLED", True, raising=False)
        called = []

        def move(paths, op="", user=""):
            called.append((list(paths), op, user))
            return "tid123"

        monkeypatch.setattr(trash_mod, "trash", SimpleNamespace(move=move))
        ok, msg = resources._remove(f, use_trash=True, op="op.x", user="u")
        assert ok is True and "已移入回收站（tid123）" in msg
        assert called[0][1:] == ("op.x", "u") and f.exists()   # move 是假的，文件还在

        # trash.move 返回 None → 走兜底真删
        monkeypatch.setattr(trash_mod, "trash", SimpleNamespace(move=lambda *a, **k: None))
        ok, msg = resources._remove(f, use_trash=True)
        assert ok is True and msg == "已删除" and not f.exists()

    def test_remove_trash_disabled_and_exception(self, tmp_path, monkeypatch):
        f = tmp_path / "f1.txt"
        f.write_bytes(b"x")
        monkeypatch.setattr(config, "TRASH_ENABLED", False, raising=False)
        ok, msg = resources._remove(f, use_trash=True)
        assert ok is True and msg == "已删除" and not f.exists()

        f2 = tmp_path / "f2.txt"
        f2.write_bytes(b"x")
        monkeypatch.setattr(config, "TRASH_ENABLED", True, raising=False)

        def boom(*a, **k):
            raise RuntimeError("回收站炸了")

        monkeypatch.setattr(trash_mod, "trash", SimpleNamespace(move=boom))
        ok, msg = resources._remove(f2, use_trash=True)
        assert ok is True and msg == "已删除" and not f2.exists()

    def test_remove_failure_returns_error(self, tmp_path, monkeypatch):
        f = tmp_path / "f.txt"
        f.write_bytes(b"x")
        monkeypatch.setattr(Path, "unlink", lambda self, *a, **k: (_ for _ in ()).throw(OSError("被占用")))
        ok, msg = resources._remove(f, use_trash=False)
        assert ok is False and "被占用" in msg


class TestScan:
    def _build(self, tmp_path, monkeypatch):
        root = tmp_path / "root"
        projects = root / "projects"
        projects.mkdir(parents=True)

        # 临时文件
        _touch(projects / "剧A" / "a.tmp", 100)
        _touch(projects / "剧A" / "sub" / "b.part", 200)
        _touch(projects / "剧A" / "c.new", 300)
        _touch(projects / "剧A" / "keep.txt", 400)

        # 日志：旧 / 新
        _touch(projects / "剧A" / "chapter_001" / "logs" / "old.jsonl", 50, age_days=20)
        _touch(projects / "剧A" / "chapter_001" / "logs" / "new.jsonl", 60, age_days=0)

        # 抽帧目录
        old_frames = root / "_抽帧旧"
        (old_frames).mkdir()
        _touch(old_frames / "f1.png", 70)
        _set_age(old_frames, 10)
        new_frames = root / "_抽帧新"
        (new_frames).mkdir()
        _touch(new_frames / "f1.png", 80)

        # 剧本版本：5 个 json + 一个 meta
        sdir = projects / "剧A" / "chapter_001" / "history" / "script"
        names = ["ch1_2027010%d.json" % i for i in range(1, 6)]
        for n in names:
            _touch(sdir / n, 10)
        _touch(sdir / (names[0] + ".meta.json"), 5)      # 最旧版本的元数据
        _touch(sdir / (names[4] + ".meta.json"), 5)      # 最新版本的元数据（保留）

        # 镜头变体：6 个图 + chosen=v1 + meta
        vdir = projects / "剧A" / "chapter_001" / "images" / "variants" / "01"
        for n in ("v2.png", "v3.png", "v4.png", "v5.png", "v6.png", "v1_keep.png"):
            _touch(vdir / n, 10)
        _touch(vdir / "v4.meta.json", 5)
        _touch(vdir / "chosen.json", 5)
        (vdir / "chosen.json").write_text('{"chosen": "v1"}', encoding="utf-8")
        _touch(vdir / "note.txt", 5)                     # 非媒体文件不参与

        # 快照 s1..s4
        snap = projects / "剧A" / "snapshots"
        for n in ("s1", "s2", "s3", "s4"):
            (snap / n).mkdir(parents=True)
            (snap / n / "f.bin").write_bytes(b"x" * 10)

        # 实验目录：老 / 新 / 空
        exp_old = root / "_old_exp"
        exp_old.mkdir()
        _touch(exp_old / "x.bin", 10)
        _set_age(exp_old, 40)
        exp_new = root / "_new_exp"
        exp_new.mkdir()
        (exp_new / "y.bin").write_bytes(b"x" * 10)
        (root / "_empty_exp").mkdir()

        # 测试项目：陈旧 / 新鲜
        (projects / "TestA").mkdir()
        _touch(projects / "TestA" / "f", 10)
        _set_age(projects / "TestA", 9)
        (projects / "TestB").mkdir()

        # 大项目：用假 _size 让它看起来 400MB
        _touch(projects / "大项目" / "f.bin", 10)

        orig_size = resources._size

        def fake_size(path):
            if Path(path).name == "大项目":
                return 400 * 1024 * 1024
            return orig_size(path)

        monkeypatch.setattr(resources, "_size", fake_size)

        mgr = resources.ResourceManager(projects_dir=projects, root_dir=root)
        mgr.set_policy(log_keep_days=14, frames_keep_days=7, script_versions_keep=2,
                       shot_variants_keep=2, snapshots_keep=2, experiments_archive_days=30,
                       stale_project_days=7)
        return mgr, root, projects

    def test_scan_all_kinds(self, tmp_path, monkeypatch):
        mgr, root, projects = self._build(tmp_path, monkeypatch)
        rep = mgr.scan()

        kinds = {}
        for e in rep.entries:
            kinds.setdefault(e.kind, []).append(Path(e.path).name)
        assert sorted(kinds["tmp"]) == ["a.tmp", "b.part", "c.new"]
        assert kinds["log"] == ["old.jsonl"]
        assert kinds["frames"] == ["_抽帧旧"]
        # 剧本版本：保留最新 2 个（20270105/20270104），旧 3 个 + 最旧元数据
        assert sorted(kinds["script_version"]) == ["ch1_20270101.json", "ch1_20270101.json.meta.json",
                                                    "ch1_20270102.json", "ch1_20270103.json"]
        # 镜头变体：保留 v6/v5；v4/v3/v2 待清，v1_keep 受保护；v4 元数据一并列出
        assert sorted(kinds["shot_variant"]) == ["v2.png", "v3.png", "v4.meta.json", "v4.png"]
        assert sorted(kinds["snapshot"]) == ["s1", "s2"]
        assert kinds["experiment"] == ["_old_exp"]
        assert kinds["empty_dir"] == ["_empty_exp"]
        assert kinds["stale_project"] == ["TestA"]
        assert kinds["large_project"] == ["大项目"]
        # 安全检查：选用的 v1_keep 不在 entries 里
        paths = [Path(e.path).name for e in rep.entries]
        assert "v1_keep.png" not in paths and "new.jsonl" not in paths and "keep.txt" not in paths
        # 安全级别
        safe_of = {Path(e.path).name: e.safe for e in rep.entries}
        assert safe_of["a.tmp"] == "safe" and safe_of["_empty_exp"] == "safe"
        assert safe_of["v2.png"] == "aggressive" and safe_of["s1"] == "aggressive"
        assert safe_of["old.jsonl"] == "normal"
        # 目录统计：按大小降序；包含各个项目目录
        names = [d["name"] for d in rep.dirs]
        assert "剧A" in names and "TestA" in names
        sizes = [d["size_mb"] for d in rep.dirs]
        assert sizes == sorted(sizes, reverse=True)

    def test_scan_extra_dirs_and_policy_switches(self, tmp_path, monkeypatch):
        mgr, root, projects = self._build(tmp_path, monkeypatch)
        ext = tmp_path / "comfy_models"
        (ext / "m").mkdir(parents=True)
        (ext / "m" / "w.bin").write_bytes(b"x" * 1024 * 1024)
        rep = mgr.scan(extra_dirs=[("ComfyUI", ext), ("不存在", tmp_path / "nope")])
        ext_dirs = [d for d in rep.dirs if d.get("external")]
        assert len(ext_dirs) == 1 and ext_dirs[0]["name"] == "[外部] ComfyUI" and ext_dirs[0]["size_mb"] == 1.0
        assert ext_dirs[0]["path"] == str(ext)

        mgr.set_policy(remove_tmp=False, log_keep_days=0, frames_keep_days=0, experiments_archive_days=0)
        rep2 = mgr.scan()
        kinds2 = {e.kind for e in rep2.entries}
        assert "tmp" not in kinds2 and "log" not in kinds2 and "frames" not in kinds2 and "experiment" not in kinds2
        assert "empty_dir" in kinds2 and "stale_project" in kinds2

        mgr2 = resources.ResourceManager(projects_dir=None)
        assert mgr2.scan().entries == [] and mgr2.scan().dirs == []

    def test_scan_corrupt_chosen_and_empty_projects(self, tmp_path):
        root = tmp_path / "root"
        projects = root / "projects"
        vdir = projects / "剧A" / "chapter_001" / "images" / "variants" / "01"
        vdir.mkdir(parents=True)
        for n in ("v1.png", "v2.png", "v3.png"):
            (vdir / n).write_bytes(b"x")
        (vdir / "chosen.json").write_text("{bad", encoding="utf-8")
        mgr = resources.ResourceManager(projects_dir=projects, root_dir=root)
        mgr.set_policy(shot_variants_keep=1, snapshots_keep=1, log_keep_days=0, frames_keep_days=0)
        rep = mgr.scan()
        names = sorted(Path(e.path).name for e in rep.entries if e.kind == "shot_variant")
        assert names == ["v1.png", "v2.png"]     # chosen.json 坏掉时退化为只按数量保留


class TestCleanupAndQuota:
    def _mgr(self, tmp_path):
        root = tmp_path / "root"
        projects = root / "projects"
        projects.mkdir(parents=True)
        _touch(projects / "剧A" / "a.tmp", 1024)
        _touch(projects / "剧A" / "logs" / "old.jsonl", 2048, age_days=30)
        snap = projects / "剧A" / "snapshots"
        for n in ("s1", "s2"):
            snap.mkdir(parents=True, exist_ok=True)
            (snap / n).mkdir(exist_ok=True)
            (snap / n / "f.bin").write_bytes(b"x" * 512)
        mgr = resources.ResourceManager(projects_dir=projects, root_dir=root)
        mgr.set_policy(log_keep_days=14, snapshots_keep=1, frames_keep_days=0, experiments_archive_days=0)
        return mgr, root, projects

    def test_cleanup_dry_run_and_filters(self, tmp_path, monkeypatch):
        mgr, root, projects = self._mgr(tmp_path)
        monkeypatch.setattr(trash_mod, "trash", SimpleNamespace(move=lambda *a, **k: None))
        monkeypatch.setattr(config, "TRASH_ENABLED", False, raising=False)

        dry = mgr.cleanup(dry_run=True, max_safety="safe")
        kinds = {r["kind"] for r in dry["removed"]}
        assert kinds == {"tmp"} and dry["dry_run"] is True and dry["failed"] == []
        assert (projects / "剧A" / "a.tmp").exists()

        dry2 = mgr.cleanup(dry_run=True, max_safety="normal", kinds=["snapshot"])
        assert dry2["removed"] == []

        dry3 = mgr.cleanup(dry_run=True, max_safety="aggressive", kinds=["snapshot"])
        assert [r["kind"] for r in dry3["removed"]] == ["snapshot"]

        res = mgr.cleanup(dry_run=False, max_safety="aggressive")
        names = {Path(r["path"]).name for r in res["removed"]}
        assert {"a.tmp", "old.jsonl", "s1"} <= names
        assert res["removed_count"] == len(res["removed"]) and res["failed_count"] == 0
        assert res["freed_bytes"] > 0 and res["freed_mb"] >= 0
        assert not (projects / "剧A" / "a.tmp").exists()
        assert not (projects / "剧A" / "logs" / "old.jsonl").exists()
        assert not (projects / "剧A" / "snapshots" / "s1").exists()
        assert (projects / "剧A" / "snapshots" / "s2").exists()

    def test_cleanup_failure_recorded(self, tmp_path, monkeypatch):
        mgr, root, projects = self._mgr(tmp_path)
        calls = []

        def flaky_remove(path, use_trash=True, op="resource.cleanup", user=""):
            calls.append((Path(path).name, op, user))
            if Path(path).name == "a.tmp":
                return False, "被占用"
            Path(path).unlink(missing_ok=True) if Path(path).is_file() else None
            return True, "已删除"

        monkeypatch.setattr(resources, "_remove", flaky_remove)
        res = mgr.cleanup(dry_run=False, max_safety="safe", user="tester", use_trash=False)
        assert res["failed_count"] == 1 and res["failed"][0]["error"] == "被占用"
        assert res["removed"] == []
        assert calls and calls[0][1:] == ("resource.cleanup", "tester")

    def test_check_quota(self, tmp_path, monkeypatch):
        mgr, root, projects = self._mgr(tmp_path)
        # 没有目录 → 空
        assert resources.ResourceManager(projects_dir=None, root_dir=None).check_quota() == []
        # 构造配额超限
        mgr.policy.quota_total_mb = 0.000001
        mgr.policy.quota_project_mb = 0.000001
        monkeypatch.setattr(resources.shutil, "disk_usage",
                            lambda p: SimpleNamespace(free=2 * 1024 ** 3))
        alerts = mgr.check_quota()
        kinds = {a["kind"]: a for a in alerts}
        assert "disk_total" in kinds and "disk_project" in kinds and "disk_free" in kinds
        assert kinds["disk_free"]["level"] == "error"
        assert kinds["disk_total"]["limit"] == mgr.policy.quota_total_mb
        assert kinds["disk_project"]["project"] == "剧A"

        # 空间 8GB → warn；20GB → 不告警；配额 0 → 关闭配额告警
        mgr.policy.quota_total_mb = 0
        mgr.policy.quota_project_mb = 0
        monkeypatch.setattr(resources.shutil, "disk_usage",
                            lambda p: SimpleNamespace(free=8 * 1024 ** 3))
        a2 = mgr.check_quota()
        assert [a["kind"] for a in a2] == ["disk_free"] and a2[0]["level"] == "warn"
        monkeypatch.setattr(resources.shutil, "disk_usage",
                            lambda p: SimpleNamespace(free=20 * 1024 ** 3))
        assert mgr.check_quota() == []
        # disk_usage 抛错被吞掉
        monkeypatch.setattr(resources.shutil, "disk_usage",
                            lambda p: (_ for _ in ()).throw(OSError("盘符不存在")))
        assert mgr.check_quota() == []

    def test_set_policy_and_summary(self, tmp_path, monkeypatch):
        mgr, root, projects = self._mgr(tmp_path)
        out = mgr.set_policy(log_keep_days=3, not_a_field=123)
        assert out["log_keep_days"] == 3 and "not_a_field" not in out
        monkeypatch.setattr(resources.shutil, "disk_usage",
                            lambda p: SimpleNamespace(free=50 * 1024 ** 3))
        s = mgr.summary()
        assert "entries" in s and "quota_alerts" in s and s["policy"]["log_keep_days"] == 3
        assert s["total_size"] == sum(e["size"] for e in s["entries"])


class TestLruEvict:
    def test_lru_evict_order_and_target(self, tmp_path, monkeypatch):
        root = tmp_path / "root"
        projects = root / "projects"
        snap = projects / "剧A" / "snapshots"
        for n, age in (("s1", 30), ("s2", 20), ("s3", 10), ("s4", 5), ("s5", 1)):
            (snap / n).mkdir(parents=True)
            f = snap / n / "f.bin"
            f.write_bytes(b"x" * 1000)
            _set_age(f, age)
            # LRU 按条目（快照目录）的 mtime 排序，目录 mtime 也要显式设旧
            _set_age(snap / n, age)
        mgr = resources.ResourceManager(projects_dir=projects, root_dir=root)
        mgr.set_policy(snapshots_keep=3, log_keep_days=0, frames_keep_days=0, experiments_archive_days=0)
        monkeypatch.setattr(trash_mod, "trash", SimpleNamespace(move=lambda *a, **k: None))
        monkeypatch.setattr(config, "TRASH_ENABLED", False, raising=False)
        rep = mgr.scan()
        cands = [e for e in rep.entries if e.safe in ("normal", "aggressive")]
        assert len(cands) == 2      # s1、s2 超出保留数
        dry = mgr.lru_evict(target_free_mb=1, dry_run=True)
        assert dry["dry_run"] is True and dry["removed_count"] == 2
        assert [Path(r["path"]).name for r in dry["removed"]] == ["s1", "s2"]   # 最旧先删
        real = mgr.lru_evict(target_free_mb=1, dry_run=False)
        assert real["removed_count"] == 2
        assert not (snap / "s1").exists() and not (snap / "s2").exists()
        assert (snap / "s3").exists()
        # 目标 0 → 立即结束
        assert mgr.lru_evict(target_free_mb=0)["removed_count"] == 0

    def test_lru_evict_ignores_safe_and_failed(self, tmp_path, monkeypatch):
        root = tmp_path / "root"
        projects = root / "projects"
        (projects / "剧A").mkdir(parents=True)
        (projects / "剧A" / "a.tmp").write_bytes(b"x" * 10)         # safe 级不参与 LRU
        snap = projects / "剧A" / "snapshots"
        for n in ("s1", "s2"):
            (snap / n).mkdir(parents=True)
            (snap / n / "f.bin").write_bytes(b"x" * 10)
        mgr = resources.ResourceManager(projects_dir=projects, root_dir=root)
        mgr.set_policy(snapshots_keep=1, log_keep_days=0, frames_keep_days=0, experiments_archive_days=0)

        def fail_remove(path, **kw):
            return False, "删不掉"

        monkeypatch.setattr(resources, "_remove", fail_remove)
        res = mgr.lru_evict(target_free_mb=1, dry_run=False)
        assert res["removed_count"] == 0 and res["freed_mb"] == 0.0
        assert (projects / "剧A" / "a.tmp").exists()


class TestMakeResources:
    def test_reads_config(self, monkeypatch, tmp_path):
        monkeypatch.setattr(config, "PROJECTS_DIR", tmp_path / "proj")
        monkeypatch.setattr(config, "RES_QUOTA_PROJECT_MB", 111, raising=False)
        monkeypatch.setattr(config, "RES_QUOTA_TOTAL_MB", 222, raising=False)
        monkeypatch.setattr(config, "RES_LOG_KEEP_DAYS", 3, raising=False)
        monkeypatch.setattr(config, "RES_FRAMES_KEEP_DAYS", 4, raising=False)
        monkeypatch.setattr(config, "RES_SCRIPT_VERSIONS_KEEP", 5, raising=False)
        monkeypatch.setattr(config, "RES_SHOT_VARIANTS_KEEP", 6, raising=False)
        monkeypatch.setattr(config, "RES_SNAPSHOTS_KEEP", 7, raising=False)
        mgr = resources.make_resources()
        assert mgr.projects_dir == tmp_path / "proj"
        assert mgr.policy.quota_project_mb == 111 and mgr.policy.quota_total_mb == 222
        assert mgr.policy.log_keep_days == 3 and mgr.policy.frames_keep_days == 4
        assert mgr.policy.script_versions_keep == 5 and mgr.policy.shot_variants_keep == 6
        assert mgr.policy.snapshots_keep == 7

    def test_exception_falls_back(self, monkeypatch):
        monkeypatch.setattr(config, "RES_QUOTA_PROJECT_MB", "坏数字", raising=False)
        mgr = resources.make_resources()
        assert isinstance(mgr, resources.ResourceManager) and mgr.projects_dir is None
