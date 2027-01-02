# -*- coding: utf-8 -*-
"""项目任务锁（core/lock.py）单元测试。

只操作 tmp_path 下的 .lock 文件；进程存活检查通过 mock 控制，
心跳与等待用假时间或显式时间戳，不做真实等待。
"""
import json
import os
import subprocess
import time
from types import SimpleNamespace
from unittest import mock

import pytest

from manju.core import lock


class TestLockInfo:
    def test_busy_message_and_info(self):
        started = time.time() - 120
        e = lock.LockBusy({"pid": 4321, "started_ts": started})
        assert e.info["pid"] == 4321
        assert "进程 4321" in str(e) and "项目正在运行中" in str(e)
        assert "分钟" in str(e)
        e2 = lock.LockBusy(None)
        assert e2.info == {} and "进程 ?" in str(e2)

    def test_init_defaults(self, tmp_path):
        lk = lock.ProjectLock(tmp_path / "剧A")
        assert lk.path == tmp_path / "剧A" / ".lock"
        assert lk.project == "剧A"
        assert lk.job_id.startswith("job_") and len(lk.job_id) > 4
        assert lk.timeout_min == lock.DEFAULT_TIMEOUT_MIN
        assert lk.wait_max_min == 0 and lk._held is False
        lk2 = lock.ProjectLock(tmp_path, job_id="fixed", timeout_min=1, wait_max_min=2)
        assert (lk2.job_id, lk2.timeout_min, lk2.wait_max_min) == ("fixed", 1, 2)

    def test_read_info_missing_and_corrupt(self, tmp_path):
        lk = lock.ProjectLock(tmp_path)
        assert lk.read_info() == {}
        lk.path.write_text("{not json", encoding="utf-8")
        assert lk.read_info() == {}
        lk.path.write_text(json.dumps({"pid": 1}), encoding="utf-8")
        assert lk.read_info() == {"pid": 1}

    def test_is_stale(self, tmp_path):
        lk = lock.ProjectLock(tmp_path, timeout_min=3)
        assert lk.is_stale() is True            # 无锁文件
        assert lk.is_stale({}) is True
        now = time.time()
        assert lk.is_stale({"heartbeat_ts": now}) is False
        assert lk.is_stale({"heartbeat_ts": now - 200}) is True
        # 没有 heartbeat_ts 时用 started_ts
        assert lk.is_stale({"started_ts": now - 200}) is True
        assert lk.is_stale({"started_ts": now}) is False
        lk2 = lock.ProjectLock(tmp_path, timeout_min=0.01)
        assert lk2.is_stale({"heartbeat_ts": now - 1}) is True

    def test_owner_alive_other_host(self, tmp_path, monkeypatch):
        lk = lock.ProjectLock(tmp_path)
        monkeypatch.setattr(lock.socket, "gethostname", lambda: "myhost")
        assert lk.owner_alive({"hostname": "otherhost", "pid": 1}) is True

    def test_owner_alive_no_pid(self, tmp_path, monkeypatch):
        lk = lock.ProjectLock(tmp_path)
        monkeypatch.setattr(lock.socket, "gethostname", lambda: "myhost")
        assert lk.owner_alive({"hostname": "myhost"}) is False

    def test_owner_alive_windows_branch(self, tmp_path, monkeypatch):
        lk = lock.ProjectLock(tmp_path)
        monkeypatch.setattr(lock.socket, "gethostname", lambda: "myhost")
        monkeypatch.setattr(lock.os, "name", "nt")
        info = {"hostname": "myhost", "pid": 4321}
        # 函数内部 `import subprocess`，直接 patch 全局 subprocess.run
        with mock.patch("subprocess.run", return_value=SimpleNamespace(stdout="4321 python.exe")) as run:
            assert lk.owner_alive(info) is True
            args = run.call_args[0][0]
            assert args[:3] == ["tasklist", "/FI", "PID eq 4321"]
            assert run.call_args[1]["capture_output"] is True
        with mock.patch("subprocess.run", return_value=SimpleNamespace(stdout="no tasks")) as _:
            assert lk.owner_alive(info) is False
        with mock.patch("subprocess.run", side_effect=subprocess.TimeoutExpired("tasklist", 10)):
            assert lk.owner_alive(info) is False

    def test_owner_alive_posix_branch(self, tmp_path, monkeypatch):
        lk = lock.ProjectLock(tmp_path)
        monkeypatch.setattr(lock.socket, "gethostname", lambda: "myhost")
        monkeypatch.setattr(lock.os, "name", "posix")
        info = {"hostname": "myhost", "pid": 777}
        killed = []
        monkeypatch.setattr(lock.os, "kill", lambda pid, sig: killed.append((pid, sig)))
        assert lk.owner_alive(info) is True
        assert killed == [(777, 0)]
        monkeypatch.setattr(lock.os, "kill", mock.Mock(side_effect=ProcessLookupError()))
        assert lk.owner_alive(info) is False


