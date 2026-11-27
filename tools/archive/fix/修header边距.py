# -*- coding: utf-8 -*-
"""修 header 左边距：让 brand 图标和正文对齐。

问题：
    header { padding: 14px 0 14px; }   ← 左右 padding 是 0
    而正文在 .wrap 里 { max-width: 1100px; margin: 0 auto; padding: 20px; }
    所以品牌图标贴着窗口最左边，跟下面的卡片左边线差 20px，看着很别扭。

修法：
    header 的左右内边距算成和 .wrap 一样：
        max(20px, (100vw - 1100px) / 2 + 20px)
    · 窄屏（< 1100）：就是 20px，和正文对齐
    · 宽屏：跟着 .wrap 居中，也和正文对齐
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\src\manju\web\static\app\css\layout.css")
t = P.read_text(encoding="utf-8")

OLD = """header { display: flex; align-items: center; gap: 16px;
           padding: 14px 0 14px;
           position: sticky; top: 0; z-index: 40;"""

NEW = """header { display: flex; align-items: center; gap: 16px;
           /* 左右内边距要和 .wrap 对齐：
                .wrap 是 max-width 1100 + 居中 + padding 20，
                所以内容的左边缘在 max(20px, (100vw-1100)/2 + 20px)。
              写 0 的话品牌图标会贴着窗口最左边，和下面卡片差 20px。 */
           padding: 14px max(20px, calc((100vw - 1100px) / 2 + 20px));
           position: sticky; top: 0; z-index: 40;"""

if "和 .wrap 对齐" in t:
    print("  ⏭ 已改过")
elif OLD in t:
    t = t.replace(OLD, NEW, 1)
    P.write_text(t, encoding="utf-8")
    print("  ✅ header 左右 padding 改成和 .wrap 对齐")
else:
    print("  ❌ 没匹配到")

# 看现在的结果
print()
print("  修改后的 header 规则:")
L = P.read_text(encoding="utf-8").split("\n")
for i, ln in enumerate(L):
    if ln.startswith("header {"):
        for k in range(i, min(len(L), i + 10)):
            print("   ", L[k])
            if "}" in L[k]:
                break
        break
