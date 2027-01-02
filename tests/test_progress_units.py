# -*- coding: utf-8 -*-
"""离线单元测试：core.progress（任务/阶段/细项进度追踪）。

覆盖三层数据结构的耗时、ETA、日志截断、状态汇总，以及 ProgressTracker
的全部增删改查分支和 StageContext / ItemContext 的正常/异常路径。

为什么用可控时钟：耗时、ETA、日志时间戳依赖 time.time/strftime，直接读系统
时钟会带来 0.01 秒的抖动；这里 monkeypatch progress.time 为固定时钟，保证
断言精确且与机器快慢无关。全局 tracker 也换成独立实例，避免污染其他测试。
"""
import threading

import pytest

from manju.core import progress as pg


class _Clock:
    """固定时钟；now 可手动推进，strftime 返回固定时间串。"""

    def __init__(self):
        self.now = 1000.0

    def time(self):
        return self.now

    def strftime(self, _fmt):
        return "12:00:00"


@pytest.fixture
def clock(monkeypatch):
    c = _Clock()
    monkeypatch.setattr(pg, "time", c)
    return c


@pytest.fixture
def tracker(monkeypatch):
    # 不用模块级单例：测试之间互不影响，也不留后台状态
    t = pg.ProgressTracker()
    monkeypatch.setattr(pg, "tracker", t)
    return t


def _item(key, status="pending", started=0.0, finished=0.0, label=""):
    it = pg.ItemState(key=key, label=label, status=status)
    it.started_ts = started
    it.finished_ts = finished
    return it


def _stage(name="image", total=0, status="pending", started=0.0, finished=0.0):
    st = pg.StageState(name=name, status=status, total=total)
    st.started_ts = started
    st.finished_ts = finished
    return st


# ================================================================ ItemState
class TestItemState:
    def test_defaults_and_to_dict(self):
        it = pg.ItemState(key="shot_001")
        assert it.status == "pending" and it.elapsed == 0.0
        assert it.to_dict() == {
            "key": "shot_001",
            "label": "shot_001",      # 没传 label 时回退到 key
            "status": "pending",
            "elapsed": 0.0,
            "cost": 0.0,
            "error": "",
            "detail": {},
            "logs": [],
        }

    def test_elapsed_uses_finished_or_now(self, clock):
        it = pg.ItemState(key="a", started_ts=1000.0)
        clock.now = 1012.5
        assert it.elapsed == 12.5
        it.finished_ts = 1004.25
        assert it.elapsed == 4.25
        it.started_ts = 0.0
        assert it.elapsed == 0.0       # 未开始永远是 0

    def test_to_dict_rounds_cost_and_keeps_last_20_logs(self):
        it = pg.ItemState(key="a", label="标签", status="done", cost=1.23456, error="err")
        it.detail = {"seed": 42}
        it.logs = [f"l{i}" for i in range(25)]
        d = it.to_dict()
        assert d["label"] == "标签"
        assert d["cost"] == 1.2346
        assert d["error"] == "err"
        assert d["detail"] == {"seed": 42}
        assert d["logs"] == [f"l{i}" for i in range(5, 25)]


