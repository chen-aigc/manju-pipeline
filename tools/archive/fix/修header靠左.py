# -*- coding: utf-8 -*-
"""header 左边距：改成固定值，让品牌图标靠左。

上一版用 max(20px, calc((100vw-1100px)/2+20px)) 是让 header 和正文对齐，
但宽窗口下会跟着正文一起推到中间（1880 宽时左边距 410px），看着太空。

现在改成固定 32px：品牌图标始终靠左，正文保持居中。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\src\manju\web\static\app\css\layout.css")
t = P.read_text(encoding="utf-8")

OLD = """           /* 左右内边距要和 .wrap 对齐：
                .wrap 是 max-width 1100 + 居中 + padding 20，
                所以内容的左边缘在 max(20px, (100vw-1100)/2 + 20px)。
              写 0 的话品牌图标会贴着窗口最左边，和下面卡片差 20px。 */
           padding: 14px max(20px, calc((100vw - 1100px) / 2 + 20px));"""

NEW = """           /* 左边距固定 32px：品牌图标靠左。
              不跟正文一起居中 —— 宽窗口下正文会跑到中间去，
              header 跟着跑的话左边会空一大块。 */
           padding: 14px 32px;"""

if "左边距固定 32px" in t:
    print("  ⏭ 已改过")
elif OLD in t:
    t = t.replace(OLD, NEW, 1)
    P.write_text(t, encoding="utf-8")
    print("  ✅ header 左边距改成固定 32px")
else:
    print("  ❌ 没匹配到")
    sys.exit(1)

print()
L = P.read_text(encoding="utf-8").split("\n")
for i, ln in enumerate(L):
    if ln.startswith("header {"):
        for k in range(i, min(len(L), i + 10)):
            print("   ", L[k])
            if "}" in L[k]:
                break
        break
