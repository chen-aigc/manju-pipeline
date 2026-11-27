# -*- coding: utf-8 -*-
"""修上一步补的 docstring 缩进（多了 4 个空格）。

原因：doc 字符串模板里本来已经带了 4 空格缩进，脚本又加了一次 base 缩进，
结果 Args/Returns 这些行变成 8 空格，参数说明变成 12 空格。

正确格式：
    def f(x):
        \"\"\"一句话说明。

        Args:
            x: 参数说明

        Returns:
            返回值
        \"\"\"
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

SRC = Path(r"D:\deepseek文件区\manju\src\manju")

TARGETS = [
    ("core/integrity.py", "validate_video"),
    ("core/atomic.py", "atomic_write_text"),
    ("core/simhash.py", "is_duplicate"),
    ("plugins/registry.py", "get_class"),
    ("image_gen.py", "set_input"),
    ("image_gen.py", "queue_prompt"),
    ("config.py", "env"),
    ("core/face_memory.py", "cosine"),
]

print("=" * 70)
print("修 docstring 缩进")
print("=" * 70)

fixed = 0
for rel, fn in TARGETS:
    p = SRC / rel
    if not p.exists():
        print("  ⚠️ 文件不存在:", rel)
        continue

    lines = p.read_text(encoding="utf-8").split("\n")

    # 找 def 行
    start = None
    for i, ln in enumerate(lines):
        if ln.lstrip().startswith("def %s(" % fn) or \
                ln.lstrip().startswith("async def %s(" % fn):
            start = i
            break
    if start is None:
        print("  ⚠️ %s 找不到 %s" % (rel, fn))
        continue

    # docstring 从 def 下一行的 """ 开始
    if start + 1 >= len(lines):
        continue
    if not lines[start + 1].strip().startswith('"""'):
        print("  ⏭ %s.%s 没有 docstring" % (rel, fn))
        continue

    def_indent = len(lines[start]) - len(lines[start].lstrip())
    doc_indent = def_indent + 4          # docstring 应该的缩进

    # 找到 """ 结束
    end = None
    for k in range(start + 2, min(len(lines), start + 40)):
        if lines[k].strip() == '"""':
            end = k
            break
    if end is None:
        print("  ⚠️ %s.%s docstring 没闭合" % (rel, fn))
        continue

    # 把中间的内容统一：非空行去掉现有缩进，再加 doc_indent
    changed = False
    for k in range(start + 2, end):
        ln = lines[k]
        if not ln.strip():
            lines[k] = ""
            continue
        new = " " * doc_indent + ln.lstrip()
        if new != ln:
            lines[k] = new
            changed = True

    if changed:
        p.write_text("\n".join(lines), encoding="utf-8")
        fixed += 1
        print("  ✅ %-24s %s" % (rel, fn))

print()
print("  修了 %d 个" % fixed)

# 编译检查
import py_compile
bad = []
for rel, _ in TARGETS:
    p = SRC / rel
    if not p.exists():
        continue
    try:
        py_compile.compile(str(p), doraise=True)
    except Exception as exc:  # noqa: BLE001
        bad.append((rel, str(exc)[:120]))
if bad:
    for r, e in bad:
        print("  ❌ %s: %s" % (r, e))
else:
    print("  ✅ 全部编译通过")
