# -*- coding: utf-8 -*-
"""扫描可以直接安全转换的 % 格式化，生成候选清单（不改文件）。

为什么不能正则无脑替换：
    "%s" % x               → f"{x}"          可转
    "%." + str(n) + "f"    → 拼字符串        不可转
    "%s-%s" % (a, b)       → f"{a}-{b}"      可转
    "100%%" % ()           → 转义百分号      需要小心
    "%(name)s" % d         → f"{d['name']}"  可转但有风险
    sql = "WHERE id = %s" % n  → 拼 SQL      语义上可以转，但要注意不能转的是 ? 占位符

保守策略：只处理「字面量字符串 % 单个变量或元组」这种，
其他一律跳过并列出，人工决定。
"""
import ast
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\deepseek文件区\manju\src\manju")


def count_specifiers(fmt):
    """数一下格式串里有几个 %s/%d/%r，%% 不算。"""
    n = 0
    i = 0
    while i < len(fmt):
        if fmt[i] == "%":
            if i + 1 < len(fmt) and fmt[i + 1] == "%":
                i += 2
                continue
            if i + 1 < len(fmt):
                n += 1
                # 跳过类型字符
                j = i + 1
                while j < len(fmt) and fmt[j] in "0123456789.-+ #":
                    j += 1
                i = j + 1
                continue
        i += 1
    return n


stats = {
    "simple": 0,       # "..." % x        单值
    "tuple": 0,        # "..." % (a, b)   元组
    "dict": 0,         # "%(k)s" % d      字典
    "dynamic": 0,      # "..." + x % y    拼接
    "other": 0,
}
files_simple = []

for f in sorted(ROOT.rglob("*.py")):
    if "__pycache__" in str(f):
        continue
    try:
        tree = ast.parse(f.read_text(encoding="utf-8-sig"))
    except SyntaxError:
        continue

    local = {"simple": 0, "tuple": 0, "dict": 0, "dynamic": 0}

    for node in ast.walk(tree):
        if not isinstance(node, ast.BinOp) or not isinstance(node.op, ast.Mod):
            continue
        left = node.left
        if not (isinstance(left, ast.Constant) and isinstance(left.value, str)):
            stats["dynamic"] += 1
            local["dynamic"] += 1
            continue
        fmt = left.value
        ns = count_specifiers(fmt)
        if "%(" in fmt:
            stats["dict"] += 1
            local["dict"] += 1
        elif isinstance(node.right, ast.Tuple):
            if len(node.right.elts) != ns:
                stats["other"] += 1
            else:
                stats["tuple"] += 1
                local["tuple"] += 1
        else:
            if ns == 1:
                stats["simple"] += 1
                local["simple"] += 1
            else:
                stats["other"] += 1

    total = sum(local.values())
    if total:
        files_simple.append((f.relative_to(ROOT).as_posix(), total, local))

print("=" * 70)
print("可安全转换的 % 格式化统计")
print("=" * 70)
print("  %s %% 单值          : %4d" % ("\"..\"", stats["simple"]))
print("  %s %% (a, b) 元组    : %4d" % ("\"..\"", stats["tuple"]))
print("  %s %% {dict} 字典    : %4d  （需人工，先跳过）" % ("\"..\"", stats["dict"]))
print("  %s + x %% y 动态拼接  : %4d  （不转）" % ("\"..\"", stats["dynamic"]))
print("  数量对不上 / 其他     : %4d" % stats["other"])
print()
print("  【可自动转】合计: %d 处" % (stats["simple"] + stats["tuple"]))
print("  【需人工】合计  : %d 处" % (stats["dict"] + stats["other"]))
print()

files_simple.sort(key=lambda x: -x[1])
print("=" * 70)
print("前 20 个文件")
print("=" * 70)
for path, total, local in files_simple[:20]:
    print("  %-42s 共%3d  (单值%3d 元组%3d 字典%2d 动态%2d)"
          % (path, total, local["simple"], local["tuple"],
             local["dict"], local["dynamic"]))
