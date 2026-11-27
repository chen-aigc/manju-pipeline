# -*- coding: utf-8 -*-
"""备份测试：账本热备、JSON 复制、保留策略、代码快照。

关键点：
    usage.db 跑在 WAL 模式，数据分三处（.db / -wal / -shm）。
    直接 copy 主文件会拿到「事务中间态」，轻则丢记录，重则打不开。
    所以必须用 sqlite3 的 Connection.backup()。
"""
import json
import sqlite3

import pytest

from manju.core import backup


@pytest.fixture
def backup_env(tmp_root, monkeypatch):
    """临时备份目录 + 临时的 projects/src。"""
    # 把 BACKUP_ROOT / SRC_ROOT 指向临时目录
    broot = tmp_root / "_backup" / "db"
    sroot = tmp_root / "_backup" / "src"
    monkeypatch.setattr(backup, "BACKUP_ROOT", broot)
    monkeypatch.setattr(backup, "SRC_ROOT", sroot)

    # 造一个临时 usage.db
    projects = tmp_root / "projects"
    projects.mkdir(parents=True, exist_ok=True)
    db = projects / ".usage.db"
    conn = sqlite3.connect(str(db))
    conn.execute("CREATE TABLE calls (id INTEGER PRIMARY KEY, stage TEXT,"
                 " cost_micro INT, node TEXT, remote_id TEXT)")
    conn.execute("CREATE TABLE daily (day TEXT PRIMARY KEY, calls INT,"
                 " cost_micro INT, tokens INT)")
    conn.executemany(
        "INSERT INTO calls (stage, cost_micro) VALUES (?, ?)",
        [("image", 200000), ("video", 300000), ("audio", 100000)])
    conn.commit()
    conn.close()

    # 造几个 JSON
    (projects / "_jobs.json").write_text(
        json.dumps([{"id": "j1"}], ensure_ascii=False), encoding="utf-8")
    (projects / "_users.json").write_text(
        json.dumps({"users": []}), encoding="utf-8")

    # 造一个假 src
    pkg = tmp_root / "src" / "manju"
    pkg.mkdir(parents=True, exist_ok=True)
    (pkg / "__init__.py").write_text("# test\n", encoding="utf-8")
    (pkg / "mod.py").write_text("x = 1\n", encoding="utf-8")

    return {"root": tmp_root, "projects": projects, "db": db,
            "broot": broot, "sroot": sroot}


class TestDataBackup:
    def test_backup_creates_dir(self, backup_env):
        r = backup.backup_now(tag="test")
        assert r["ok"]
        assert r["files"]
        from pathlib import Path
        assert Path(r["dir"]).exists()

    def test_backup_includes_db(self, backup_env):
        r = backup.backup_now(tag="test")
        assert "usage.db" in r["files"]

    def test_backup_db_is_valid(self, backup_env):
        """备份出来的库必须能打开、表和数据都在。"""
        r = backup.backup_now(tag="test")
        from pathlib import Path
        db_copy = Path(r["dir"]) / "usage.db"
        conn = sqlite3.connect(str(db_copy))
        try:
            n = conn.execute("SELECT COUNT(*) FROM calls").fetchone()[0]
            tables = [x[0] for x in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")]
        finally:
            conn.close()
        assert n == 3
        assert "calls" in tables

    def test_backup_includes_json(self, backup_env):
        r = backup.backup_now(tag="test")
        assert "_jobs.json" in r["files"]
        assert "_users.json" in r["files"]

    def test_manifest_written(self, backup_env):
        r = backup.backup_now(tag="mytag")
        from pathlib import Path
        mf = Path(r["dir"]) / "_manifest.json"
        assert mf.exists()
        meta = json.loads(mf.read_text(encoding="utf-8"))
        assert meta["tag"] == "mytag"
        assert meta["files"]


class TestRetention:
    def test_prune_keeps_newest(self, backup_env, monkeypatch):
        """只保留最近 keep 份。"""
        # 造 5 份假备份
        for i in range(5):
            d = backup_env["broot"] / ("2099010%d_000000" % i)
            d.mkdir(parents=True, exist_ok=True)
            (d / "x.txt").write_text("x", encoding="utf-8")

        removed = backup.prune(keep=3)
        assert removed == 2
        left = [d for d in backup_env["broot"].iterdir() if d.is_dir()]
        assert len(left) == 3

    def test_list_backups_newest_first(self, backup_env):
        backup.backup_now(tag="a")
        import time
        time.sleep(1.1)     # 时间戳精度到秒
        backup.backup_now(tag="b")
        items = backup.list_backups()
        assert len(items) >= 2
        # 新的在前
        assert items[0]["name"] >= items[1]["name"]


class TestCodeSnapshot:
    def test_snapshot_creates_dir(self, backup_env):
        r = backup.backup_src(tag="test")
        assert r["ok"]
        assert r["py_files"] >= 2

    def test_snapshot_has_manifest(self, backup_env):
        r = backup.backup_src(tag="snap")
        from pathlib import Path
        mf = Path(r["dir"]) / "_manifest.json"
        assert mf.exists()
        meta = json.loads(mf.read_text(encoding="utf-8"))
        assert meta["tag"] == "snap"

    def test_list_src(self, backup_env):
        backup.backup_src(tag="s1")
        items = backup.list_src_backups()
        assert len(items) >= 1

    def test_restore_missing_snapshot(self, backup_env):
        r = backup.restore_src("不存在的快照", force=True)
        assert not r["ok"]
        assert "不存在" in r["error"]

    def test_restore_brings_back_code(self, backup_env):
        """回滚后源码应该恢复成快照里的样子。"""
        # 1. 先做快照
        r = backup.backup_src(tag="good")
        assert r["ok"]

        # 2. 故意改坏一个文件
        pkg = backup_env["root"] / "src" / "manju"
        (pkg / "mod.py").write_text("def broken(:\n", encoding="utf-8")

        # 3. 回滚（force=True 跳过服务检查）
        name = r["dir"].split("\\")[-1].split("/")[-1]
        rr = backup.restore_src(name, force=True)
        assert rr["ok"], rr.get("error")
        assert rr["compile_errors"] == []

        # 4. 内容恢复了
        content = (pkg / "mod.py").read_text(encoding="utf-8")
        assert content.strip() == "x = 1"


class TestSafety:
    def test_backup_src_refuses_empty(self, backup_env, monkeypatch):
        """src 里没有 .py 就别做快照（防止把空目录当备份）。"""
        pkg = backup_env["root"] / "src" / "manju"
        for f in pkg.glob("*.py"):
            f.unlink()
        r = backup.backup_src(tag="empty")
        assert not r["ok"]
        assert "没有 .py" in r["error"]
