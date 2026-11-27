# -*- coding: utf-8 -*-
"""给 spend.py 的模块说明补一段「和 usage.db 的分工」。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\src\manju\core\spend.py")
L = P.read_text(encoding="utf-8").split("\n")

if any("和 usage.db 的分工" in ln for ln in L):
    print("  ⏭ 已存在")
    sys.exit(0)

NOTE = [
    "",
    "和 usage.db 的分工（重要）：",
    "    界面上的「今日花费 / 累计花费 / 按天明细」已经改成从 usage.db 读，",
    "    因为那边是逐条明细、能追溯到具体调用，不含「未知成本的上限估算」，",
    "    数字更准。这个模块现在主要负责三件事：",
    "        1. 任务/镜头维度的成本分摊（job_summary / shot_summary）",
    "        2. 预算告警（check_alerts）",
    "        3. 日限额检查（daily_summary 还被 /api/alerts 用，别删）",
]

# 找模块 docstring 的结束行（第一个 `"""` 出现两次）
first = None
second = None
for i, ln in enumerate(L):
    if ln.strip().startswith('"""'):
        if first is None:
            first = i
        elif i != first:
            second = i
            break
if second is None:
    print("❌ 找不到模块 docstring")
    sys.exit(1)

new_L = L[:second] + NOTE + L[second:]
P.write_text("\n".join(new_L), encoding="utf-8")
print("  ✅ 插入 %d 行说明（插在 docstring 结尾前）" % len(NOTE))

import py_compile
try:
    py_compile.compile(str(P), doraise=True)
    print("  ✅ 编译通过")
except Exception as exc:  # noqa: BLE001
    print("  ❌ 编译失败:", exc)