class TestAcquireRelease:
    def test_acquire_writes_payload(self, tmp_path):
        d = tmp_path / "剧A"
        lk = lock.ProjectLock(d, job_id="j1")
        assert lk.acquire() is lk
        assert lk._held is True and lk.path.exists()
        info = json.loads(lk.path.read_text(encoding="utf-8"))
        assert info["job_id"] == "j1" and info["project"] == "剧A"
        assert info["pid"] == os.getpid() and info["hostname"] == lock.socket.gethostname()
        assert "heartbeat_ts" in info and "started_at" in info and "heartbeat" in info

    def test_context_manager_and_repr(self, tmp_path):
        d = tmp_path / "剧B"
        lk = lock.ProjectLock(d)
        assert repr(lk) == "<ProjectLock 剧B held=False>"
        with lk as got:
            assert got is lk and lk._held is True and lk.path.exists()
            assert "held=True" in repr(lk)
        assert lk._held is False and not lk.path.exists()

    def test_busy_raises_when_alive_and_not_stale(self, tmp_path):
        d = tmp_path / "剧C"
        lk = lock.ProjectLock(d, timeout_min=100)
        lk.acquire()
        other = lock.ProjectLock(d, timeout_min=100, wait_max_min=0)
        with mock.patch.object(lock.ProjectLock, "owner_alive", return_value=True):
            with pytest.raises(lock.LockBusy):
                other.acquire()
        assert other._held is False and lk.path.exists()

    def test_force_takes_over(self, tmp_path):
        d = tmp_path / "剧D"
        lk = lock.ProjectLock(d, timeout_min=100)
        lk.acquire()
        other = lock.ProjectLock(d, job_id="j2", timeout_min=100, wait_max_min=0)
        with mock.patch.object(lock.ProjectLock, "owner_alive", return_value=True):
            other.acquire(force=True)
        info = json.loads(lk.path.read_text(encoding="utf-8"))
        assert info["job_id"] == "j2" and other._held is True
        # 原持有者 release 不会删掉别人的锁
        lk.release()
        assert lk.path.exists() and lk._held is False

    def test_stale_lock_taken_over(self, tmp_path):
        d = tmp_path / "剧E"
        d.mkdir()
        old = {"job_id": "old", "pid": 999999, "hostname": "x", "started_ts": time.time() - 9999,
               "heartbeat_ts": time.time() - 9999}
        lkpath = d / ".lock"
        lkpath.write_text(json.dumps(old), encoding="utf-8")
        lk = lock.ProjectLock(d, job_id="new", timeout_min=3, wait_max_min=0)
        lk.acquire()
        assert lk._held is True
        assert json.loads(lkpath.read_text(encoding="utf-8"))["job_id"] == "new"

    def test_dead_owner_taken_over(self, tmp_path):
        d = tmp_path / "剧F"
        lk = lock.ProjectLock(d, timeout_min=100)
        lk.acquire()
        other = lock.ProjectLock(d, job_id="j2", timeout_min=100, wait_max_min=0)
        with mock.patch.object(lock.ProjectLock, "owner_alive", return_value=False):
            other.acquire()
        assert json.loads(lk.path.read_text(encoding="utf-8"))["job_id"] == "j2"

    def test_wait_then_timeout(self, tmp_path, monkeypatch):
        d = tmp_path / "剧G"
        lk = lock.ProjectLock(d, timeout_min=100)
        lk.acquire()
        now = [1000.0]
        monkeypatch.setattr(lock.time, "time", lambda: now[0])
        sleeps = []

        def fake_sleep(s):
            sleeps.append(s)
            now[0] += s

        monkeypatch.setattr(lock.time, "sleep", fake_sleep)
        other = lock.ProjectLock(d, timeout_min=100, wait_max_min=0.5)
        with mock.patch.object(lock.ProjectLock, "owner_alive", return_value=True):
            with pytest.raises(lock.LockBusy):
                other.acquire()
        # 等待间隔 = min(30, max(5, timeout_min*60/10)) = 30 秒；睡一次后到点
        assert sleeps == [30]

    def test_wait_then_acquire_after_stale(self, tmp_path, monkeypatch):
        d = tmp_path / "剧H"
        d.mkdir()
        (d / ".lock").write_text(json.dumps({"job_id": "old", "pid": 1, "hostname": "h",
                                             "heartbeat_ts": time.time() - 100}), encoding="utf-8")
        now = [1000.0]
        monkeypatch.setattr(lock.time, "time", lambda: now[0])
        sleeps = []

        def fake_sleep(s):
            sleeps.append(s)
            now[0] += s
            # 模拟另一个进程在这段时间退出后锁变陈旧
            (d / ".lock").write_text(json.dumps({"job_id": "old", "pid": 1, "hostname": "h",
                                                 "heartbeat_ts": now[0] - 1000}), encoding="utf-8")

        monkeypatch.setattr(lock.time, "sleep", fake_sleep)
        lk = lock.ProjectLock(d, timeout_min=1, wait_max_min=1)
        # 首次检查（真实时间）认为旧锁不 stale，owner_alive 假设活着 → 等待
        with mock.patch.object(lock.ProjectLock, "owner_alive", return_value=True):
            lk.acquire()
        # 等待间隔 = min(30, max(5, 1*60/10)) = 6 秒
        assert sleeps == [6]
        assert json.loads(lk.path.read_text(encoding="utf-8"))["job_id"] == lk.job_id


