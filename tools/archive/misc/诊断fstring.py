# -*- coding: utf-8 -*-
"""诊断：为什么转换后语法错误。拿一个具体位置看转换前后。"""
import ast
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"D:\deepseek文件区\manju\tools")

ROOT = Path(r"D:\deepseek文件区\manju\src\manju")

# 复现转换逻辑，但打印每一步
import importlib.util
spec = importlib.util.spec_from_file_location(
    "conv", r"D:\deepseek文件区\manju\tools\转fstring.py")
conv = importlib.util.module_from_spec(spec)
sys.argv = ["x"]
spec.loader.exec_module(conv)

tests = [
    ("core/atomic.py", 57),
    ("core/auth.py", 312),
    ("core/alerting.py", 229),
    ("cli.py", 168),
]

for rel, target_line in tests:
    f = ROOT / rel
    src = f.read_text(encoding="utf-8-sig")
    tree = ast.parse(src)
    lines = src.split("\n")

    print("=" * 70)
    print("%s 第 %d 行" % (rel, target_line))
    print("  原文: %s" % lines[target_line - 1].strip()[:100])
    print()

    for node in ast.walk(tree):
        if not isinstance(node, ast.BinOp) or not isinstance(node.op, ast.Mod):
            continue
        left = node.left
        if not (isinstance(left, ast.Constant) and isinstance(left.value, str)):
            continue
        if node.lineno != target_line:
            continue

        fmt = left.value
        if isinstance(node.right, ast.Tuple):
            args = [conv.arg_to_src(e, src) for e in node.right.elts]
        else:
            args = [conv.arg_to_src(node.right, src)]

        body = conv.convert_fmt_string(fmt, args)
        print("  格式串: %r" % fmt[:80])
        print("  参数:   %r" % args)
        print("  转换后: %r" % body)
        if body:
            q = conv.pick_quote(body)
            print("  引号:   %r" % q)
            if q:
                new_src = "f" + q + body.replace(q, "\\" + q) + q
                print("  最终:   %r" % new_src[:150])
                try:
                    ast.parse(new_src, mode="eval")
                    print("  ✅ 语法OK")
                except SyntaxError as e:
                    print("  ❌ %s" % e)
        print()
        break