# ================================================================ StageState
class TestStageState:
    def test_counts(self):
        st = pg.StageState(name="image")
        st.items = {
            "a": _item("a", "pending"),
            "b": _item("b", "running"),
            "c": _item("c", "done"),
            "d": _item("d", "failed"),
            "e": _item("e", "skipped"),
        }
        assert st.counts() == {"pending": 1, "running": 1, "done": 1,
                               "failed": 1, "skipped": 1}
        # 非标准状态也要计数，避免界面统计丢项
        st.items["f"] = _item("f", "weird")
        assert st.counts()["weird"] == 1

    def test_elapsed(self, clock):
        assert _stage(started=1000.0, finished=1005.5).elapsed == 5.5
        st = _stage(started=1000.0)
        clock.now = 1002.25
        assert st.elapsed == 2.25
        assert _stage().elapsed == 0.0

    def test_to_dict_counts_percent_and_eta(self, clock):
        clock.now = 1000.0
        st = _stage(total=4, status="running", started=1000.0)
        st.cost = 1.23456
        st.items = {
            "a": _item("a", "done", 100, 110),       # 10 秒
            "b": _item("b", "done", 200, 230),       # 30 秒
            "c": _item("c", "skipped", 300, 312),    # 12 秒
            "d": _item("d", "running", 400, 0),
        }
        d = st.to_dict()
        assert d["name"] == "image" and d["status"] == "running"
        assert d["elapsed"] == 0.0
        assert d["cost"] == 1.2346
        assert d["total"] == 4
        assert d["counts"]["done"] == 2 and d["counts"]["skipped"] == 1
        assert d["done"] == 3 and d["percent"] == 75.0
        # 已完成 3 项平均 (10+30+12)/3≈17.33，剩 1 项 → 17.3
        assert d["eta_sec"] == 17.3
        assert set(d["items"]) == {"a", "b", "c", "d"}
        assert d["items"]["a"]["elapsed"] == 10.0

    def test_total_falls_back_to_item_count(self, clock):
        clock.now = 0.0
        st = pg.StageState(name="s")
        st.items = {"a": _item("a", "done", 10, 20), "b": _item("b", "pending")}
        d = st.to_dict()
        assert d["total"] == 2 and d["done"] == 1 and d["percent"] == 50.0
        assert d["eta_sec"] == 10.0      # 剩 1 项 × 平均 10 秒

    def test_empty_stage_has_zero_percent_and_no_eta(self, clock):
        clock.now = 0.0
        d = pg.StageState(name="s").to_dict()
        assert d["total"] == 0 and d["percent"] == 0.0 and d["eta_sec"] is None

    def test_eta_zero_when_all_done(self, clock):
        st = _stage(total=2)
        st.items = {"a": _item("a", "done", 100, 110),
                    "b": _item("b", "skipped", 200, 220)}
        assert st._eta() == 0

    def test_eta_ignores_zero_elapsed_and_unfinished(self, clock):
        clock.now = 1000.0
        st = _stage(total=2)
        st.items = {
            "a": _item("a", "done", 100, 100),       # 耗时为 0 不参与平均
            "b": _item("b", "running", 50, 0),
            "c": _item("c", "pending"),
        }
        assert st._eta() is None
        # 只有 skipped 且耗时 > 0 时也算已完成项
        st.items = {"a": _item("a", "skipped", 100, 112), "b": _item("b", "pending")}
        assert st._eta() == 12.0


