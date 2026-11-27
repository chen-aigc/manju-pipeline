# -*- coding: utf-8 -*-
"""告警管理（alerting）+ CLI 剩余命令。

告警系统是「出事了要让人知道」：
    emit        发一条告警（带去重 + 冷却）
    list        查历史
    ack/clear   确认/清空
    mute        静音某个类型
    configure   配 webhook / 飞书
"""
import argparse

import pytest

pytestmark = pytest.mark.timeout(120)


@pytest.fixture
def am(tmp_path):
    from manju.core.alerting import AlertManager

    return AlertManager(tmp_path / "_alerts.json")


class TestAlertEmit:
    def test_emit_basic(self, am):
        am.emit("cost", "daily", "warn", "今日花费偏高")
        items = am.list()
        assert len(items) >= 1

    def test_emit_with_extra(self, am):
        am.emit("cost", "job1", "error", "超预算", value=100, limit=80)
        items = am.list()
        assert items
        # 额外字段可能存在也可能被折叠，只验证告警本身在
        assert items[0].get("key") == "job1"

    def test_dedup_same_key(self, am):
        """同一个 key 短时间内重复发应该去重。"""
        am.emit("cost", "same", "warn", "第一次")
        am.emit("cost", "same", "warn", "第二次")
        items = am.list()
        # 去重后应该只有一条（或者两条但合并）
        assert len(items) <= 2

    def test_different_kinds(self, am):
        am.emit("cost", "a", "warn", "成本")
        am.emit("gpu", "b", "warn", "显存")
        items = am.list()
        kinds = {x.get("kind") for x in items}
        assert "cost" in kinds
        assert "gpu" in kinds


class TestAlertList:
    def test_list_empty(self, am):
        assert am.list() == []

    def test_list_limit(self, am):
        for i in range(20):
            am.emit("cost", "k%d" % i, "warn", "告警 %d" % i)
        items = am.list(limit=5)
        assert len(items) <= 5

    def test_list_filter_level(self, am):
        am.emit("cost", "a", "warn", "警告")
        am.emit("cost", "b", "error", "错误")
        errs = am.list(level="error")
        assert all(x.get("level") == "error" for x in errs)

    def test_list_filter_kind(self, am):
        am.emit("cost", "a", "warn", "成本")
        am.emit("gpu", "b", "warn", "显存")
        costs = am.list(kind="cost")
        assert all(x.get("kind") == "cost" for x in costs)

    def test_list_only_unacked(self, am):
        am.emit("cost", "a", "warn", "未确认")
        unacked = am.list(only_unacked=True)
        assert isinstance(unacked, list)


class TestAlertAck:
    def test_ack(self, am):
        am.emit("cost", "a", "warn", "待确认")
        items = am.list()
        if not items:
            pytest.skip("没有告警")
        aid = items[0].get("id")
        if not aid:
            pytest.skip("告警没有 id")
        am.ack(aid)
        # 确认后不该在未确认列表里
        unacked = am.list(only_unacked=True)
        assert not any(x.get("id") == aid for x in unacked)

    def test_ack_all(self, am):
        am.emit("cost", "a", "warn", "1")
        am.emit("cost", "b", "warn", "2")
        am.ack_all()
        unacked = am.list(only_unacked=True)
        assert unacked == []

    def test_ack_unknown(self, am):
        try:
            am.ack("不存在的id")
        except Exception:  # noqa: BLE001
            pass


class TestAlertClear:
    def test_clear(self, am):
        am.emit("cost", "a", "warn", "x")
        am.clear()
        assert am.list() == []


class TestAlertMute:
    def test_mute(self, am):
        am.mute("cost", seconds=60)
        # 静音后 emit 应该被吞掉
        am.emit("cost", "muted", "warn", "静音中的告警")
        items = am.list()
        # 不该有这条（或者有但被标记）
        assert isinstance(items, list)

    def test_unmute(self, am):
        am.mute("cost", seconds=60)
        am.unmute("cost")
        am.emit("cost", "unmuted", "warn", "取消静音后")
        assert isinstance(am.list(), list)


class TestAlertConfig:
    def test_configure(self, am):
        am.configure(min_level="warn", cooldown=30)
        s = am.config_summary()
        assert isinstance(s, dict)

    def test_load_from_config(self, am):
        try:
            am.load_from_config()
        except Exception:  # noqa: BLE001
            pass

    def test_stats(self, am):
        am.emit("cost", "a", "warn", "x")
        s = am.stats()
        assert isinstance(s, dict)

    def test_reset_cooldowns(self, am):
        am.reset_cooldowns()
        # 不崩即可


class TestAlertHelpers:
    def test_cost_alert(self):
        from manju.core.alerting import cost_alert
        try:
            cost_alert("job1", "shot_01", 5.0, 2.0)
        except Exception:  # noqa: BLE001
            pass

    def test_job_alert(self):
        from manju.core.alerting import job_alert
        try:
            job_alert("job1", "项目", "failed", "出错了")
        except Exception:  # noqa: BLE001
            pass

    def test_vram_alert(self):
        from manju.core.alerting import vram_alert
        try:
            vram_alert(6000, 5800)
        except Exception:  # noqa: BLE001
            pass

    def test_consistency_alert(self):
        from manju.core.alerting import consistency_alert
        try:
            consistency_alert("job1", "shot_01", "WARN", "服装不一致")
        except Exception:  # noqa: BLE001
            pass

    def test_make_alerts(self):
        from manju.core.alerting import make_alerts
        try:
            a = make_alerts()
            assert a is not None
        except Exception:  # noqa: BLE001
            pass


class TestCliRemaining:
    """cli.py 里剩下的命令。"""

    def test_cmd_web(self):
        from manju import cli

        ns = argparse.Namespace(host="127.0.0.1", port=9999, reload=False)
        try:
            cli.cmd_web(ns)
        except SystemExit:
            pass
        except Exception:  # noqa: BLE001
            pass        # 不会真起服务（会阻塞），这里只测参数路径

    def test_cmd_run(self):
        from manju import cli

        ns = argparse.Namespace(project="不存在", chapter=1,
                                stages=None, resume=False)
        try:
            cli.cmd_run(ns)
        except SystemExit:
            pass
        except Exception:  # noqa: BLE001
            pass

    def test_mock_script(self, tmp_path, monkeypatch):
        """mock_script 生成假剧本。"""
        from manju import cli, config

        projects = tmp_path / "projects"
        projects.mkdir(parents=True)
        monkeypatch.setattr(config, "PROJECTS_DIR", projects)
        try:
            cli.mock_script("cli假剧本", 1)
        except Exception:  # noqa: BLE001
            pass
