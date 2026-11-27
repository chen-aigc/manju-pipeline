# -*- coding: utf-8 -*-
"""成本单位换算测试。

这是整个项目最容易错的地方：项目里有两套金额单位
    丝（si）    1 元 = 10,000 丝
    微元（micro）1 元 = 1,000,000 微元
所以 1 丝 = 100 微元。

实测曾经把 `si * 10000` 当成微元，导致所有走编排器的账虚高 100 倍
（豆包出图 ¥0.2/张 记成 ¥20/张，一集 40 张从 ¥8 记成 ¥800）。
这组测试就是为了防它再犯。
"""
import pytest

from manju.core.cost import Cost, SI_PER_YUAN, to_si, to_yuan


class TestUnitConversion:
    def test_si_per_yuan(self):
        """1 元 = 10000 丝。"""
        assert SI_PER_YUAN == 10000
        assert to_si(1) == 10000
        assert to_si(0.5) == 5000
        assert to_si(0.01) == 100

    def test_to_yuan(self):
        """丝换回元。"""
        assert float(to_yuan(10000)) == pytest.approx(1.0)
        assert float(to_yuan(100)) == pytest.approx(0.01)
        assert float(to_yuan(0)) == 0

    def test_yuan_to_micro(self):
        """1 元 = 1,000,000 微元；1 丝 = 100 微元。

        这是历史上出过错的那条换算。
        """
        assert to_si(1) * 100 == 1_000_000, "1 元应等于 100 万微元"
        assert to_si(0.2) * 100 == 200_000, "¥0.2 应等于 20 万微元"
        # 反例：历史上写成 si * 10000，会虚高 100 倍
        assert to_si(0.2) * 10000 != 200_000


class TestCostClass:
    def test_zero(self):
        c = Cost.zero()
        assert c.is_known
        assert c.amount_si == 0
        assert float(c.yuan) == pytest.approx(0.0)

    def test_known_amount(self):
        """豆包出图 ¥0.2 一张。"""
        c = Cost.from_price("0.20", 1)
        assert c.is_known
        assert c.amount_si == 2000          # 0.2 * 10000
        assert float(c.yuan) == pytest.approx(0.2)

    def test_unknown_gives_range(self):
        c = Cost.unknown(est_min_si=1000, est_max_si=3000)
        assert not c.is_known
        assert c.est_min_si == 1000
        assert c.est_max_si == 3000

    def test_unknown_defaults_to_zero_range(self):
        """未知成本不给区间时默认 0~0，不能是 None。"""
        c = Cost.unknown()
        assert c.est_min_si == 0
        assert c.est_max_si == 0


class TestCostAggregation:
    """多个镜头加起来不能有浮点漂移。"""

    def test_sum_of_40_images(self):
        """40 张豆包出图（¥0.2 一张）= ¥8.00。"""
        costs = [Cost.from_price("0.20", 1) for _ in range(40)]
        total_si = sum(c.amount_si for c in costs)
        assert total_si == 80000
        assert float(to_yuan(total_si)) == pytest.approx(8.0)

    def test_sum_of_many_small_amounts(self):
        """100 次 ¥0.01 应该正好 ¥1.00，不能有浮点漂移。

        这就是为什么全项目用「丝」做整数累计，而不是 float。
        """
        costs = [Cost.from_price("0.01", 1) for _ in range(100)]
        total_si = sum(c.amount_si for c in costs)
        assert total_si == 10000
        assert float(to_yuan(total_si)) == pytest.approx(1.0)


class TestCostSource:
    """成本来源要能区分（API 返回值 / 单价估算 / 未知）。"""

    def test_sources_are_distinct(self):
        from manju.core.cost import CostSource

        assert CostSource.UNIT_PRICE != CostSource.API_RETURN
        assert CostSource.UNKNOWN.value == "unknown"

    def test_api_return_source(self):
        from manju.core.cost import CostSource

        c = Cost.from_api(1234)
        assert c.is_known
        assert c.amount_si == 1234
        assert c.source == CostSource.API_RETURN
