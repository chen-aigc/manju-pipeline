# -*- coding: utf-8 -*-
"""熔断器：连续失败或花费超限时中止阶段，别把钱继续扔进去。

为什么需要：
    2026-11-26 的事故 —— 火山账户欠费后，任务没有停，
    继续对剩下的镜头一个个发起请求，47 次失败全部白跑。
    如果不是欠费而是"每次失败都还扣钱"的接口，损失会更大。

    现有机制只有「事后记账」，没有「事中止损」：
        账本记录花费  ←  事后
        预算告警      ←  事后，而且只提示
    缺的就是这个熔断。

三条规则：
    1. 连续失败 N 次 → 中止（默认 5）
       单个镜头偶发失败是正常的（模型抖动），但连续失败几乎一定意味着
       账号欠费、密钥失效、服务挂了 —— 这时候继续跑就是浪费。

    2. 单阶段花费超过上限 → 中止（默认 0 = 不限）
       防止参数配错导致"本想出 1 张图，结果跑了几百块"。

    3. 成功一次就把连续失败计数清零
       偶尔失败不算，必须是真的连着失败才触发。

为什么不在这里查余额：
    各平台的余额查询接口不统一（火山、OpenAI、硅基流动都不一样），
    而且很多要额外权限。本地记账 + 失败检测已经能覆盖绝大多数事故场景。
"""
from __future__ import annotations

import time
from typing import Optional

from .. import config


class CircuitOpen(RuntimeError):
    """熔断已触发，调用方应该中止当前阶段。"""

    def __init__(self, stage: str, reason: str):
        self.stage = stage
        self.reason = reason
        super().__init__("[熔断] %s：%s" % (stage, reason))


def _cfg(name, default):
    return getattr(config, name, default)


class CircuitBreaker:
    """一个阶段的熔断器。

    用法：
        cb = CircuitBreaker("出图")
        cb.success()            # 成功一次，清零连续失败
        cb.fail("余额不足")      # 失败一次，达到阈值抛 CircuitOpen
        cb.add_cost(0.2)        # 累加花费，超限抛 CircuitOpen
    """

    def __init__(self, stage: str,
                 max_fails: Optional[int] = None,
                 max_cost_yuan: Optional[float] = None):
        self.stage = stage
        self.max_fails = (int(_cfg("CIRCUIT_MAX_FAILS", 5))
                          if max_fails is None else int(max_fails))
        self.max_cost = (float(_cfg("CIRCUIT_MAX_COST_YUAN", 0))
                         if max_cost_yuan is None else float(max_cost_yuan))

        self.fails = 0            # 连续失败次数
        self.total_fails = 0      # 累计失败（仅统计用）
        self.cost = 0.0           # 本阶段累计花费（元）
        self.opened = False
        self.reason = ""          # 熔断原因（触发后才有）
        self.last_error = ""      # 最近一次失败原因（每次失败都更新）
        self.since = time.time()

    # ---------------- 状态更新 ----------------

    def success(self) -> None:
        """成功：清零连续失败计数。"""
        self.fails = 0

    def fail(self, reason: str = "") -> None:
        """失败：累计，达到阈值就抛 CircuitOpen。"""
        self.fails += 1
        self.total_fails += 1
        # 每次都记下最近一次失败原因：没触发熔断时也能在前端/日志里
        # 看到「刚才为什么失败」，不用等达到阈值才知道。
        if reason:
            self.last_error = reason[:200]
        if self.max_fails > 0 and self.fails >= self.max_fails:
            self.opened = True
            self.reason = ("连续失败 %d 次%s，已中止——"
                           "多半是账号欠费、密钥失效或服务不可用"
                           % (self.fails,
                              ("（最后一次：%s）" % reason[:60])
                              if reason else ""))
            raise CircuitOpen(self.stage, self.reason)

    def add_cost(self, yuan) -> None:
        """累加花费，超限就抛 CircuitOpen。"""
        try:
            self.cost += float(yuan or 0)
        except (TypeError, ValueError):
            return
        if self.max_cost > 0 and self.cost >= self.max_cost:
            self.opened = True
            self.reason = ("本阶段已花 ¥%.2f，超过上限 ¥%.2f，已中止"
                           % (self.cost, self.max_cost))
            raise CircuitOpen(self.stage, self.reason)

    # ---------------- 查询 ----------------

    def snapshot(self) -> dict:
        return {
            "stage": self.stage,
            "fails": self.fails,
            "total_fails": self.total_fails,
            "cost_yuan": round(self.cost, 4),
            "max_fails": self.max_fails,
            "max_cost_yuan": self.max_cost,
            "opened": self.opened,
            "reason": self.reason,
            "last_error": self.last_error,
            "elapsed": round(time.time() - self.since, 1),
        }