class TestHeartbeat:
    def test_heartbeat_noop_when_not_held(self, tmp_path):
        lk = lock.ProjectLock(tmp_path)
        lk.heartbeat(force=True)
        assert lk._last_hb == 0.0

    def test_heartbeat_skips_when_recent_then_updates(self, tmp_path):
        d = tmp_path / "剧I"
        lk = lock.ProjectLock(d)
        lk.acquire()
        before = json.loads(lk.path.read_text(encoding="utf-8"))
        lk.heartbeat()           # 刚获取，间隔不足 → 跳过
        after = json.loads(lk.path.read_text(encoding="utf-8"))
        assert after["heartbeat_ts"] == before["heartbeat_ts"]
        lk.heartbeat(force=True)
        after2 = json.loads(lk.path.read_text(encoding="utf-8"))
        assert after2["heartbeat_ts"] >= after["heartbeat_ts"]
        # 模拟超过心跳间隔
        lk._last_hb = time.time() - lock.HEARTBEAT_INTERVAL - 10
        old_hb = after2["heartbeat_ts"]
        lk.heartbeat()
        after3 = json.loads(lk.path.read_text(encoding="utf-8"))
        assert after3["heartbeat_ts"] > old_hb

    def test_heartbeat_owner_changed_raises(self, tmp_path):
        d = tmp_path / "剧J"
        lk = lock.ProjectLock(d, job_id="mine")
        lk.acquire()
        # 锁被别的进程改写
        info = json.loads(lk.path.read_text(encoding="utf-8"))
        info["job_id"] = "other"
        lk.path.write_text(json.dumps(info), encoding="utf-8")
        with pytest.raises(lock.LockError) as ei:
            lk.heartbeat(force=True)
        assert "接管" in str(ei.value)
        assert lk._held is False

    def test_release_variants(self, tmp_path):
        lk = lock.ProjectLock(tmp_path)
        lk.release()             # 未持有 → 无操作
        assert not lk.path.exists()
        lk2 = lock.ProjectLock(tmp_path)
        lk2.acquire()
        lk2.release()
        assert not lk2.path.exists() and lk2._held is False
        # 文件是别人的 → 不删
        lk3 = lock.ProjectLock(tmp_path, job_id="a")
        lk3.acquire()
        lk3.job_id = "b"
        lk3.release()
        assert lk3.path.exists() and lk3._held is False


class TestListAndUnlock:
    def test_list_locks(self, tmp_path):
        assert lock.list_locks(tmp_path / "nope") == []
        root = tmp_path / "projects"
        (root / "A").mkdir(parents=True)
        (root / "B").mkdir()
        (root / "C").mkdir()
        now = time.time()
        (root / "A" / ".lock").write_text(json.dumps({"job_id": "a", "heartbeat_ts": now}), encoding="utf-8")
        (root / "B" / ".lock").write_text(json.dumps({"job_id": "b", "heartbeat_ts": now - 9999}), encoding="utf-8")
        (root / "C" / ".lock").write_text("{bad json", encoding="utf-8")
        got = {name: (info, stale) for name, info, stale in lock.list_locks(root)}
        assert set(got) == {"A", "B", "C"}
        assert got["A"][1] is False and got["A"][0]["job_id"] == "a"
        assert got["B"][1] is True
        assert got["C"][0] == {} and got["C"][1] is True

    def test_unlock(self, tmp_path):
        d = tmp_path / "剧K"
        d.mkdir()
        ok, msg = lock.unlock(d)
        assert ok is False and msg == "没有锁"
        (d / ".lock").write_text(json.dumps({"job_id": "x", "pid": 555, "hostname": "h",
                                             "heartbeat_ts": time.time()}), encoding="utf-8")
        with mock.patch.object(lock.ProjectLock, "owner_alive", return_value=True):
            ok, msg = lock.unlock(d)
            assert ok is False and "555" in msg and "force" in msg
            assert (d / ".lock").exists()
            ok, msg = lock.unlock(d, force=True)
            assert ok is True and "555" in msg and "已清除" in msg
            assert not (d / ".lock").exists()
        # 陈旧锁无需 force
        (d / ".lock").write_text(json.dumps({"job_id": "x", "pid": 555, "hostname": "h",
                                             "heartbeat_ts": time.time() - 9999}), encoding="utf-8")
        ok, msg = lock.unlock(d)
        assert ok is True and not (d / ".lock").exists()
        # 死进程的锁也无需 force
        (d / ".lock").write_text(json.dumps({"job_id": "x", "pid": 555, "hostname": "h",
                                             "heartbeat_ts": time.time()}), encoding="utf-8")
        with mock.patch.object(lock.ProjectLock, "owner_alive", return_value=False):
            ok, msg = lock.unlock(d)
            assert ok is True and not (d / ".lock").exists()