# ================================================================ JobState
class TestJobState:
    def test_elapsed(self, clock):
        assert pg.JobState(job_id="j", started_ts=1000.0, finished_ts=1005.5).elapsed == 5.5
        j = pg.JobState(job_id="j", started_ts=1000.0)
        clock.now = 1001.5
        assert j.elapsed == 1.5
        assert pg.JobState(job_id="j").elapsed == 0.0

    def test_current_none_when_no_running_stage(self, clock):
        j = pg.JobState(job_id="j")
        assert j.current() is None
        j.stages["image"] = _stage("image", status="done", started=1000.0)
        assert j.current() is None

    def test_current_running_stage_without_running_item(self, clock):
        j = pg.JobState(job_id="j")
        j.stages["image"] = _stage("image", status="running", started=1000.0)
        clock.now = 1004.0
        assert j.current() == {"stage": "image", "item": "", "elapsed": 4.0}

    @pytest.mark.parametrize("label,expected_item", [
        ("", "shot_02"),          # 没 label 时回退到 item key
        ("第二镜", "第二镜"),
    ])
    def test_current_running_item(self, clock, label, expected_item):
        j = pg.JobState(job_id="j")
        st = _stage("image", status="running", started=1000.0)
        st.items = {
            "shot_01": _item("shot_01", "done", 900, 905),
            "shot_02": _item("shot_02", "running", 1000, 0, label=label),
            "shot_03": _item("shot_03", "running", 1000, 0, label="后面的"),
        }
        j.stages["image"] = st
        clock.now = 1007.0
        # 只报第一个 running 的细项
        assert j.current() == {"stage": "image", "item": expected_item,
                               "item_key": "shot_02", "elapsed": 7.0}

    def test_overall_sums_and_eta(self, clock):
        clock.now = 1010.0
        j = pg.JobState(job_id="j", started_ts=1000.0, finished_ts=1010.0, cost=1.23456)
        s1 = _stage("image", total=4, status="running", started=1000.0)
        s1.items = {
            "a": _item("a", "done", 100, 110),
            "b": _item("b", "skipped", 200, 220),
            "c": _item("c", "running", 300, 0),
            "d": _item("d", "pending"),
        }
        s2 = _stage("audio", status="done", started=1000.0, finished=1005.0)
        s2.items = {"e": _item("e", "done", 100, 106)}
        j.stages = {"image": s1, "audio": s2}
        assert j.overall() == {
            "total": 5,           # 4 + 回退到细项数的 1
            "done": 3,            # image: done 1 + skipped 1；audio: done 1
            "percent": 60.0,
            "eta_sec": 30.0,      # image 平均 15 秒 × 剩 2 项；audio 剩余 0
            "elapsed": 10.0,
            "cost": 1.2346,
        }

    def test_overall_eta_none_when_any_stage_unestimable(self, clock):
        clock.now = 1000.0
        j = pg.JobState(job_id="j")
        s1 = _stage("image", total=2)
        s1.items = {"a": _item("a", "done", 100, 110), "b": _item("b", "pending")}
        s2 = _stage("audio", total=2)
        s2.items = {"c": _item("c", "pending"), "d": _item("d", "pending")}
        j.stages = {"image": s1, "audio": s2}
        # 只要有一个阶段估不出来，总 ETA 就不该给出误导性的数字
        assert j.overall()["eta_sec"] is None

    def test_overall_empty_job(self):
        out = pg.JobState(job_id="j").overall()
        assert out == {"total": 0, "done": 0, "percent": 0.0,
                       "eta_sec": 0, "elapsed": 0.0, "cost": 0.0}

    def test_to_dict_truncates_recent_logs_and_optional_items(self, clock):
        clock.now = 1010.0
        j = pg.JobState(job_id="j", status="running", started_ts=1000.0, cost=1.23456)
        st = _stage("image", total=1, status="running", started=1000.0)
        st.items = {"a": _item("a", "running", 1000, 0)}
        j.stages = {"image": st}
        j.recent_logs = [f"l{i}" for i in range(210)]
        d = j.to_dict()
        assert d["job_id"] == "j" and d["status"] == "running"
        assert d["elapsed"] == 10.0 and d["cost"] == 1.2346
        assert d["current"] == {"stage": "image", "item": "a",
                                "item_key": "a", "elapsed": 10.0}
        assert d["overall"]["total"] == 1
        assert d["recent_logs"] == [f"l{i}" for i in range(10, 210)]
        assert "items" in d["stages"]["image"]

        d2 = j.to_dict(include_items=False)
        assert "items" not in d2["stages"]["image"]
        assert d2["stages"]["image"]["name"] == "image"


# ================================================================ ProgressTracker：任务级
class TestTrackerJobs:
    def test_start_job_new_and_reuse(self, tracker, clock):
        j = tracker.start_job("j1", total_items=5)
        assert j.status == "running" and j.started_ts == 1000.0 and j.total_items == 5
        assert tracker.list_jobs() == ["j1"]

        st = tracker.start_stage("j1", "image", total=3)
        st.items["a"] = _item("a", "pending")
        clock.now = 2000.0
        j2 = tracker.start_job("j1", total_items=9)
        # 同一 job 重入时复用对象、保留已有阶段，只刷新运行状态与总数
        assert j2 is j and j2.total_items == 9 and j2.started_ts == 2000.0
        assert j2.stages["image"] is st and "a" in st.items

    def test_finish_job(self, tracker, clock):
        assert tracker.finish_job("missing") is None
        j = tracker.start_job("ok")
        clock.now = 1005.0
        assert tracker.finish_job("ok") is None
        assert j.status == "done" and j.finished_ts == 1005.0 and j.error == ""

        j2 = tracker.start_job("bad")
        clock.now = 1010.0
        tracker.finish_job("bad", ok=False, error="炸了")
        assert j2.status == "failed" and j2.error == "炸了" and j2.finished_ts == 1010.0
        # 空 error 不覆盖已有错误信息
        clock.now = 1015.0
        tracker.finish_job("bad", ok=False, error="")
        assert j2.error == "炸了" and j2.finished_ts == 1015.0

    def test_drop_and_list_jobs(self, tracker):
        tracker.start_job("a")
        tracker.start_job("b")
        assert tracker.list_jobs() == ["a", "b"]      # 保持插入顺序
        tracker.drop("a")
        assert tracker.list_jobs() == ["b"]
        tracker.drop("never-existed")                 # 删除不存在的 job 不应报错
        assert tracker.list_jobs() == ["b"]


