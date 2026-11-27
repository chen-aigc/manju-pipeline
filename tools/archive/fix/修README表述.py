# -*- coding: utf-8 -*-
"""修 README 新章节里三处表述。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
BT = chr(96)          # 反引号
F = BT * 3

P = Path(r"D:\deepseek文件区\manju\README.md")
t = P.read_text(encoding="utf-8")

fixes = []

# 1) 数字说法统一
old1 = (
    "代码本身能跑，但有个观感问题：**三万多行里一个 f-string 都没有**，\n"
    "982 处全用 " + BT + '"%s" % x' + BT + " 这种 Python 2 时代写法。做代码审查的人一眼就会觉得\n"
    "「这人的 Python 停在几年前」。\n"
    "\n"
    "改完之后 f-string 从 9 个变成 1,093 个。"
)
new1 = (
    "代码本身能跑，但有个观感问题：**三万多行里一个 f-string 都没有**，\n"
    "AST 扫出来 1,116 处 " + BT + '"%s" % x' + BT + " 这种 Python 2 时代写法。\n"
    "做代码审查的人一眼就会觉得「这人的 Python 停在几年前」。\n"
    "\n"
    "最后转了 1,080 处，f-string 从 9 个变成 1,093 个。"
)
fixes.append((old1, new1, "数字说法"))

# 2) 转义那句改成能读的
old2 = (
    "写回源码前必须重新转义：" + BT + "\\\\" + BT + " → " + BT + "\\\\\\\\" + BT
    + "、换行 → " + BT + "\\n" + BT + "、" + BT + "\\t" + BT + " → " + BT + "\\\\t" + BT + "。"
)
new2 = (
    "写回源码前必须重新转义：值里的反斜杠要写成两个、真实换行符要写成 "
    + BT + "\\n" + BT + " 两个字符、真实制表符要写成 " + BT + "\\t" + BT + "。\n"
    "这一步漏了，f-string 就会跨行断开。"
)
fixes.append((old2, new2, "转义表述"))

# 3) 格式映射示例写完整
old3 = "| " + BT + '"%-10s %03d" % (a, b)' + BT + " | ✅ 但要把 " + BT + "%-10s" + BT + " 映射成 " + BT + "{a:<10}" + BT + " |"
new3 = "| " + BT + '"%-10s %03d" % (a, b)' + BT + " | ✅ 需映射成 " + BT + 'f"{a:<10} {b:03d}"' + BT + " |"
fixes.append((old3, new3, "映射示例"))

for old, new, label in fixes:
    if old in t:
        t = t.replace(old, new, 1)
        print("  ✅ %s" % label)
    else:
        print("  ❌ %s 没匹配到" % label)
        print("     找的是: %r" % old[:80])

P.write_text(t, encoding="utf-8")
print()
print("README: %d 字 / %d 行" % (len(t), t.count("\n") + 1))
print("代码块边界: %d（%s）" % (t.count(F), "偶数 OK" if t.count(F) % 2 == 0 else "ODD!"))
bad = [i for i, ch in enumerate(t) if ord(ch) < 32 and ch not in ("\n", "\t")]
print("控制字符: %s" % ("0 ✅" if not bad else bad[:5]))
