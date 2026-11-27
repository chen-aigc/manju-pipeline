# -*- coding: utf-8 -*-
"""扫并发风险：全局可变状态、绕过原子写的文件写入、线程共享。

三类问题：
    1. 模块级可变全局变量被多线程改 —— 没有锁就可能丢更新
    2. 直接 open(w) 写文件 —— 不原子，崩在中途会留半截文件
    3. 线程间共享的可变对象 —— 有没有锁保护
"""
import ast
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(r"D:\deepseek文件区\manju\src\manju")


def walk_py():
    for f in sorted(ROOT.rglob("*.py")):
        if "__pycache__" in str(f):
            continue
        yield f


print("=" * 74)
print("1. 模块级可变全局变量（多线程读写风险）")
print("=" * 74)
# 形如 X = {} / [] / set()  在模块顶层
GLOBAL_MUT = re.compile(
    r"^([A-Za-z_]\w*)\s*=\s*(?:\{\}|\[\]|set\(\)|dict\(\)|list\(\)|"
    r"threading\.\w+\()", re.M)

for f in walk_py():
    t = f.read_text(encoding="utf-8-sig", errors="replace")
    hits = GLOBAL_MUT.findall(t)
    if not hits:
        continue
    # 看这个文件里有没有锁
    has_lock = bool(re.search(r"Lock\(\)|RLock\(\)", t))
    names = ", ".join(sorted(set(hits))[:6])
    print("  %-42s %-6s %s" % (
        f.relative_to(ROOT).as_posix(), "有锁" if has_lock else "⚠️ 无锁", names))

print()
print("=" * 74)
print("2. 直接写文件（绕过 atomic 模块）")
print("=" * 74)
# open(..., 'w') 或者 Path.write_text
DIRECT_W = re.compile(r"open\([^)]*['\"]w", re.M)
DIRECT_PW = re.compile(r"\.write_text\(")
# atomic 模块自己就是干这个的，排除
ALLOW = {"core/atomic.py", "core/store.py"}

for f in walk_py():
    rel = f.relative_to(ROOT).as_posix()
    if rel in ALLOW:
        continue
    t = f.read_text(encoding="utf-8-sig", errors="replace")
    n1 = len(DIRECT_W.findall(t))
    n2 = len(DIRECT_PW.findall(t))
    if n1 + n2 == 0:
        continue
    # 判断是不是状态文件（.json）—— 那才需要原子写
    # 简单看附近有没有 .json
    json_near = len(re.findall(r"\.json", t))
    flag = ""
    if json_near and n1 + n2 > 0:
        flag = "  ← 有 json，考虑用 atomic"
    print("  %-42s open(w)=%d write_text=%d json=%d%s"
          % (rel, n1, n2, json_near, flag))

print()
print("=" * 74)
print("3. 线程/线程池使用点")
print("=" * 74)
TH = re.compile(
    r"(Thread\(|ThreadPoolExecutor|threading\.|asyncio\.|"
    r"concurrent\.futures)", re.M)
for f in walk_py():
    t = f.read_text(encoding="utf-8-sig", errors="replace")
    hits = sorted(set(m.group(1) for m in TH.finditer(t)))
    if not hits:
        continue
    has_lock = "Lock(" in t or "RLock(" in t
    print("  %-42s %-6s %s"
          % (f.relative_to(ROOT).as_posix(),
             "有锁" if has_lock else "⚠️ 无锁",
             ", ".join(hits[:5])))
