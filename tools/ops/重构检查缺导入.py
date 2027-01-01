# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""检查 routers/*.py 里「用了但没导入」的全局名字，并补上常见的标准库导入。

为什么需要：
    从 server.py 搬函数时，函数体里用到的模块级名字（time / json / shutil / Path…）
    是 server.py 顶部导入的。搬到新文件后这些导入不会跟过来，
    运行时才炸（第 5 步就是 `time` 没导入，导致 /api/usage/export.xlsx 500）。

做法：
    ast 扫每个 router：收集「加载的名字」和「本文件定义/导入的名字」，
    差集里属于标准库常见项的，自动补 import；其余打印出来人工看。
"""
import ast
import builtins
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(r"D:\deepseek文件区\manju_refactor\src\manju\web\routers")

# 只自动补这些（标准库/常用），其余需人工判断
AUTO = {"time", "json", "shutil", "re", "os", "hashlib", "threading", "datetime"}


def collect(tree):
    defined = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            defined.add(node.name)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            defined.add(node.id)
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for a in node.names:
                defined.add(a.asname or a.name.split(".")[0])
        if isinstance(node, ast.arg):
            defined.add(node.arg)
        if isinstance(node, ast.ExceptHandler) and node.name:
            defined.add(node.name)
        if isinstance(node, ast.comprehension):
            for n in ast.walk(node.target):
                if isinstance(n, ast.Name):
                    defined.add(n.id)
    used = {n.id for n in ast.walk(tree)
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    # 局部变量也算（简化：函数内的赋值已在 Store 收集）
    return used - defined - set(dir(builtins))


def main():
    total_added = 0
    for p in sorted(BASE.glob("*.py")):
        t = p.read_text(encoding="utf-8")
        tree = ast.parse(t)
        missing = sorted(collect(tree))
        if not missing:
            print("  ✅ %-14s 无缺失" % p.name)
            continue

        auto = [m for m in missing if m in AUTO]
        manual = [m for m in missing if m not in AUTO]

        if auto:
            # 插到第一个 import 之后
            lines = t.split("\n")
            idx = next((i for i, l in enumerate(lines)
                        if l.startswith("import ") or l.startswith("from ")), 0)
            for name in sorted(auto):
                lines.insert(idx, "import %s" % name)
                idx += 1
            p.write_text("\n".join(lines), encoding="utf-8")
            total_added += len(auto)
            print("  ✅ %-14s 自动补 import: %s" % (p.name, auto))
        if manual:
            print("  ⚠️ %-14s 需人工确认: %s" % (p.name, manual))

    print()
    print("  共补 %d 个 import" % total_added)
    return 0


if __name__ == "__main__":
    sys.exit(main())
