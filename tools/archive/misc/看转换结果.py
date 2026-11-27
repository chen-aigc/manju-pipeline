# -*- coding: utf-8 -*-
"""打印某个文件转换后的具体行，看看到底错在哪。"""
import ast
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\deepseek文件区\manju\src\manju")

import importlib.util
spec = importlib.util.spec_from_file_location(
    "conv", r"D:\deepseek文件区\manju\tools\转fstring.py")
conv = importlib.util.module_from_spec(spec)
sys.argv = ["x"]
spec.loader.exec_module(conv)

f = ROOT / "core/atomic.py"
src = f.read_text(encoding="utf-8-sig")
tree = ast.parse(src)
lines = src.split("\n")

per_line = {}
for node in ast.walk(tree):
    if not isinstance(node, ast.BinOp) or not isinstance(node.op, ast.Mod):
        continue
    left = node.left
    if not (isinstance(left, ast.Constant) and isinstance(left.value, str)):
        continue
    if node.lineno != node.end_lineno:
        continue
    if isinstance(node.right, ast.Tuple):
        args = [ast.get_source_segment(src, e) for e in node.right.elts]
    else:
        args = [ast.get_source_segment(src, node.right)]
    if None in args:
        continue
    body = conv.convert_fmt(left.value, args)
    if body is None:
        continue
    q = conv.pick_quote(body)
    if q is None:
        continue
    per_line.setdefault(node.lineno, []).append(
        (node.col_offset, node.end_col_offset, "f" + q + body + q))

print("atomic.py 里会改的行:", sorted(per_line.keys()))
print()
for lineno in sorted(per_line):
    line = lines[lineno - 1]
    print("行 %d 原文:" % lineno)
    print("  %r" % line)
    for (sc, ec, new) in sorted(per_line[lineno], key=lambda x: -x[0]):
        print("  区间 [%d:%d]  %r -> %r" % (sc, ec, line[sc:ec], new))
        line = line[:sc] + new + line[ec:]
    print("  改后:")
    print("  %r" % line)
    try:
        ast.parse(line)
        print("  ✅ 单独看这行 OK")
    except SyntaxError as e:
        print("  ❌ %s" % e)
    print()
