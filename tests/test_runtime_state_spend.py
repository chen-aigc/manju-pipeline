# -*- coding: utf-8 -*-
"""补测：core.runtime（任务注册表）、core.state（状态持久化/恢复）、core.spend（成本告警）。

全部离线：状态/账本只写 tmp_path，integrity/atomic/usage_db 用 mock。
"""
import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from manju import config
from manju.core import runtime as runtime_mod
from manju.core import spend as spend_mod
from manju.core import state as state_mod
from manju.core import usage_db


# --------------------------------------------------------------------------- runtime
class TestRuntimeRegistry:
    def test_job_lifecycle(self):
        r = runtime_mod.RuntimeRegistry()
        assert r.running_jobs() == [] and r.is_busy() is False
        assert r.describe() == "没有任务在运行"
        r.job_started(123, project="剧A", stages=["script", "image"], extra="x")
        assert r.running_jobs() == ["123"] and r.is_busy() is True
        j = r.get(123)
        assert j["job_id"] == "123" and j["project"] == "剧A" and j["stages"] == ["script", "image"]
        assert j["extra"] == "x" and j["stage"] == "" and j["progress"] == {"done": 0, "total": 0}
        # get 返回副本，改它不影响内部状态
        j["stage"] = "hack"
        assert r.get("123")["stage"] == ""
        r.job_stage(123, "出图", done=5, total=40)
        assert r.get("123")["stage"] == "出图" and r.get("123")["progress"] == {"done": 5, "total": 40}
        assert "出图 5/40" in r.describe() and "123（出图 5/40）" in r.describe()
        r.job_stage("不存在", "x")            # 不存在的任务忽略
        r.job_finished(123)
        assert r.running_jobs() == [] and r.is_busy() is False
        r.job_finished("不存在")
        assert r.get("不存在") == {} and r.all() == []

    def test_describe_many_and_uptime(self):
        r = runtime_mod.RuntimeRegistry()
        for i in range(4):
            r.job_started("job%d" % i)
        r.job_stage("job0", "", done=1, total=0)
        r.job_stage("job1", "stage1", done=1, total=2)
        text = r.describe()
        assert "4 个任务运行中" in text and "等 4 个" in text
        assert "?" in text                                  # 空 stage 显示 ?
        assert "stage1 1/2" in text
        assert r.uptime() >= 0
        # all() 返回副本列表
        all_jobs = r.all()
        all_jobs.clear()
        assert len(r.all()) == 4


