# -*- coding: utf-8 -*-
"""F601 字典重复键去重：保留最后生效的那个值，删掉被覆盖的前面的。

为什么不是简单删前面那个键值对：
    Python 的字典字面量里，后出现的同名键会覆盖前面的。
    实测 image_gen.py 的 ZH_MAP 里有 15 对重复，而且**值不一样**：

        "少年": "young man"      ← 被覆盖（失效）
        "少年": "teenage boy"    ← 实际生效

    直接"删掉后面那个"会改变翻译结果；正确做法是保留最后那对，
    删掉前面失效的 —— 这样行为完全不变，只是代码变干净。

做法：
    用 AST 解析字典字面量，拿到每个键的所有出现位置，
    只保留最后一次，其余删掉。改写后在源码上做区间替换。
"""
import ast
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\src\manju\image_gen.py")
src = P.read_text(encoding="utf-8")
lines = src.split("\n")

tree = ast.parse(src)
removed = 0
targets = []

for node in ast.walk(tree):
    if not isinstance(node, ast.Dict):
        continue
    # 收集所有字符串常量键的出现位置
    seen = {}
    for k, v in zip(node.keys, node.values):
        if not isinstance(k, ast.Constant) or not isinstance(k.value, str):
            continue
        seen.setdefault(k.value, []).append((k, v))

    for key, occurrences in seen.items():
        if len(occurrences) < 2:
            continue
        # 保留最后一次，其余标记删除
        for (k, v) in occurrences[:-1]:
            targets.append((k.lineno, k.col_offset,
                            v.end_lineno, v.end_col_offset, key))

if not targets:
    print("  没有重复键")
    sys.exit(0)

print("  找到 %d 处被覆盖的键值对" % len(targets))

# 按行从后往前删（避免位置错位）
# 每个 target 是 (k_lineno, k_col, v_end_lineno, v_end_col)
# 需要删掉「键: 值,」这一段，包括后面的逗号
# 简化：按行分组，因为这些定义基本都是每个键值对在同一行内
by_line = {}
for (kl, kc, vl, vc, key) in targets:
    by_line.setdefault(kl, []).append((kc, vc, key))

for ln in sorted(by_line, reverse=True):
    line = lines[ln - 1]
    items = sorted(by_line[ln], key=lambda x: -x[0])
    for (kc, vc, key) in items:
        # 从键开始删到值结束，再吞掉后面的逗号和空格
        end = vc
        while end < len(line) and line[end] in ", ":
            end += 1
        new_line = line[:kc] + line[end:]
        # 如果开头留下多余空格，收一下
        new_line = new_line.replace("  ,", ",")
        line = new_line
        removed += 1
        print("    删: 第 %d 行 键 %r" % (ln, key))
    lines[ln - 1] = line

new_src = "\n".join(lines)

# 校验：语法必须过，而且字典内容要和原来**完全一致**
try:
    new_tree = ast.parse(new_src)
except SyntaxError as e:
    print("  ❌ 改完语法错误，放弃：%s" % e)
    sys.exit(1)


def dicts_of(tree_):
    out = []
    for n in ast.walk(tree_):
        if isinstance(n, ast.Dict):
            pairs = {}
            for k, v in zip(n.keys, n.values):
                if isinstance(k, ast.Constant) and isinstance(k.value, str):
                    pairs[k.value] = ast.dump(v)
            out.append(pairs)
    return out


old_dicts = dicts_of(tree)
new_dicts = dicts_of(new_tree)
same = all(
    {k: v for k, v in o.items()} == {k: v for k, v in n2.items()}
    for o, n2 in zip(old_dicts, new_dicts)
)
print()
if same:
    P.write_text(new_src, encoding="utf-8")
    print("  ✅ 已写回，删了 %d 对，字典内容校验一致" % removed)
else:
    print("  ❌ 字典内容变了，放弃写入")
