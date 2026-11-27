# -*- coding: utf-8 -*-
"""检查复盘文档的标题层级是否被代码块内的注释污染。"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

P = Path(r'D:\deepseek文件区\求职材料\07_项目复盘_完整版.md')
t = P.read_text(encoding='utf-8')

FENCE = '`' * 3
lines = t.split('\n')

in_code = False
real = []
fake = []

for ln in lines:
    s = ln.strip()
    if s.startswith(FENCE):
        in_code = not in_code
        continue
    if in_code:
        continue
    m = re.match(r'^(#+)\s+(.*)$', s)
    if m:
        real.append((len(m.group(1)), m.group(2)))

# 统计
h1 = [x for x in real if x[0] == 1]
h2 = [x for x in real if x[0] == 2]
h3 = [x for x in real if x[0] == 3]

print('代码块外的一级标题: %d' % len(h1))
for lv, txt in h1:
    print('  # %s' % txt)
print()
print('二级标题: %d' % len(h2))
print('三级标题: %d' % len(h3))
print()
print('总字数: %d' % len(t))
print('总行数: %d' % len(lines))

# 找代码块内以 # 开头的行
in_code = False
code_hash = []
for ln in lines:
    s = ln.strip()
    if s.startswith(FENCE):
        in_code = not in_code
        continue
    if in_code and s.startswith('# '):
        code_hash.append(s[:60])

print()
print('代码块内以 "# " 开头的行: %d' % len(code_hash))
for c in code_hash:
    print('   %s' % c)