# ================================================================ ProgressTracker：日志
class TestTrackerLog:
    def test_log_ignores_missing_job(self, tracker):
        tracker.log("missing", "hi")
        assert tracker._jobs == {}

    def test_log_writes_job_and_matching_item(self, tracker, clock):
        tracker.start_job("j")
        tracker.start_stage("j", "image")
        tracker.start_item("j", "image", "shot_01")
        tracker.log("j", "开始")
        tracker.log("j", "细节", "image", "shot_01")
        j = tracker._jobs["j"]
        assert j.recent_logs == ["[12:00:00] 开始", "[12:00:00] 细节"]
        it = j.stages["image"].items["shot_01"]
        assert it.logs == ["[12:00:00] 细节"]

        # 阶段/细项不存在时只写 job 日志，不能崩也不能误写
        tracker.log("j", "未知阶段", "nope", "shot_01")
        tracker.log("j", "未知细项", "image", "shot_02")
        tracker.log("j", "缺细项", "image", None)
        tracker.log("j", "缺阶段", None, "shot_01")
        assert len(j.recent_logs) == 6
        assert it.logs == ["[12:00:00] 细节"]

    def test_job_logs_trim_at_double_limit(self, tracker, clock):
        tracker.start_job("j")
        for i in range(1, 402):
            tracker.log("j", f"m{i}")
        logs = tracker._jobs["j"].recent_logs
        # 超过 MAX_RECENT_LOGS*2 时一次性裁到最近 MAX_RECENT_LOGS 条
        assert len(logs) == 200
        assert logs[0] == "[12:00:00] m202"
        assert logs[-1] == "[12:00:00] m401"

    def test_item_logs_trim_at_double_limit(self, tracker, clock):
        tracker.start_job("j")
        tracker.start_stage("j", "image")
        tracker.start_item("j", "image", "shot_01")
        for i in range(1, 42):
            tracker.log("j", f"l{i}", "image", "shot_01")
        it = tracker._jobs["j"].stages["image"].items["shot_01"]
        assert len(it.logs) == 20
        assert it.logs[0] == "[12:00:00] l22"
        assert it.logs[-1] == "[12:00:00] l41"

    def test_concurrent_logs_are_not_lost(self, tracker, clock):
        tracker.start_job("j")

        def worker(base):
            for i in range(50):
                tracker.log("j", f"{base}-{i}")

        threads = [threading.Thread(target=worker, args=(b,)) for b in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        # 4×50=200 条未到裁切阈值，锁生效时一条都不能丢
        assert len(tracker._jobs["j"].recent_logs) == 200


# ================================================================ ProgressTracker：阶段级
class TestTrackerStages:
    def test_start_stage_creates_missing_job(self, tracker, clock):
        st = tracker.start_stage("ghost", "image", total=2)
        j = tracker._jobs["ghost"]
        assert j.job_id == "ghost" and j.status == "pending" and j.total_items == 0
        assert j.stages["image"] is st
        assert st.status == "running" and st.started_ts == 1000.0 and st.total == 2

    def test_start_stage_reuses_and_keeps_total(self, tracker, clock):
        tracker.start_job("j")
        st = tracker.start_stage("j", "image", total=3)
        st.items["a"] = _item("a", "done")
        st.status = "done"
        clock.now = 1100.0
        st2 = tracker.start_stage("j", "image", total=0)
        assert st2 is st and st.status == "running" and st.started_ts == 1100.0
        # total=0 表示没传，沿用旧总数；细项也不能被清掉
        assert st.total == 3 and "a" in st.items
        st3 = tracker.start_stage("j", "image", total=7)
        assert st3 is st and st.total == 7

    def test_finish_stage(self, tracker, clock):
        assert tracker.finish_stage("missing", "image") is None
        tracker.start_job("j")
        assert tracker.finish_stage("j", "nope") is None
        st = tracker.start_stage("j", "image")
        clock.now = 1005.0
        tracker.finish_stage("j", "image")
        assert st.status == "done" and st.finished_ts == 1005.0 and st.error == ""
        clock.now = 1006.0
        tracker.finish_stage("j", "image", ok=False, error="出图失败")
        assert st.status == "failed" and st.error == "出图失败" and st.finished_ts == 1006.0
        # 空 error 不覆盖旧错误
        clock.now = 1007.0
        tracker.finish_stage("j", "image", ok=False, error="")
        assert st.error == "出图失败" and st.finished_ts == 1007.0


# ================================================================ ProgressTracker：细项级
class TestTrackerItems:
    def test_ensure_item(self, tracker, clock):
        assert tracker.ensure_item("nope", "image", "a") is None
        tracker.start_job("j")
        assert tracker.ensure_item("j", "nope", "a") is None
        tracker.start_stage("j", "image")
        it = tracker.ensure_item("j", "image", "shot_01")
        assert it.key == "shot_01" and it.label == "shot_01"
        assert it.status == "pending" and it.started_ts == 0.0

        # 已存在时传 label 会更新显示名，不传则保留
        again = tracker.ensure_item("j", "image", "shot_01", label="第一镜")
        assert again is it and it.label == "第一镜"
        tracker.ensure_item("j", "image", "shot_01")
        assert it.label == "第一镜"

    def test_start_item(self, tracker, clock):
        assert tracker.start_item("nope", "image", "a") is None
        tracker.start_job("j")
        assert tracker.start_item("j", "nope", "a") is None
        tracker.start_stage("j", "image")

        it = tracker.start_item("j", "image", "shot_01", label="第一镜")
        assert it.status == "running" and it.started_ts == 1000.0 and it.label == "第一镜"
        clock.now = 1050.0
        it2 = tracker.start_item("j", "image", "shot_01")
        assert it2 is it and it.status == "running" and it.started_ts == 1050.0
        assert it.label == "第一镜"

    def test_finish_item_accumulates_cost_and_detail(self, tracker, clock):
        tracker.start_job("j")
        tracker.start_stage("j", "image")
        tracker.start_item("j", "image", "a", label="镜A")
        clock.now = 1003.0
        tracker.finish_item("j", "image", "a", ok=True, cost=0.5, elapsed=2.5,
                            detail={"seed": 42})
        it = tracker._jobs["j"].stages["image"].items["a"]
        assert it.status == "done" and it.finished_ts == 1003.0
        assert it.elapsed == 2.5                    # 用传入耗时校准开始时间
        assert it.cost == 0.5 and it.detail == {"seed": 42} and it.error == ""
        st = tracker._jobs["j"].stages["image"]
        assert st.cost == 0.5 and tracker._jobs["j"].cost == 0.5

        # 细项不存在时补建：没有 started_ts，elapsed 参数不生效；cost=None 当 0
        tracker.finish_item("j", "image", "b", ok=False, cost=None,
                            elapsed=5.0, error="炸了")
        itb = st.items["b"]
        assert itb.status == "failed" and itb.error == "炸了"
        assert itb.started_ts == 0.0 and itb.elapsed == 0.0 and itb.cost == 0.0
        assert st.cost == 0.5 and tracker._jobs["j"].cost == 0.5

        clock.now = 1010.0
        tracker.finish_item("j", "image", "c", cost=1.25)
        assert st.items["c"].status == "done"
        assert st.cost == 1.75 and tracker._jobs["j"].cost == 1.75

    def test_finish_item_error_not_overwritten_by_empty(self, tracker, clock):
        tracker.start_job("j")
        tracker.start_stage("j", "image")
        tracker.start_item("j", "image", "a")
        clock.now = 1002.0
        tracker.finish_item("j", "image", "a", ok=False, error="第一次")
        clock.now = 1004.0
        tracker.finish_item("j", "image", "a", ok=False, error="")
        it = tracker._jobs["j"].stages["image"].items["a"]
        assert it.error == "第一次" and it.finished_ts == 1004.0

    def test_finish_item_missing_job_or_stage(self, tracker):
        tracker.finish_item("nope", "image", "a")
        tracker.start_job("j")
        tracker.finish_item("j", "nope", "a")
        assert tracker._jobs["j"].stages == {}

    def test_skip_item(self, tracker, clock):
        tracker.skip_item("nope", "image", "a")
        tracker.start_job("j")
        tracker.skip_item("j", "nope", "a")
        tracker.start_stage("j", "image")
        tracker.start_item("j", "image", "a", label="镜A")
        tracker.skip_item("j", "image", "a", reason="已完成")
        it = tracker._jobs["j"].stages["image"].items["a"]
        assert it.status == "skipped" and it.detail == {"skip_reason": "已完成"}
        assert it.label == "镜A"

        # 细项不存在时补建，label 为空但 to_dict 会回退到 key
        tracker.skip_item("j", "image", "b", reason="没有源文件")
        itb = tracker._jobs["j"].stages["image"].items["b"]
        assert itb.status == "skipped" and itb.label == ""
        assert itb.to_dict()["label"] == "b"
        assert itb.detail["skip_reason"] == "没有源文件"


# ================================================================ 查询与便捷上下文
class TestTrackerSnapshot:
    def test_snapshot_and_summary(self, tracker, clock):
        assert tracker.snapshot("nope") is None
        assert tracker.summary("nope") is None
        tracker.start_job("j", total_items=2)
        tracker.start_stage("j", "image", total=1)
        tracker.start_item("j", "image", "shot_001", label="第一镜")
        ck = tracker._jobs["j"].stages["image"].items["shot_001"]
        ck.started_ts = 1000.0
        clock.now = 1004.0
        tracker.finish_item("j", "image", "shot_001", cost=0.4, elapsed=4.0,
                            detail={"seed": 7})

        snap = tracker.snapshot("j")
        assert snap["job_id"] == "j" and snap["status"] == "running"
        assert snap["overall"]["total"] == 1 and snap["overall"]["done"] == 1
        item = snap["stages"]["image"]["items"]["shot_001"]
        assert item["label"] == "第一镜" and item["cost"] == 0.4
        assert item["detail"] == {"seed": 7} and item["elapsed"] == 4.0

        slim = tracker.snapshot("j", include_items=False)
        assert "items" not in slim["stages"]["image"]

        summary = tracker.summary("j")
        assert set(summary) == {"job_id", "status", "elapsed", "cost",
                                "current", "overall", "stages"}
        assert "items" not in summary["stages"]["image"]
        assert summary["overall"]["done"] == 1
        assert summary["stages"]["image"]["total"] == 1


class TestStageContext:
    def test_success_marks_stage_done(self, tracker, clock):
        tracker.start_job("j")
        clock.now = 1000.0
        with pg.StageContext("j", "image", total=3) as ctx:
            assert isinstance(ctx, pg.StageContext)
            assert tracker._jobs["j"].stages["image"].status == "running"
            clock.now = 1050.0
        st = tracker._jobs["j"].stages["image"]
        assert st.status == "done" and st.finished_ts == 1050.0
        assert st.total == 3 and st.elapsed == 50.0 and st.error == ""

    def test_exception_marks_stage_failed_and_propagates(self, tracker, clock):
        tracker.start_job("j")
        clock.now = 1000.0
        with pytest.raises(ValueError, match="boom"):
            with pg.StageContext("j", "image"):
                clock.now = 1002.0
                raise ValueError("boom")
        st = tracker._jobs["j"].stages["image"]
        assert st.status == "failed" and st.error == "boom"
        assert st.finished_ts == 1002.0 and st.elapsed == 2.0

    def test_missing_job_is_created_by_start_stage(self, tracker, clock):
        with pg.StageContext("ghost", "image"):
            pass
        j = tracker._jobs["ghost"]
        assert j.status == "pending" and j.stages["image"].status == "done"


class TestItemContext:
    def test_success_records_elapsed(self, tracker, clock):
        tracker.start_job("j")
        tracker.start_stage("j", "image")
        clock.now = 1000.0
        ctx = pg.ItemContext("j", "image", "shot_001", label="第一镜")
        with ctx as entered:
            assert entered is ctx
            clock.now = 1003.5
        item = tracker._jobs["j"].stages["image"].items["shot_001"]
        assert item.status == "done" and item.label == "第一镜"
        assert item.elapsed == 3.5 and item.error == "" and item.cost == 0.0

    def test_exception_marks_item_failed_and_truncates_error(self, tracker, clock):
        tracker.start_job("j")
        tracker.start_stage("j", "image")
        clock.now = 1000.0
        with pytest.raises(RuntimeError) as excinfo:
            with pg.ItemContext("j", "image", "shot_002"):
                clock.now = 1002.0
                raise RuntimeError("x" * 300)
        assert str(excinfo.value) == "x" * 300      # 原始异常要原样抛给调用方
        item = tracker._jobs["j"].stages["image"].items["shot_002"]
        assert item.status == "failed" and item.elapsed == 2.0
        assert item.error == "x" * 200              # 错误信息只留前 200 字符

    def test_missing_stage_is_noop(self, tracker, clock):
        tracker.start_job("j")
        clock.now = 1000.0
        with pg.ItemContext("j", "nope", "k"):
            clock.now = 1001.0
        assert tracker._jobs["j"].stages == {}

    def test_missing_job_is_noop(self, tracker, clock):
        clock.now = 1000.0
        with pg.ItemContext("ghost", "image", "k"):
            pass
        assert "ghost" not in tracker._jobs
