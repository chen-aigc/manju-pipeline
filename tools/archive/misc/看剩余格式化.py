# -*- coding: utf-8 -*-
"""看看剩下这 410 处到底卡在哪，分类统计。"""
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

reasons = {
    "跨行表达式": [],
    "带宽度/精度修饰": [],
    "参数数量不匹配": [],
    "字典格式 %(name)s": [],
    "表达式含反斜杠/换行": [],
    "引号冲突": [],
    "嵌套重叠": [],
    "其他": [],
}

for f in sorted(ROOT.rglob("*.py")):
    if "__pycache__" in str(f):
        continue
    try:
        src = f.read_text(encoding="utf-8-sig")
        tree = ast.parse(src)
    except SyntaxError:
        continue
    lines = src.split("\n")
    per_line = {}

    for node in ast.walk(tree):
        if not isinstance(node, ast.BinOp) or not isinstance(node.op, ast.Mod):
            continue
        left = node.left
        if not (isinstance(left, ast.Constant) and isinstance(left.value, str)):
            continue

        rel = f.relative_to(ROOT).as_posix()
        fmt = left.value

        if node.lineno != node.end_lineno:
            reasons["跨行表达式"].append((rel, node.lineno, fmt[:40]))
            continue
        if "%(" in fmt:
            reasons["字典格式 %(name)s"].append((rel, node.lineno, fmt[:40]))
            continue

        if isinstance(node.right, ast.Tuple):
            args = [ast.get_source_segment(src, e) for e in node.right.elts]
        else:
            args = [ast.get_source_segment(src, node.right)]
        if None in args:
            reasons["其他"].append((rel, node.lineno, fmt[:40]))
            continue

        body = conv.convert_fmt(fmt, args)
        if body is not None:
            continue   # 能转的，不算问题

        # 分析为什么不能转
        specs = list(conv.SPEC_RE.finditer(fmt))
        if len(specs) != len(args):
            reasons["参数数量不匹配"].append((rel, node.lineno, fmt[:40]))
        elif any(s.group(0)[1:-1] for s in specs):
            reasons["带宽度/精度修饰"].append((rel, node.lineno, fmt[:40]))
        elif any("\\" in (a or "") or "\n" in (a or "") for a in args):
            reasons["表达式含反斜杠/换行"].append((rel, node.lineno, fmt[:40]))
        else:
            reasons["引号冲突"].append((rel, node.lineno, fmt[:40]))

print("=" * 76)
print("剩余 410 处的原因分类")
print("=" * 76)
for k, v in reasons.items():
    if v:
        print("\n%s: %d 处" % (k, len(v)))
        for rel, ln, fmt in v[:6]:
            print("  %-40s :%d  %r" % (rel, ln, fmt))
        if len(v) > 6:
            print("  ... 还有 %d 处" % (len(v) - 6))
