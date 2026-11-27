# -*- coding: utf-8 -*-
"""把 docstring 缩进改成标准格式。

目标格式：
    def f(x):
        \"\"\"一句话说明。          ← 4 空格

        Args:                      ← 4 空格（区块标题）
            x: 参数说明            ← 8 空格（内容）

        Returns:                   ← 4 空格
            返回值                  ← 8 空格
        \"\"\"

上一版把内容行也压成 4 空格了，这里区分开。
"""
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

# 这些是区块标题（4 空格），其余非空行是内容（8 空格）
SECTION_HEADS = {"Args:", "Returns:", "Raises:", "Yields:",
                 "Examples:", "Note:", "Attributes:"}

print("=" * 70)
print("修正 docstring 缩进（区块标题 4 / 内容 8）")
print("=" * 70)

fixed = 0
for rel, fn in TARGETS:
    p = SRC / rel
    if not p.exists():
        continue
    lines = p.read_text(encoding="utf-8").split("\n")

    start = None
    for i, ln in enumerate(lines):
        if ln.lstrip().startswith("def %s(" % fn) or \
                ln.lstrip().startswith("async def %s(" % fn):
            start = i
            break
    if start is None or start + 1 >= len(lines):
        continue
    if not lines[start + 1].strip().startswith('"""'):
        continue

    def_indent = len(lines[start]) - len(lines[start].lstrip())
    head_indent = " " * (def_indent + 4)      # 说明 / 区块标题
    body_indent = " " * (def_indent + 8)      # 内容行

    end = None
    for k in range(start + 2, min(len(lines), start + 40)):
        if lines[k].strip() == '"""':
            end = k
            break
    if end is None:
        continue

    # 第一行是说明（紧跟 """ 后面可能有内容，也可能在下一行）
    first = lines[start + 1]
    if first.strip() != '"""':
        # """说明。 这种形式，不改
        pass

    changed = False
    # 遍历 start+2 .. end-1（""" 与 """ 之间的内容）
    for k in range(start + 2, end):
        raw = lines[k].strip()
        if not raw:
            lines[k] = ""
            continue
        if raw in SECTION_HEADS:
            new = head_indent + raw
        else:
            new = body_indent + raw
        if new != lines[k]:
            lines[k] = new
            changed = True

    if changed:
        p.write_text("\n".join(lines), encoding="utf-8")
        fixed += 1
        print("  ✅ %-24s %s" % (rel, fn))

print()
print("  修了 %d 个" % fixed)

import py_compile
bad = []
for rel, _ in TARGETS:
    p = SRC / rel
    if p.exists():
        try:
            py_compile.compile(str(p), doraise=True)
        except Exception as exc:  # noqa: BLE001
            bad.append((rel, str(exc)[:120]))
print("  ✅ 全部编译通过" if not bad else "  ❌ %s" % bad)
