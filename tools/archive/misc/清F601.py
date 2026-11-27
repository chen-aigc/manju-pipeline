# -*- coding: utf-8 -*-
"""清 F601 重复键：用 AST 提取「最终生效的字典」，重新生成字面量。

之前试过「按位置删掉被覆盖的键值对」，但 ZH_MAP 一行里有 3~5 个键值对，
删除区间的边界很容易算错，结果把语法改坏了。

这次换个思路：
    1. 用 AST 解析出 ZH_MAP，拿到 Python 实际看到的那个字典
       （后出现的键已经覆盖先出现的，AST 遍历时用 dict 直接覆盖）
    2. 按最终结果重新生成字面量（每行 3 个，可读）
    3. 替换原来那段代码
    4. **校验**：新旧字典的 key→value 必须完全一致，否则拒绝写入

这样不可能改错值 —— 因为新字典就是从旧字典「读」出来的。
"""
import ast
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\src\manju\image_gen.py")
src = P.read_text(encoding="utf-8")
lines = src.split("\n")

# ---- 1. 找到 ZH_MAP 赋值语句 ----
tree = ast.parse(src)
node = None
for stmt in tree.body:
    if (isinstance(stmt, ast.Assign)
            and any(getattr(t, "id", "") == "ZH_MAP" for t in stmt.targets)):
        node = stmt
        break

if node is None:
    print("❌ 没找到 ZH_MAP")
    sys.exit(1)

if not isinstance(node.value, ast.Dict):
    print("❌ ZH_MAP 不是字典字面量")
    sys.exit(1)

# ---- 2. 按 Python 语义取最终字典（后者覆盖前者）----
final = {}
dup_pairs = []
for k, v in zip(node.value.keys, node.value.values):
    if not isinstance(k, ast.Constant) or not isinstance(v, ast.Constant):
        print("❌ 字典里有非常量项，放弃")
        sys.exit(1)
    key = k.value
    if key in final:
        dup_pairs.append((key, final[key], v.value))
    final[key] = v.value

print("  原始键值对: %d" % len(node.value.keys))
print("  去重后:     %d" % len(final))
print("  重复键:     %d 个" % len(dup_pairs))
for key, old_v, new_v in dup_pairs:
    print("    %-6s %r → %r" % (key, old_v, new_v))

# ---- 3. 生成新字面量 ----
items = list(final.items())
rows = []
row = []
for key, val in items:
    row.append("%r: %r" % (key, val))
    if len(row) >= 3:
        rows.append("    " + ", ".join(row) + ",")
        row = []
if row:
    rows.append("    " + ", ".join(row) + ",")

new_literal = "ZH_MAP = {\n" + "\n".join(rows) + "\n}"

# ---- 4. 替换源码里那一段 ----
start_line = node.lineno - 1          # 0-based
end_line = node.end_lineno            # 含 end_lineno 的下一行

# 确认这一段确实是 ZH_MAP = { ... }
seg = lines[start_line:end_line]
if not seg[0].lstrip().startswith("ZH_MAP"):
    print("❌ 行号对不上，放弃")
    sys.exit(1)

new_lines = lines[:start_line] + new_literal.split("\n") + lines[end_line:]
new_src = "\n".join(new_lines)

# ---- 5. 校验：新代码的 ZH_MAP 必须和旧的一模一样 ----
try:
    new_tree = ast.parse(new_src)
except SyntaxError as exc:
    print("❌ 改完语法错误，放弃:", exc)
    sys.exit(1)

new_map = None
for stmt in new_tree.body:
    if (isinstance(stmt, ast.Assign)
            and any(getattr(t, "id", "") == "ZH_MAP" for t in stmt.targets)):
        new_map = stmt.value
        break

if new_map is None:
    print("❌ 新代码里找不到 ZH_MAP，放弃")
    sys.exit(1)

rebuilt = {}
for k, v in zip(new_map.keys, new_map.values):
    rebuilt[k.value] = v.value

if rebuilt != final:
    print("❌ 校验失败：新旧字典内容不一致，放弃")
    diff = {k for k in set(rebuilt) | set(final)
            if rebuilt.get(k) != final.get(k)}
    print("   差异键:", list(diff)[:10])
    sys.exit(1)

# ---- 6. 写入 ----
P.write_text(new_src, encoding="utf-8")
print()
print("  ✅ 已重写 ZH_MAP：%d 项，内容校验一致" % len(final))
print("  ✅ 语法通过")
