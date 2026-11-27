# -*- coding: utf-8 -*-
"""修 plugins/monitor.py 的跨线程调用栈串台。

问题：
    class _CallContext:
        stack = []          # 类属性 —— 所有线程共享同一个 list

    wrapper 里 push/pop 用的是这个共享栈。并发时：
        线程 A 进入 → [A]
        线程 B 进入 → [A, B]
        线程 A 退出 → pop() 弹出的是 B  ← 弹错了
        线程 B 退出 → pop() 弹出 A
    结果 current() 拿到的上下文是错的，而且深度不同时可能 pop 空列表。

    虽然它主要用于日志前缀和嵌套检测（不崩），但错乱之后日志会张冠李戴。

修法：改用 threading.local，每个线程一个独立的栈。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\src\manju\plugins\monitor.py")
t = P.read_text(encoding="utf-8")
n = 0

# ---------- 1. 改类定义 ----------
OLD = '''# ---------------------------------------------------------------- 当前调用栈
class _CallContext:
    """记录当前正在执行的插件调用（给嵌套调用用）。"""
    stack = []

    @classmethod
    def current(cls):
        return cls.stack[-1] if cls.stack else None'''

NEW = '''# ---------------------------------------------------------------- 当前调用栈
class _CallContext:
    """记录当前正在执行的插件调用（给嵌套调用用）。

    为什么用 threading.local 而不是类属性 list：
        类属性是所有线程共享的。两个线程同时调插件时，push/pop 会交错——
        A 线程的 pop 弹掉的是 B 线程压进去的帧，current() 拿到错的上下文；
        并发深度不一致时还可能 pop 到空列表直接 IndexError。
        每个线程一份独立栈就没这个问题。
    """
    _local = threading.local()

    @classmethod
    def _stack(cls):
        if not hasattr(cls._local, "stack"):
            cls._local.stack = []
        return cls._local.stack

    @classmethod
    def current(cls):
        s = cls._stack()
        return s[-1] if s else None

    @classmethod
    def push(cls, call):
        cls._stack().append(call)

    @classmethod
    def pop(cls):
        s = cls._stack()
        return s.pop() if s else None'''

if "threading.local()" in t and "_CallContext._stack" in t:
    print("  ⏭ 已经改过")
elif OLD in t:
    t = t.replace(OLD, NEW, 1)
    n += 1
    print("  ✅ 类定义改成 threading.local")
else:
    print("  ❌ 类定义没匹配到")

# ---------- 2. 替换所有 push/pop 调用 ----------
c1 = t.count("_CallContext.stack.append(")
t = t.replace("_CallContext.stack.append(", "_CallContext.push(")
c2 = t.count("_CallContext.stack.pop()")
t = t.replace("_CallContext.stack.pop()", "_CallContext.pop()")
n += c1 + c2
print("  ✅ append → push (%d 处), pop → _CallContext.pop (%d 处)" % (c1, c2))

# ---------- 3. 确保 import threading ----------
if "import threading" not in t:
    # 找一个 import 行插入
    lines = t.split("\n")
    for i, ln in enumerate(lines):
        if ln.startswith("import ") or ln.startswith("from "):
            lines.insert(i, "import threading")
            break
    t = "\n".join(lines)
    print("  ✅ 补 import threading")
else:
    print("  ⏭ threading 已导入")

P.write_text(t, encoding="utf-8")
print()
print("共改 %d 处" % n)

# 复查
left = t.count("_CallContext.stack")
print("残留 .stack 直接访问：%d 处" % left)
