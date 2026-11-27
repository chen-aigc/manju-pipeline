# -*- coding: utf-8 -*-
"""熔断器测试。

背景：2026-11-26 火山账户被一次事故跑到欠费（一晚上 ¥9.6）。
熔断器就是为了防止「一次事故烧掉整个账户」——
同阶段连续失败 N 次、或者单阶段花费超过上限，就抛 CircuitOpen 停下来。

API 约定（看 circuit.py）：
    fail(reason)     累计失败，达到阈值 **直接抛** CircuitOpen
    success()        成功，连续失败计数归零
    add_cost(yuan)   累计花费（超上限不抛，由调用方自己查 opened）
    snapshot()       返回当前状态快照
"""
import pytest

from manju.core.circuit import CircuitBreaker, CircuitOpen


class TestConsecutiveFailures:
    def test_trips_after_max_fails(self):
        """连续失败到上限就熔断（抛异常）。"""
        cb = CircuitBreaker("出图", max_fails=3)
        cb.fail("第一次")
        cb.fail("第二次")
        assert not cb.opened            # 才 2 次，还没到
        with pytest.raises(CircuitOpen):
            cb.fail("第三次")           # 第 3 次触发熔断
        assert cb.opened

    def test_success_resets_counter(self):
        """中间成功一次，连续失败计数归零。"""
        cb = CircuitBreaker("出图", max_fails=3)
        cb.fail("a")
        cb.fail("b")
        cb.success()                    # 成功后计数清零
        cb.fail("c")
        cb.fail("d")
        assert not cb.opened            # 只连续失败 2 次

    def test_no_trip_before_threshold(self):
        """没到阈值不抛异常。"""
        cb = CircuitBreaker("出图", max_fails=5)
        for i in range(4):
            cb.fail("第 %d 次" % i)     # 不该抛
        assert not cb.opened


class TestCostCap:
    def test_opened_after_cost_cap(self):
        """花费超上限时抛 CircuitOpen（和 fail 一样直接抛）。"""
        cb = CircuitBreaker("出图", max_cost_yuan=10.0)
        cb.add_cost(4.0)
        assert not cb.opened
        with pytest.raises(CircuitOpen):
            cb.add_cost(7.0)            # 累计 11，超 10
        assert cb.opened
        assert cb.snapshot()["reason"]

    def test_zero_cap_means_unlimited(self):
        cb = CircuitBreaker("出图", max_cost_yuan=0)
        cb.add_cost(9999)
        assert not cb.opened


class TestSnapshot:
    def test_snapshot_fields(self):
        cb = CircuitBreaker("视频", max_fails=5, max_cost_yuan=100)
        cb.fail("炸了")
        cb.add_cost(1.5)
        s = cb.snapshot()
        assert s["stage"] == "视频"
        assert s["fails"] == 1
        assert s["total_fails"] == 1
        assert s["cost_yuan"] == pytest.approx(1.5)
        assert s["max_fails"] == 5
        assert s["max_cost_yuan"] == 100
        assert s["opened"] is False
        assert s["last_error"] == "炸了"

    def test_reason_only_on_trip(self):
        """reason 只在熔断时才有值。"""
        cb = CircuitBreaker("出图", max_fails=2)
        cb.fail("普通失败")
        assert cb.snapshot()["reason"] == ""
        with pytest.raises(CircuitOpen):
            cb.fail("第二次失败")
        assert cb.snapshot()["reason"] != ""

    def test_last_error_always_set(self):
        """last_error 每次失败都记，不只是熔断时。"""
        cb = CircuitBreaker("出图", max_fails=5)
        cb.fail("第一次")
        assert cb.snapshot()["last_error"] == "第一次"
        cb.fail("第二次")
        assert cb.snapshot()["last_error"] == "第二次"


class TestDefaults:
    def test_default_max_fails_from_config(self):
        """不传参数时用配置里的默认值。"""
        cb = CircuitBreaker("出图")
        assert cb.snapshot()["max_fails"] >= 1

    def test_isolated_between_stages(self):
        """两个阶段的熔断互不影响。"""
        img = CircuitBreaker("出图", max_fails=1)
        vid = CircuitBreaker("视频", max_fails=1)
        with pytest.raises(CircuitOpen):
            img.fail("图挂了")
        assert img.opened
        assert not vid.opened


class TestCircuitOpenException:
    def test_exception_carries_reason(self):
        cb = CircuitBreaker("出图", max_fails=1)
        try:
            cb.fail("密钥失效")
        except CircuitOpen as exc:
            assert "出图" in str(exc)
            assert "密钥失效" in str(exc)
        else:
            pytest.fail("应该抛 CircuitOpen")

    def test_exception_is_runtime_error(self):
        """CircuitOpen 继承 RuntimeError，调用方可以用通用方式接。"""
        assert issubclass(CircuitOpen, RuntimeError)
