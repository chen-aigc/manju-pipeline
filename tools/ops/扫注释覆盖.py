# -*- coding: utf-8 -*-
"""扫前后端注释覆盖：哪些文件/函数缺说明。

前端：
    · 文件顶部有没有 /** 说明块
    · export function 有没有注释
后端：
    · 模块级 docstring（之前查过 101/108）
    · 公共函数（非 _ 开头）有没有 docstring
"""
import ast
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(r"D:\deepseek文件区\manju")

# ============================================================
# 前端
# ============================================================
print("=" * 72)
print("前端 JS（22 个文件）")
print("=" * 72)

js_dir = ROOT / "src/manju/web/static/app/js"
js_files = sorted(js_dir.rglob("*.js"))

no_header = []
no_fn_doc = []

for f in js_files:
    t = f.read_text(encoding="utf-8")
    rel = f.relative_to(js_dir).as_posix()

    # 1. 文件顶部有没有说明（前 20 行内有 /** 或 // 说明）
    head = "\n".join(t.split("\n")[:20])
    has_head = ("/**" in head) or (head.count("//") >= 2)

    # 2. export function 有没有前置注释
    lines = t.split("\n")
    missing = []
    for i, ln in enumerate(lines):
        m = re.match(r"^export\s+(?:async\s+)?function\s+(\w+)", ln)
        if m:
            name = m.group(1)
            # 往前找 6 行看有没有 /** 或 //
            prev = "\n".join(lines[max(0, i - 6):i])
            # 块注释结尾是 */，单行注释是 //，都算有说明
            if ("/**" not in prev and "//" not in prev
                    and "*/" not in prev):
                missing.append(name)

    if not has_head:
        no_header.append(rel)
    if missing:
        no_fn_doc.append((rel, missing))

print("\n[文件顶部说明]")
if no_header:
    print("  缺 %d 个:" % len(no_header))
    for x in no_header:
        print("    " + x)
else:
    print("  ✅ 全部有")

print("\n[export function 注释]")
if no_fn_doc:
    print("  %d 个文件有未注释的导出函数:" % len(no_fn_doc))
    for rel, fns in no_fn_doc:
        print("    %-24s %s" % (rel, ", ".join(fns)))
else:
    print("  ✅ 全部有")

# ============================================================
# 后端
# ============================================================
print()
print("=" * 72)
print("后端 Python")
print("=" * 72)

src = ROOT / "src/manju"
py_files = [f for f in src.rglob("*.py") if "__pycache__" not in str(f)]

no_module_doc = []
no_public_doc = []

for f in sorted(py_files):
    rel = f.relative_to(src).as_posix()
    try:
        tree = ast.parse(f.read_text(encoding="utf-8", errors="replace"))
    except Exception:  # noqa: BLE001
        continue

    doc = ast.get_docstring(tree)
    if not doc or len(doc.strip()) < 20:
        no_module_doc.append(rel)

    # 公共函数（模块级、非 _ 开头）缺 docstring
    missing = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            name = node.name
            if name.startswith("_"):
                continue
            if not ast.get_docstring(node):
                # 只统计参数 >= 2 的（单参数的可能是简单工具函数）
                if len(node.args.args) >= 2:
                    missing.append(name)
    if missing:
        no_public_doc.append((rel, missing))

print("\n[模块 docstring]")
if no_module_doc:
    print("  缺 %d 个:" % len(no_module_doc))
    for x in no_module_doc[:15]:
        print("    " + x)
else:
    print("  ✅ 全部有")

print("\n[公共函数 docstring]（参数 >= 2 且缺注释）")
if no_public_doc:
    print("  %d 个文件:" % len(no_public_doc))
    for rel, fns in no_public_doc[:15]:
        print("    %-40s %s" % (rel, ", ".join(fns[:5])))
else:
    print("  ✅ 全部有")
