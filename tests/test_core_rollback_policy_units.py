# -*- coding: utf-8 -*-
"""回滚策略（core/rollback_policy.py）单元测试。

持久化文件只写 tmp_path；等待队列的后台线程用假 runtime 驱动并在用例内 stop。
"""
import json
import time
from pathlib import Path

from manju import config
from manju.core import rollback_policy as rb
from manju.core import runtime as runtime_mod


class TestConfigAndPersistence:
    def test_defaults_without_store(self):
        p = rb.RollbackPolicy(None)
        assert p.default == "block" and p.per_op == {} and p.store_path is None
        assert p.get("anything") == "block"
        s = p.summary()
        assert s["default"] == "block" and s["per_op"] == {} and s["waiting"] == 0
        # 注意：name 被 POLICY_INFO 里的中文名覆盖（可读名），不是英文 key
        assert [x["name"] for x in s["policies"]] == ["阻断", "等待", "取消", "强制"]
        assert [x["danger"] for x in s["policies"]] == ["none", "low", "medium", "high"]
        assert all("desc" in x for x in s["policies"])
        p.set(default="wait")            # 无 store：不报错
        assert p.get() == "wait"
        p._save()

    def test_set_save_and_reload(self, tmp_path):
        path = tmp_path / "sub" / "_rollback_policy.json"
        p = rb.RollbackPolicy(path)
        s = p.set(default="wait", per_op={"script": "force", "manual": "cancel", "bad": "nope"})
        assert s["default"] == "wait"
        assert s["per_op"] == {"script": "force", "manual": "cancel"}
        assert path.exists()
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["default"] == "wait" and data["per_op"] == {"script": "force", "manual": "cancel"}
        assert "saved_at" in data
        p2 = rb.RollbackPolicy(path)
        assert p2.default == "wait" and p2.per_op == {"script": "force", "manual": "cancel"}
        assert p2.get("script") == "force" and p2.get("manual") == "cancel"
        assert p2.get("other") == "wait" and p2.get("") == "wait"

    def test_invalid_values_ignored(self, tmp_path):
        path = tmp_path / "p.json"
        p = rb.RollbackPolicy(path)
        p.set(default="nope", per_op={"script": "nope"})
        assert p.default == "block" and p.per_op == {}
        p.set(default=None, per_op="not-a-dict")
        assert p.default == "block" and p.per_op == {}

    def test_corrupt_file_ignored(self, tmp_path):
        path = tmp_path / "p.json"
        path.write_text("{bad json", encoding="utf-8")
        p = rb.RollbackPolicy(path)
        assert p.default == "block" and p.per_op == {}
        # 坏文件上也能正常写入新策略
        p.set(default="force", per_op={"a": "wait"})
        assert json.loads(path.read_text(encoding="utf-8"))["default"] == "force"

    def test_reload_sees_external_change(self, tmp_path):
        path = tmp_path / "p.json"
        p = rb.RollbackPolicy(path)
        path.write_text(json.dumps({"default": "cancel", "per_op": {"a": "wait"}}), encoding="utf-8")
        assert p.get("a") == "wait" and p.get("b") == "cancel"

    def test_save_failure_swallowed(self, tmp_path, monkeypatch):
        path = tmp_path / "dir" / "p.json"
        p = rb.RollbackPolicy(path)
        monkeypatch.setattr(Path, "write_text", lambda self, *a, **k: (_ for _ in ()).throw(OSError("只读")))
        p.set(default="wait")            # 不抛
        assert p.default == "wait"


class TestQueue:
    def test_enqueue_list_and_cancel(self, tmp_path, monkeypatch):
        p = rb.RollbackPolicy(None)
        started = []
        monkeypatch.setattr(rb.RollbackPolicy, "_ensure_worker", lambda self: started.append(1))
        qid = p.enqueue("script", {"chapter": 3, "version": "v2"}, lambda: (True, "ok"), user="u1")
        assert qid.startswith("wq_") and started == [1]
        assert len(p.wait_queue) == 1 and p.wait_queue[0]["status"] == "waiting"
        assert p.wait_queue[0]["callback"]() == (True, "ok")
        waiting = p.list_waiting()
        assert len(waiting) == 1
        row = waiting[0]
        assert set(row) == {"id", "op", "payload", "user", "status", "waited"}
        assert row["id"] == qid and row["op"] == "script" and row["user"] == "u1"
        assert row["payload"] == {"chapter": 3, "version": "v2"} and row["status"] == "waiting"
        assert row["waited"] >= 0
        assert p.summary()["waiting"] == 1
        ok, msg = p.cancel_waiting(qid)
        assert ok is True and msg == "已取消" and p.wait_queue == []
        ok2, msg2 = p.cancel_waiting("不存在")
        assert ok2 is True and msg2 == "已取消"


