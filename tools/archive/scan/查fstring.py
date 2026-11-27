# -*- coding: utf-8 -*-
"""确认 f-string 是否真的没用（AST 统计可能因为文件 BOM 解析失败漏掉）。"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
root = Path(r"D:\deepseek文件区\manju\src\manju")

pat = re.compile(r"""(?<![A-Za-z0-9_])f["']""")
cnt = 0
samples = []
for f in root.rglob("*.py"):
    if "__pycache__" in str(f):
        continue
    t = f.read_text(encoding="utf-8-sig", errors="replace")
    for m in pat.finditer(t):
        cnt += 1
        ln = t[:m.start()].count("\n") + 1
        line = t.split("\n")[ln - 1].strip()[:72]
        if len(samples) < 10:
            samples.append("%s:%d  %s" % (f.relative_to(root).as_posix(), ln, line))

print("f-string 计数: %d" % cnt)
for s in samples:
    print("  " + s)

# 顺便看看 % 格式化和 .format 用了多少
pct = 0
fmt = 0
for f in root.rglob("*.py"):
    if "__pycache__" in str(f):
        continue
    t = f.read_text(encoding="utf-8-sig", errors="replace")
    pct += len(re.findall(r'["\'][^"\']*%[sdrf]', t))
    fmt += len(re.findall(r"\.format\(", t))
print()
print('%% 格式化: %d 处' % pct)
print('.format(): %d 处' % fmt)
