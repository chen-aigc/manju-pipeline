# -*- coding: utf-8 -*-
"""usage_db 测试：记账、聚合、去重、字段清洗。

这是项目的核心账本，2026-11-26 做过一次大改造：
    原来 spend.json 和 usage.db 两本账，数字对不上（¥26.85 vs ¥14.12）。
    现在 usage.db 是唯一数据源，spend 的查询都从它聚合。
"""
import pytest

from manju.core import usage_db


class TestRecord:
    def test_record_basic(self, tmp_usage):
        usage_db.record(stage="image", provider="doubao",
                        cost_micro=200000, job_id="j1", shot=1)
        n = usage_db.query()
        # query 返回 (rows, total) 或 list，看实现
        rows = n[0] if isinstance(n, tuple) else n
        assert len(rows) >= 1

    def test_record_multiple(self, tmp_usage):
        for i in range(5):
            usage_db.record(stage="image", provider="doubao",
                            cost_micro=100000, job_id="j1", shot=i + 1)
        stats = usage_db.stats()
        assert stats["total"]["calls"] == 5
        assert stats["total"]["cost_yuan"] == pytest.approx(0.5)


class TestAggregation:
    def test_summary_by_job(self, tmp_usage):
        for stage, cost in [("image", 200000), ("video", 300000),
                            ("audio", 100000)]:
            usage_db.record(stage=stage, cost_micro=cost, job_id="j1")
        # 另一任务
        usage_db.record(stage="image", cost_micro=500000, job_id="j2")

        r = usage_db.summary_by_job("j1")
        assert r["total_yuan"] == pytest.approx(0.6)
        assert r["breakdown"]["image"] == pytest.approx(0.2)
        assert r["breakdown"]["video"] == pytest.approx(0.3)
        assert r["breakdown"]["audio"] == pytest.approx(0.1)

        r2 = usage_db.summary_by_job("j2")
        assert r2["total_yuan"] == pytest.approx(0.5)

    def test_summary_by_shot(self, tmp_usage):
        usage_db.record(stage="image", cost_micro=200000, job_id="j1", shot=1)
        usage_db.record(stage="video", cost_micro=300000, job_id="j1", shot=1)
        usage_db.record(stage="image", cost_micro=200000, job_id="j1", shot=2)

        r = usage_db.summary_by_shot("j1", 1)
        assert r["total_yuan"] == pytest.approx(0.5)
        assert r["breakdown"]["image"] == pytest.approx(0.2)
        assert r["breakdown"]["video"] == pytest.approx(0.3)

    def test_shot_totals_for_job(self, tmp_usage):
        usage_db.record(stage="image", cost_micro=200000, job_id="j1", shot=1)
        usage_db.record(stage="image", cost_micro=300000, job_id="j1", shot=2)
        totals = usage_db.shot_totals_for_job("j1")
        assert totals["shot_001"] == pytest.approx(0.2)
        assert totals["shot_002"] == pytest.approx(0.3)

    def test_distinct_jobs(self, tmp_usage):
        for jid in ("a", "b", "a"):
            usage_db.record(stage="image", cost_micro=1000, job_id=jid)
        jobs = usage_db.distinct_jobs()
        assert set(jobs) == {"a", "b"}

    def test_summary_by_day(self, tmp_usage):
        usage_db.record(stage="image", cost_micro=200000)
        usage_db.record(stage="image", cost_micro=300000)
        r = usage_db.summary_by_day(7)
        assert r["total"] == pytest.approx(0.5)
        assert r["today"] == pytest.approx(0.5)


class TestReportRemote:
    def test_insert_report(self, tmp_usage):
        r = usage_db.report_remote([{
            "node": "nodeB", "remote_id": "r1", "stage": "image",
            "cost_micro": 200000, "ts": "2026-01-01T00:00:00"}])
        assert r["ok"]
        assert r["inserted"] == 1
        assert r["skipped"] == 0

    def test_dedup_same_remote_id(self, tmp_usage):
        """同一个 (node, remote_id) 重复上报只入账一次。"""
        rec = [{"node": "nodeB", "remote_id": "r1", "stage": "image",
                "cost_micro": 200000, "ts": "2026-01-01T00:00:00"}]
        r1 = usage_db.report_remote(rec)
        r2 = usage_db.report_remote(rec)
        assert r1["inserted"] == 1
        assert r2["inserted"] == 0
        assert usage_db.stats()["total"]["calls"] == 1

    def test_skip_missing_node_or_id(self, tmp_usage):
        """没有 node 或 remote_id 的直接跳过。"""
        r = usage_db.report_remote([
            {"node": "", "remote_id": "r1", "cost_micro": 100},
            {"node": "n", "remote_id": "", "cost_micro": 100},
        ])
        assert r["skipped"] == 2
        assert r["inserted"] == 0

    def test_negative_cost_clamped(self, tmp_usage):
        """负数金额必须归零，不能让账变负。"""
        rec = [{"node": "evil", "remote_id": "neg",
                "cost_micro": -999999999, "ts": "2026-01-01T00:00:00"}]
        r = usage_db.report_remote(rec)
        assert r["inserted"] == 1
        assert usage_db.stats()["total"]["cost_yuan"] == 0

    def test_huge_cost_clamped(self, tmp_usage):
        """巨额金额必须夹到上限（¥1000）。"""
        rec = [{"node": "evil", "remote_id": "huge",
                "cost_micro": 10 ** 15, "ts": "2026-01-01T00:00:00"}]
        usage_db.report_remote(rec)
        cost = usage_db.stats()["total"]["cost_yuan"]
        assert 0 < cost <= 1000

    def test_long_string_truncated(self, tmp_usage):
        """超长字段必须截断，不能把数据库撑爆。"""
        rec = [{"node": "n", "remote_id": "long",
                "error": "A" * 100000,
                "ts": "2026-01-01T00:00:00"}]
        r = usage_db.report_remote(rec)
        assert r["inserted"] == 1
        assert r["sanitized"] >= 1


class TestStats:
    def test_stats_structure(self, tmp_usage):
        usage_db.record(stage="image", cost_micro=200000)
        s = usage_db.stats()
        assert "total" in s
        assert "by_stage" in s
        assert "by_provider" in s
        assert "by_node" in s
        assert isinstance(s["by_node"], list)

    def test_by_node_is_list_not_dict(self, tmp_usage):
        """by_node 是列表（历史上误当 dict 处理过）。"""
        usage_db.record(stage="image", cost_micro=1000)
        s = usage_db.stats()
        assert isinstance(s["by_node"], list)
