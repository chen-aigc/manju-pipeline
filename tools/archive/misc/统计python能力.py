# -*- coding: utf-8 -*-
"""统计 Python 特性使用覆盖度，用来定位「会到哪一层」。

只看语法特性有没有用过、用在哪，不评价好坏。
"""
import ast
import sys
from collections import Counter
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\deepseek文件区\manju\src\manju")

FEATURES = {
    "类型注解（返回）": lambda n: isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.returns is not None,
    "类型注解（参数）": lambda n: isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and any(a.annotation for a in n.args.args),
    "async/await": lambda n: isinstance(n, ast.AsyncFunctionDef),
    "yield 生成器": lambda n: isinstance(n, (ast.Yield, ast.YieldFrom)),
    "装饰器": lambda n: isinstance(n, (ast.FunctionDef, ast.ClassDef)) and bool(n.decorator_list),
    "dataclass": lambda n: isinstance(n, ast.ClassDef) and any(
        "dataclass" in ast.unparse(d) for d in n.decorator_list),
    "property": lambda n: isinstance(n, ast.FunctionDef) and any(
        "property" in ast.unparse(d) for d in n.decorator_list),
    "classmethod/staticmethod": lambda n: isinstance(n, ast.FunctionDef) and any(
        ast.unparse(d) in ("classmethod", "staticmethod") for d in n.decorator_list),
    "继承": lambda n: isinstance(n, ast.ClassDef) and bool(n.bases),
    "__slots__": lambda n: isinstance(n, ast.Assign) and any(
        isinstance(t, ast.Name) and t.id == "__slots__" for t in n.targets),
    "上下文管理器 with": lambda n: isinstance(n, ast.With),
    "自定义 __enter__": lambda n: isinstance(n, ast.FunctionDef) and n.name == "__enter__",
    "lambda": lambda n: isinstance(n, ast.Lambda),
    "列表/字典推导": lambda n: isinstance(n, (ast.ListComp, ast.DictComp, ast.SetComp)),
    "三元表达式": lambda n: isinstance(n, ast.IfExp),
    "解包 **kwargs": lambda n: isinstance(n, ast.keyword) and n.arg is None,
    "f-string": lambda n: isinstance(n, ast.JoinedStr),
    "异常处理 try": lambda n: isinstance(n, ast.Try),
    "raise from": lambda n: isinstance(n, ast.Raise) and n.cause is not None,
    "assert": lambda n: isinstance(n, ast.Assert),
    "多种类（Enum）": lambda n: isinstance(n, ast.ClassDef) and any(
        "Enum" in ast.unparse(b) for b in n.bases),
    "抽象基类 ABC": lambda n: isinstance(n, ast.ClassDef) and any(
        "ABC" in ast.unparse(b) for b in n.bases),
    "typed NamedTuple": lambda n: isinstance(n, ast.Call) and "NamedTuple" in ast.unparse(n.func),
    "Protocol/泛型": lambda n: isinstance(n, ast.Subscript) and "Protocol" in ast.unparse(n),
}

hits = Counter()
files_with = {k: set() for k in FEATURES}
syntax_errors = []

for f in sorted(ROOT.rglob("*.py")):
    if "__pycache__" in str(f):
        continue
    try:
        src = f.read_text(encoding="utf-8")
        tree = ast.parse(src)
    except SyntaxError as e:
        syntax_errors.append((f.name, str(e)[:60]))
        continue
    for node in ast.walk(tree):
        for name, pred in FEATURES.items():
            try:
                if pred(node):
                    hits[name] += 1
                    files_with[name].add(f.relative_to(ROOT).as_posix())
            except Exception:  # noqa: BLE001
                pass

print("=" * 62)
print("Python 特性使用情况（%d 个文件）" % len(list(ROOT.rglob('*.py'))))
print("=" * 62)
for name in FEATURES:
    n = hits[name]
    nf = len(files_with[name])
    mark = "✅" if n else "❌"
    print("%s %-22s %5d 处  %3d 个文件" % (mark, name, n, nf))

print()
print("未使用: " + ", ".join([k for k in FEATURES if hits[k] == 0]) or "无")

if syntax_errors:
    print()
    print("语法错误文件:")
    for fn, err in syntax_errors:
        print("  %s: %s" % (fn, err))

# 第三方依赖
print()
print("=" * 62)
print("用到的第三方库")
print("=" * 62)
mods = Counter()
STD = sys.stdlib_module_names
for f in ROOT.rglob("*.py"):
    if "__pycache__" in str(f):
        continue
    try:
        tree = ast.parse(f.read_text(encoding="utf-8"))
    except SyntaxError:
        continue
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                mods[a.name.split(".")[0]] += 1
        elif isinstance(n, ast.ImportFrom):
            if n.level == 0 and n.module:
                mods[n.module.split(".")[0]] += 1

third = [(m, c) for m, c in mods.items() if m not in STD and m != "manju"]
third.sort(key=lambda x: -x[1])
print("  " + "  ".join("%s(%d)" % (m, c) for m, c in third[:20]))
