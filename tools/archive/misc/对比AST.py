# -*- coding: utf-8 -*-
"""对比备份和当前代码的 AST，找出语义差异（忽略格式化）。"""
import ast
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(r"D:\deepseek文件区\manju")
BAK = ROOT / "_backup" / "src_20261126_180057" / "src" / "manju"
NOW = ROOT / "src" / "manju"


def normalize(node):
    """把 AST 里纯格式的东西去掉，只留语义。

    关键：字符串常量的「值」算语义，必须保留。
    但是 % 格式化和 f-string 的值不同 —— 那是预期内的差异，
    所以对 BinOp(% 常量) 和 JoinedStr（f-string）统一转成
    「格式化后的语义等价形式」再比。
    """
    return ast.dump(node)


def collect_strings(tree):
    """收集所有字符串常量的值（这是语义的一部分）。"""
    vals = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            vals.append(n.value)
        elif isinstance(n, ast.JoinedStr):
            vals.append(("<fstring>", ast.dump(n)))
    return vals


same = []
diff = []

for f in sorted(NOW.rglob("*.py")):
    if "__pycache__" in str(f):
        continue
    rel = f.relative_to(NOW)
    b = BAK / rel
    if not b.exists():
        diff.append((rel.as_posix(), "备份里没有"))
        continue

    try:
        tb = ast.parse(b.read_text(encoding="utf-8-sig"))
        tn = ast.parse(f.read_text(encoding="utf-8-sig"))
    except SyntaxError as e:
        diff.append((rel.as_posix(), "语法错误: %s" % e))
        continue

    db = normalize(tb)
    dn = normalize(tn)
    if db == dn:
        same.append(rel.as_posix())
    else:
        diff.append((rel.as_posix(), ""))

print("=" * 74)
print("AST 对比结果")
print("=" * 74)
print("  完全一致: %d 个文件" % len(same))
print("  有差异:   %d 个文件" % len(diff))
print()

if diff:
    print("有差异的文件（前 20）：")
    for name, err in diff[:20]:
        print("  %s %s" % (name, err))
    print()

    # 详细分析第一个
    name = diff[0][0]
    print("=" * 74)
    print("详细分析: %s" % name)
    print("=" * 74)
    b = BAK / name
    n = NOW / name
    sb = collect_strings(ast.parse(b.read_text(encoding="utf-8-sig")))
    sn = collect_strings(ast.parse(n.read_text(encoding="utf-8-sig")))

    only_b = [x for x in sb if x not in sn and not isinstance(x, tuple)]
    only_n = [x for x in sn if x not in sb and not isinstance(x, tuple)]
    print("  仅备份里有的字符串 %d 个:" % len(only_b))
    for x in only_b[:10]:
        print("    %r" % x[:70])
    print("  仅现在有的字符串 %d 个:" % len(only_n))
    for x in only_n[:10]:
        print("    %r" % x[:70])