# --------------------------------------------------------------------------- state
class TestStateStore:
    def test_empty_and_repr(self, tmp_path):
        p = tmp_path / "chapter_001" / "state.json"
        st = state_mod.StateStore(p)
        assert st.data["recovered_from"] == "empty" and st.data["stage"] == "init"
        assert st.data["items"] == {} and st.data["cost_si"] == 0
        assert "chapter_001" in repr(st) and "items=0" in repr(st)

    def test_save_load_bak_and_corrupt_fallback(self, tmp_path):
        p = tmp_path / "state.json"
        st = state_mod.StateStore(p)
        st.data["job_id"] = "job1"
        st.set_item("shot_01", state_mod.ItemStatus.OK, path="a.png")
        st.add_cost(150)
        saved = st.save()
        assert saved == p and p.exists() and not st.new.exists()
        loaded = json.loads(p.read_text(encoding="utf-8"))
        assert loaded["items"]["shot_01"]["status"] == "ok" and loaded["updated_at"]
        st.data["stage"] = "second"
        st.save()
        assert st.bak.exists()
        # 主文件坏 → 备份恢复
        p.write_text("{bad", encoding="utf-8")
        st2 = state_mod.StateStore(p)
        assert st2.data["recovered_from"] == "bak" and st2.data["stage"] == "init"
        assert "shot_01" in st2.data["items"]
        # 备份也坏 → 空
        st.bak.write_text("{bad", encoding="utf-8")
        st3 = state_mod.StateStore(p)
        assert st3.data["recovered_from"] == "empty" and st3.data["items"] == {}

    def test_items_cost_stats(self):
        st = state_mod.StateStore(Path("_never_written_.json"))
        assert st.get_item("x") == {} and st.status_of("x") == "" and st.is_done("x") is False
        st.set_item("a", state_mod.ItemStatus.OK, path="p1", note="n1")
        st.set_item("b", state_mod.ItemStatus.DEGRADED)
        st.set_item("c", state_mod.ItemStatus.FAILED)
        st.set_item("a", state_mod.ItemStatus.PENDING, retry=2)
        assert st.get_item("a")["status"] == "pending" and st.get_item("a")["retry"] == 2
        assert st.is_done("b") is True and st.is_done("a") is False
        st.set_item("d", state_mod.ItemStatus.OK)
        st.add_cost("100")
        st.add_cost(50)
        assert st.data["cost_si"] == 150
        assert st.stats() == {"pending": 1, "degraded": 1, "failed": 1, "ok": 1}

    def test_reconcile_all_outcomes(self, tmp_path, monkeypatch):
        st = state_mod.StateStore(tmp_path / "state.json")
        good = tmp_path / "good.png"
        bad = tmp_path / "bad.png"
        good.write_bytes(b"ok")
        bad.write_bytes(b"bad")
        st.set_item("done_ok", state_mod.ItemStatus.OK)
        st.set_item("done_missing", state_mod.ItemStatus.OK)
        st.set_item("todo_ok", state_mod.ItemStatus.PENDING)

        def fake_validate(path, kind=None):
            if Path(path).name == "bad.png":
                return False, "magic"
            return True, ""

        monkeypatch.setattr(state_mod.integrity, "validate", fake_validate)
        plan = st.reconcile({
            "done_ok": good,
            "done_missing": tmp_path / "missing.png",
            "todo_ok": good,
            "todo_bad": bad,
            "todo_new": good,
        })
        assert plan == {"done_ok": "skip", "done_missing": "redo", "todo_ok": "adopt",
                        "todo_bad": "quarantine", "todo_new": "adopt"}
        assert st.status_of("done_missing") == "pending" and "文件丢失" in st.get_item("done_missing")["note"]
        assert st.status_of("todo_bad") == "pending" and "magic" in st.get_item("todo_bad")["note"]
        assert st.status_of("todo_ok") == "ok" and "收编" in st.get_item("todo_ok")["note"]
        # 列表形态 (key, path)
        assert st.reconcile([("x", tmp_path / "missing.png")]) == {"x": "redo"}

    def test_rebuild_from_fs(self, tmp_path, monkeypatch):
        st = state_mod.StateStore(tmp_path / "state.json")
        a = tmp_path / "a.png"
        b = tmp_path / "b.png"
        a.write_bytes(b"a")
        b.write_bytes(b"b")
        monkeypatch.setattr(state_mod.integrity, "validate", lambda path, kind=None: (Path(path).name == "a.png", ""))
        n = st.rebuild_from_fs({"a": a, "b": b, "missing": tmp_path / "missing.png"})
        assert n == 1 and st.status_of("a") == "ok" and st.get_item("a")["note"] == "扫目录重建"
        assert st.get_item("b") == {} and st.get_item("missing") == {}

    def test_prepare_workdir(self, tmp_path, monkeypatch):
        ch = tmp_path / "ch"
        ch.mkdir()
        calls = {}
        monkeypatch.setattr(state_mod.atomic, "cleanup_tmp", lambda p: (calls.setdefault("clean", p), 2)[1])
        monkeypatch.setattr(state_mod.integrity, "scan", lambda p: (None, [(ch / "x.png", "bad1"), (ch / "y.png", "bad2")]))
        monkeypatch.setattr(state_mod.atomic, "quarantine", lambda path, base: "q_" + Path(path).stem)
        out = state_mod.prepare_workdir(ch)
        assert out == {"tmp_removed": 2, "quarantined": [(ch / "x.png", "bad1", "q_x"), (ch / "y.png", "bad2", "q_y")]}
        assert calls["clean"] == ch

        # 目录不存在就不 scan/quarantine
        monkeypatch.setattr(state_mod.atomic, "cleanup_tmp", lambda p: 0)
        monkeypatch.setattr(state_mod.integrity, "scan", lambda p: (_ for _ in ()).throw(AssertionError("不应调用")))
        assert state_mod.prepare_workdir(tmp_path / "nope") == {"tmp_removed": 0, "quarantined": []}


