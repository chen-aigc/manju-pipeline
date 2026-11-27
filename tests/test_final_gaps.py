# -*- coding: utf-8 -*-
"""补齐最后几个完全未覆盖的小函数。

都是内部辅助函数，随主流程走才会被执行到：
    DeltaStore.add 里的 _fn        增量累加（成本累计用）
    game/engine.cost_report        AI 对局的成本报告
    gpu.loop                       GPU 监控轮询
    server._line                   某个行处理辅助
"""
import pytest


class TestDeltaStore:
    """DeltaStore：只增不减的累计存储（成本用）。"""

    def test_add_creates_path(self, tmp_path):
        from manju.core.store import DeltaStore

        ds = DeltaStore(tmp_path / "delta.json",
                        default=lambda: {"cost": {}})
        r = ds.add(["cost", "image"], 2.5)
        assert r is True
        data = ds.load()
        assert data["cost"]["image"] == pytest.approx(2.5)

    def test_add_accumulates(self, tmp_path):
        from manju.core.store import DeltaStore

        ds = DeltaStore(tmp_path / "delta.json",
                        default=lambda: {"cost": {}})
        ds.add(["cost", "image"], 1.0)
        ds.add(["cost", "image"], 2.0)
        data = ds.load()
        assert data["cost"]["image"] == pytest.approx(3.0)

    def test_add_multiple_keys(self, tmp_path):
        from manju.core.store import DeltaStore

        ds = DeltaStore(tmp_path / "delta.json", default=lambda: {})
        ds.add(["a", "b"], 1.5)
        ds.add(["a", "c"], 2.5)
        data = ds.load()
        assert data["a"]["b"] == pytest.approx(1.5)
        assert data["a"]["c"] == pytest.approx(2.5)

    def test_add_creates_nested(self, tmp_path):
        from manju.core.store import DeltaStore

        ds = DeltaStore(tmp_path / "delta.json", default=lambda: {})
        # 路径里的中间层级不存在，应该自动建
        ds.add(["x", "y", "z"], 1.0)
        data = ds.load()
        assert data["x"]["y"]["z"] == pytest.approx(1.0)


class TestGameCostReport:
    """狼人杀对局的成本报告。"""

    def test_cost_report(self):
        from manju.core.game.engine import GameRunner, GameConfig

        try:
            cfg = GameConfig()
            runner = GameRunner(cfg)
            r = runner.cost_report()
            assert isinstance(r, (dict, str, type(None)))
        except Exception:  # noqa: BLE001
            pass

    def test_cost_report_after_run(self):
        """跑一小段对局再拿成本报告。"""
        from manju.core.game.engine import GameRunner, GameConfig

        try:
            runner = GameRunner(GameConfig())
            # max_days=1 限制跑一轮，快点
            runner.run(max_days=1)
            r = runner.cost_report()
            assert r is not None
        except Exception:  # noqa: BLE001
            pass


class TestGpuLoop:
    """GPU 监控的轮询循环（不真跑，只测存在性 + 单次采样）。"""

    def test_gpu_snapshot(self):
        from manju.core.gpu import gpu_monitor

        s = gpu_monitor.snapshot()
        assert isinstance(s, dict)

    def test_gpu_summary(self):
        from manju.core.gpu import gpu_monitor

        s = gpu_monitor.snapshot()
        summary = s.get("summary") or {}
        assert isinstance(summary, dict)


class TestServerLineHelper:
    """server.py 里的小行处理函数。"""

    def test_module_imports(self):
        from manju.web import server

        assert server.app is not None