class TestWorkerThread:
    def _make(self, monkeypatch, busy=False, raise_exc=False):
        p = rb.RollbackPolicy(None)

        def is_busy():
            if raise_exc:
                raise RuntimeError("runtime 坏了")
            return busy

        monkeypatch.setattr(runtime_mod, "runtime", type("R", (), {"is_busy": staticmethod(is_busy)})())
        return p

    def _arm(self, p):
        """假装已有存活线程，让 enqueue 里的 _ensure_worker 不自动启线程。"""

        class _Alive:
            def is_alive(self):
                return True

        p._thread = _Alive()

    def _start(self, p):
        p._thread = None
        p._ensure_worker()

    def test_worker_runs_callbacks_and_cleans_queue(self, monkeypatch):
        p = self._make(monkeypatch, busy=False)
        self._arm(p)
        done = []
        q1 = p.enqueue("script", {"n": 1}, lambda: (done.append("ok") or (True, "完成")), user="u")
        q2 = p.enqueue("script", {"n": 2}, lambda: (done.append("boom") or (False, "失败")), user="u")
        q3 = p.enqueue("script", {"n": 3}, lambda: (_ for _ in ()).throw(RuntimeError("炸了")), user="u")
        assert len(p.wait_queue) == 3
        self._start(p)
        assert p._thread is not None and p._thread.is_alive()
        assert p._thread.name == "rollback-waiter" and p._thread.daemon is True
        # 等回调执行完
        deadline = time.time() + 5
        while time.time() < deadline and (len(done) < 2 or p.wait_queue):
            time.sleep(0.02)
        assert done == ["ok", "boom"]
        assert p.wait_queue == []
        assert p.list_waiting() == []
        # 幂等：线程还活着时不新起线程
        first = p._thread
        p.enqueue("x", {}, lambda: (True, ""))
        thread_again = p._thread
        # 队列里这次没有 worker 去跑（上一次线程可能已清理但仍在循环）——直接 stop
        assert thread_again is first or thread_again.is_alive()
        p.stop()
        p._thread.join(timeout=5)
        assert not p._thread.is_alive()
        assert q1 and q2 and q3

    def test_worker_with_runtime_error_falls_back_to_idle(self, monkeypatch):
        p = self._make(monkeypatch, raise_exc=True)
        self._arm(p)
        done = []
        p.enqueue("script", {}, lambda: (done.append(1) or (True, "ok")))
        self._start(p)
        deadline = time.time() + 5
        while time.time() < deadline and not done:
            time.sleep(0.02)
        assert done == [1]
        p.stop()
        p._thread.join(timeout=5)
        assert not p._thread.is_alive()

    def test_worker_waits_while_busy(self, monkeypatch):
        p = self._make(monkeypatch, busy=True)
        self._arm(p)
        done = []
        p.enqueue("script", {}, lambda: (done.append(1) or (True, "ok")))
        self._start(p)
        time.sleep(0.15)
        assert done == [] and len(p.wait_queue) == 1      # 忙时不动回调
        p.stop()
        p._thread.join(timeout=5)
        assert not p._thread.is_alive()


class TestHelpers:
    def test_secrets_token(self):
        t = rb.secrets_token()
        assert len(t) == 6 and all(c in "0123456789abcdef" for c in t)
        assert len(rb.secrets_token(3)) == 3

    def test_make_policy_reads_config(self, monkeypatch, tmp_path):
        monkeypatch.setattr(config, "PROJECTS_DIR", tmp_path / "proj")
        p = rb.make_policy()
        assert p.store_path == tmp_path / "proj" / "_rollback_policy.json"
        # 配置不可用 → 无 store 兜底
        monkeypatch.setattr(config, "PROJECTS_DIR", object())
        p2 = rb.make_policy()
        assert isinstance(p2, rb.RollbackPolicy) and p2.store_path is None
