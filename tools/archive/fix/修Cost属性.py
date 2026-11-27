# -*- coding: utf-8 -*-
"""修复：Cost 对象的金额是 amount_si / yuan，不是 si。"""
import io
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')

files = [
    r'D:\deepseek文件区\manju\src\manju\core\orchestrator.py',
    r'D:\deepseek文件区\manju\src\manju\web\jobs.py',
    r'D:\deepseek文件区\manju\src\manju\plugins\monitor.py',
]

pattern = re.compile(r'float\(getattr\(([^,]+),\s*["\']si["\']\s*,\s*0\)[^)]*\)\s*/\s*10000\.0')

for path in files:
    t = io.open(path, encoding='utf-8').read()
    orig = t
    count = 0

    def repl(m):
        global count
        count += 1
        obj = m.group(1).strip()
        # 用 yuan 直接取（Decimal），转 float
        return 'float(getattr(%s, "yuan", 0) or 0)' % obj

    t2 = pattern.sub(repl, t)

    if t2 != orig:
        io.open(path, 'w', encoding='utf-8').write(t2)
        print("%s: 修复 %d 处" % (path.split('\\')[-1], count))
    else:
        print("%s: 无需修改" % path.split('\\')[-1])

# 顺带检查还有没有别的地方用 .si
print()
print("=== 剩余 .si 引用 ===")
import os
base = r'D:\deepseek文件区\manju\src\manju'
for root, dirs, files2 in os.walk(base):
    for f in files2:
        if not f.endswith('.py'):
            continue
        p = os.path.join(root, f)
        try:
            c = io.open(p, encoding='utf-8').read()
        except Exception:
            continue
        for i, line in enumerate(c.split('\n'), 1):
            if re.search(r'cost\.si\b|getattr\([^)]*["\']si["\']', line):
                print('  %s:%d  %s' % (os.path.relpath(p, base), i, line.strip()[:90]))
