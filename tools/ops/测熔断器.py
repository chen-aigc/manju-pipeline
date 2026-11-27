# -*- coding: utf-8 -*-
"""熔断器测试：验证三条规则都按预期工作。"""
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"D:\deepseek文件区\manju\src")

from manju.core.circuit import CircuitBreaker, CircuitOpen

passed = 0
failed = 0


def check(label, cond, extra=""):
    global passed, failed
    if cond:
        passed += 1
        print("  ✅ %s" % label)
    else:
        failed += 1
        print("  ❌ %s  %s" % (label, extra))


print("=" * 62)
print("1. 连续失败触发熔断")
print("=" * 62)
cb = CircuitBreaker("测试", max_fails=3)
cb.success()
check("初始 fails=0", cb.fails == 0)
cb.fail("第一次")
check("失败 1 次不触发", not cb.opened and cb.fails == 1)
cb.fail("第二次")
check("失败 2 次不触发", not cb.opened and cb.fails == 2)
try:
    cb.fail("第三次")
    check("失败 3 次应该触发", False, "但没抛异常")
except CircuitOpen as e:
    check("失败 3 次触发熔断", True)
    check("原因里带阶段名", "测试" in str(e), str(e))
    check("原因里带最后错误", "第三次" in str(e), str(e))

print()
print("=" * 62)
print("2. 成功会清零连续失败")
print("=" * 62)
cb = CircuitBreaker("测试", max_fails=3)
cb.fail()
cb.fail()
check("连续 2 次失败后 fails=2", cb.fails == 2)
cb.success()
check("成功一次后 fails 归零", cb.fails == 0)
check("累计失败仍记录", cb.total_fails == 2, str(cb.total_fails))
# 再来两次不该触发（因为清零过）
cb.fail()
cb.fail()
check("清零后再失败 2 次仍不触发", not cb.opened)

print()
print("=" * 62)
print("3. 花费超限触发熔断")
print("=" * 62)
cb = CircuitBreaker("测试", max_cost_yuan=1.0)
cb.add_cost(0.2)
cb.add_cost(0.3)
check("累计 ¥0.5 未超限", not cb.opened and abs(cb.cost - 0.5) < 1e-9)
try:
    cb.add_cost(0.6)
    check("累计 ¥1.1 应该触发", False, "但没抛异常")
except CircuitOpen as e:
    check("累计 ¥1.1 触发熔断", True)
    check("原因里带金额", "1.10" in str(e), str(e))

print()
print("=" * 62)
print("4. 阈值设为 0 表示关闭保护")
print("=" * 62)
cb = CircuitBreaker("测试", max_fails=0, max_cost_yuan=0)
for _ in range(50):
    cb.fail()
cb.add_cost(99999)
check("max=0 时无限失败也不触发", not cb.opened)

print()
print("=" * 62)
print("5. 快照能看状态")
print("=" * 62)
cb = CircuitBreaker("出图", max_fails=5)
cb.success()
cb.fail("余额不足")
snap = cb.snapshot()
check("snapshot 有 stage", snap.get("stage") == "出图")
check("snapshot 有 fails", snap.get("fails") == 1)
check("snapshot 记录最近一次错误", snap.get("last_error") == "余额不足")
check("未熔断时 reason 为空", snap.get("reason") == "")
check("snapshot 有 elapsed", isinstance(snap.get("elapsed"), (int, float)))

print()
print("=" * 62)
print("6. 从配置读默认值")
print("=" * 62)
from manju import config
cb = CircuitBreaker("默认")
check("默认 max_fails 来自 config（%s）" % config.CIRCUIT_MAX_FAILS,
      cb.max_fails == config.CIRCUIT_MAX_FAILS, str(cb.max_fails))
check("默认 max_cost 来自 config（%s）" % config.CIRCUIT_MAX_COST_YUAN,
      cb.max_cost == config.CIRCUIT_MAX_COST_YUAN, str(cb.max_cost))

print()
print("=" * 62)
print("结果：通过 %d，失败 %d" % (passed, failed))
print("=" * 62)
sys.exit(0 if failed == 0 else 1)