# --------------------------------------------------------------------------- spend
class TestSpendTracker:
    def test_shot_num_and_deprecated_noops(self):
        t = spend_mod.SpendTracker()
        assert t._shot_num("shot_017") == 17
        assert t._shot_num("shot_000") == 0
        assert t._shot_num("17") == 17
        assert t._shot_num("bad") is None and t._shot_num(None) is None
        assert t.add_shot_cost("j", "s", "image", 1.0) is None
        assert t.add_job_cost("j", "image", 1.0) is None

    def test_summaries_delegate_usage_db(self, monkeypatch):
        t = spend_mod.SpendTracker()
        calls = []
        monkeypatch.setattr(usage_db, "summary_by_shot",
                            lambda job, n: calls.append((job, n)) or {"total_yuan": 1.5, "breakdown": {"image": 1.5}})
        assert t.shot_summary("j", "shot_017") == {"shot_id": "shot_017", "total": 1.5, "breakdown": {"image": 1.5}}
        assert calls == [("j", 17)]
        assert t.shot_summary("j", "bad") == {"shot_id": "bad", "total": 0.0, "breakdown": {}}
        assert t.shot_summary("j", "shot_000")["total"] == 1.5
        assert ("j", 0) in calls                     # shot_000 解析为 0 也会查

        monkeypatch.setattr(usage_db, "summary_by_job", lambda job: {"total_yuan": 2.0, "breakdown": {"a": 2.0}})
        monkeypatch.setattr(usage_db, "shot_totals_for_job", lambda job: {"s1": 1.0, "s2": 1.0})
        js = t.job_summary("j")
        assert js["total"] == 2.0 and js["shot_count"] == 2 and js["avg_per_shot"] == 1.0
        monkeypatch.setattr(usage_db, "shot_totals_for_job", lambda job: {})
        assert t.job_summary("j")["avg_per_shot"] == 0.0

        monkeypatch.setattr(usage_db, "summary_by_day", lambda days: {"days": days})
        assert t.daily_summary(3) == {"days": 3}
        monkeypatch.setattr(usage_db, "distinct_jobs", lambda: ["j1", "j2"])
        assert t.all_jobs() == ["j1", "j2"]

    def test_budget_set_and_load_config(self, monkeypatch):
        t = spend_mod.SpendTracker()
        assert t.set_budget(per_shot="1.5", per_job=2, daily=3, vram_mb=100) == {
            "per_shot": 1.5, "per_job": 2.0, "daily": 3.0, "vram_mb": 100.0}
        monkeypatch.setattr(config, "ALERT_PER_SHOT", 0.5, raising=False)
        monkeypatch.setattr(config, "ALERT_PER_JOB", 5.0, raising=False)
        monkeypatch.setattr(config, "ALERT_DAILY", 10.0, raising=False)
        monkeypatch.setattr(config, "ALERT_VRAM_MB", 2048.0, raising=False)
        assert t.load_budget_from_config() == {"per_shot": 0.5, "per_job": 5.0, "daily": 10.0, "vram_mb": 2048.0}

    def test_check_alerts_all_kinds(self, monkeypatch):
        t = spend_mod.SpendTracker()
        t.set_budget(per_shot=1.0, per_job=2.0, daily=3.0, vram_mb=100.0)
        monkeypatch.setattr(t, "shot_summary", lambda job, shot: {"total": 1.5})
        monkeypatch.setattr(t, "job_summary", lambda job: {"total": 2.5})
        t._daily[time.strftime("%Y-%m-%d")] = 5.0
        alerts = t.check_alerts("j", "shot_017", vram_mb=150)
        kinds = [a["kind"] for a in alerts]
        assert kinds == ["per_shot", "per_job", "daily", "vram"]
        assert alerts[0]["level"] == "warn" and alerts[1]["level"] == "error"
        assert "￥" not in alerts[0]["msg"] or "¥" in alerts[0]["msg"]
        assert "1.500" in alerts[0]["msg"] and "2.500" in alerts[1]["msg"] and "150" in alerts[3]["msg"]
        # 未超/阈值 0 时不告警
        t.set_budget(per_shot=0, per_job=0, daily=0, vram_mb=0)
        assert t.check_alerts("j", "shot_017", vram_mb=99999) == []
        t.set_budget(per_shot=1.5, per_job=2.5, daily=5.0, vram_mb=150.0)
        assert t.check_alerts("j", "shot_017", vram_mb=150) == []      # 等于阈值不算超

    def test_save_load_roundtrip(self, tmp_path):
        p = tmp_path / "spend.json"
        t = spend_mod.SpendTracker(p)
        t._shots["j1"]["shot_01"]["image"] = 0.5
        t._jobs["j1"]["video"] = 2.0
        t._daily["2027-01-02"] = 1.25
        t.budget["per_job"] = 9.0
        t._save()
        assert p.exists()
        t2 = spend_mod.SpendTracker(p)
        assert t2._shots["j1"]["shot_01"]["image"] == 0.5
        assert t2._jobs["j1"]["video"] == 2.0
        assert t2._daily["2027-01-02"] == 1.25
        assert t2.budget["per_job"] == 9.0

    def test_save_errors_swallowed(self, monkeypatch):
        t = spend_mod.SpendTracker()
        t._save()                                  # 没 store_path 直接返回
        t.store_path = None
        # 持久化异常不能抛出
        class BadStore:
            def save(self, data):
                raise OSError("disk full")

        t.store_path = Path("x")
        t._store = BadStore()
        t._save()
        t._store = BadStore()
        t._load()                                  # 加载异常也不能抛出
        assert t.budget["per_job"] == 0.0

    def test_make_tracker_and_global(self):
        assert isinstance(spend_mod.spend, spend_mod.SpendTracker)
        p = Path(__file__).resolve().parent / "_tmp_tracker.json"
        try:
            t = spend_mod.make_tracker(p)
            assert t.store_path == p
        finally:
            if p.exists():
                p.unlink()
            bak = p.with_name(p.name + ".bak")
            if bak.exists():
                bak.unlink()
