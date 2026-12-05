# -*- coding: utf-8 -*-
"""MySQL 镜像的兜底测试。

为什么不测「真的写进 MySQL」：
    单元测试要能在 CI / 别人机器上跑，那里没有 MySQL 实例。
    这里只覆盖「默认关闭时不产生任何副作用」和「降级路径不抛异常」；
    真正的端到端验证用 tools/ops/验证MySQL汇总链路.py（需要本机 MySQL）。
"""

from manju import config
from manju.core import usage_db


class TestDisabledByDefault:
    def test_配置项存在且默认关闭(self):
        """配置项必须存在且是布尔 —— 防止有人把它改成字符串 "1"/"0" 后判断全真。"""
        assert isinstance(config.USAGE_MYSQL, bool)

    def test_关闭时_health_报告未启用(self, monkeypatch):
        """默认关闭时健康检查只回 enabled:false，界面据此不显示 MySQL 区块。"""
        monkeypatch.setattr(config, "USAGE_MYSQL", False, raising=False)
        assert usage_db.mysql_health() == {"enabled": False}

    def test_关闭时_插入直接返回_False(self, monkeypatch):
        """关闭镜像时插入是纯空操作，不能去连库（否则单机用户也会卡 3 秒超时）。"""
        monkeypatch.setattr(config, "USAGE_MYSQL", False, raising=False)
        assert usage_db._mysql_insert({"ts": "2026-01-01T00:00:00"}) is False

    def test_关闭时_镜像本机记录不抛异常(self, monkeypatch):
        """镜像入口必须吞掉一切异常：记账失败不能拖垮跑任务（这是项目一贯原则）。"""
        monkeypatch.setattr(config, "USAGE_MYSQL", False, raising=False)
        usage_db._mirror_local("2026-01-01T00:00:00", stage="image", cost_micro=1000)

    def test_开启但连不上时不抛异常(self, monkeypatch):
        """这是最关键的降级路径：配了 MySQL 但库没起，记账不能挂。"""
        monkeypatch.setattr(config, "USAGE_MYSQL", True, raising=False)
        monkeypatch.setattr(config, "USAGE_MYSQL_PORT", 1, raising=False)  # 必定连不上
        monkeypatch.setattr(usage_db, "_MYSQL_CONN", None, raising=False)
        monkeypatch.setattr(usage_db, "_MYSQL_FAILED", False, raising=False)
        assert usage_db._mysql_insert({"ts": "2026-01-01T00:00:00"}) is False
        health = usage_db.mysql_health()
        assert health["enabled"] is True
        assert health["ok"] is False

    def test_record_在关闭镜像时照常记账(self, tmp_path, monkeypatch):
        """回归保护：加了镜像之后，原来的本地记账行为一点都不能变。"""
        monkeypatch.setattr(config, "USAGE_MYSQL", False, raising=False)
        monkeypatch.setattr(usage_db, "_DB_PATH", tmp_path / "t.db", raising=False)
        monkeypatch.setattr(usage_db, "_CONN", None, raising=False)
        usage_db.record(stage="image", provider="doubao", cost_micro=1000)
        rows = usage_db.query(limit=10)
        assert any(r.get("cost_micro") == 1000 for r in rows)
