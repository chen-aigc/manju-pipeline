# -*- coding: utf-8 -*-
"""精确对比 auth.py 的关键函数，忽略 % / f-string 的格式化差异。

做法：把 f-string（JoinedStr）展开成「格式串 + 参数」的形式，
和 BinOp(% 常量) 归一化成同一个结构，再比 AST。
"""
import ast
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

BAK = Path(r"D:\deepseek文件区\manju\_backup\src_20261126_180057\src\manju")
NOW = Path(r"D:\deepseek文件区\manju\src\manju")


class Normalize(ast.NodeTransformer):
    """把 f-string 和 % 格式化都归一成 ('FORMATTED', 结构) 形式。"""

    def visit_JoinedStr(self, node):
        # f-string → 统一表示
        parts = []
        for v in node.values:
            if isinstance(v, ast.Constant):
                parts.append(("lit", v.value))
            elif isinstance(v, ast.FormattedValue):
                conv = v.conversion
                fmt = None
                if v.format_spec:
                    if isinstance(v.format_spec, ast.JoinedStr):
                        fmt = "".join(
                            x.value for x in v.format_spec.values
                            if isinstance(x, ast.Constant))
                parts.append(("val", ast.dump(self.visit(v.value))[1:80],
                              conv, fmt))
            else:
                parts.append(("other", ast.dump(v)))
        return ast.Constant(value=("FSTRING", tuple(parts)))

    def visit_BinOp(self, node):
        if isinstance(node.op, ast.Mod) \
                and isinstance(node.left, ast.Constant) \
                and isinstance(node.left.value, str):
            # % 格式化 → 统一表示
            right = node.right
            if isinstance(right, ast.Tuple):
                args = [ast.dump(self.visit(e)) for e in right.elts]
            else:
                args = [ast.dump(self.visit(right))]
            return ast.Constant(
                value=("PERCENT", node.left.value, tuple(args)))
        return self.generic_visit(node)


def funcs_of(path):
    """取每个顶层/类内函数的归一化 dump。"""
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    out = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            n = Normalize()
            new = n.visit(ast.parse(ast.unparse(node)) if False else node)
            out[node.name] = ast.dump(new)
        elif isinstance(node, ast.ClassDef):
            pass
    return out


for rel in ("core/auth.py", "core/cost.py", "web/server.py",
            "core/lock.py", "core/atomic.py"):
    b = BAK / rel
    n = NOW / rel
    fb = funcs_of(b)
    fn = funcs_of(n)
    only_b = set(fb) - set(fn)
    only_n = set(fn) - set(fb)
    diff = [k for k in fb if k in fn and fb[k] != fn[k]]

    print("=" * 70)
    print(rel)
    print("=" * 70)
    print("  函数数: 备份 %d / 现在 %d" % (len(fb), len(fn)))
    if only_b:
        print("  ⚠️ 只在备份里有: %s" % sorted(only_b))
    if only_n:
        print("  ⚠️ 只在现在有: %s" % sorted(only_n))
    if diff:
        print("  ⚠️ 语义有差异的函数 %d 个:" % len(diff))
        for d in diff:
            print("     " + d)
    else:
        print("  ✅ 所有同名函数语义一致")
