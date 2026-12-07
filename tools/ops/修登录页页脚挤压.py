# -*- coding: utf-8 -*-
"""修登录页被页脚挤扁的问题（手机上卡片只剩一半宽）。

根因：
    login.html 的 body 是 `display:flex; align-items:center; justify-content:center`，
    我昨晚加的页脚 <div> 直接挂在 body 下 → 成了第二个 flex 项，
    和登录卡**并排**显示，把卡片挤到一半宽（手机上尤其明显：
    标题折成两行、输入框 placeholder 被截断、页脚文字溢出到卡片右边）。

修法：
    1) 页脚改成 position:fixed 贴底 —— 脱离 flex 流，不再抢宽度
    2) body 加 flex-direction: column —— 将来再加元素也只往下排，不会左右挤
    3) 顺带把页脚字号/换行调好，避免窄屏溢出
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

LOGIN = Path(r"D:\deepseek文件区\github-it-monitor\templates\login.html")

OLD_BODY = ("        body { background: linear-gradient(135deg, #0f2027, #203a43, #2c5364); "
            "height: 100vh; display: flex; align-items: center; justify-content: center;")
NEW_BODY = ("        body { background: linear-gradient(135deg, #0f2027, #203a43, #2c5364); "
            "min-height: 100vh; display: flex; flex-direction: column; "
            "align-items: center; justify-content: center;")

OLD_FOOTER = """<div style="text-align:center;padding:12px 0 18px;font-size:11px;color:#8a97a6">
  图标 by <a href="https://fontawesome.com" target="_blank" rel="noopener"
  style="color:#8a97a6;text-decoration:underline">Font Awesome Free</a> (CC BY 4.0)
  · UI 框架 <a href="https://getbootstrap.com" target="_blank" rel="noopener"
  style="color:#8a97a6;text-decoration:underline">Bootstrap</a> (MIT)
</div>"""

NEW_FOOTER = """<!-- 页脚必须 position:fixed：body 是 flex 容器，
     普通 div 会变成第二个 flex 项，把登录卡挤成一半宽（2026-12-07 手机上踩到） -->
<div style="position:fixed;left:0;right:0;bottom:6px;padding:0 12px;text-align:center;
            font-size:10px;line-height:1.6;color:#8a97a6">
  图标 by <a href="https://fontawesome.com" target="_blank" rel="noopener"
  style="color:#8a97a6;text-decoration:underline">Font Awesome Free</a> (CC BY 4.0)
  · UI 框架 <a href="https://getbootstrap.com" target="_blank" rel="noopener"
  style="color:#8a97a6;text-decoration:underline">Bootstrap</a> (MIT)
</div>"""


def main():
    t = LOGIN.read_text(encoding="utf-8")
    n = 0
    if OLD_BODY in t:
        t = t.replace(OLD_BODY, NEW_BODY, 1)
        print("  ✅ body 加 flex-direction: column")
        n += 1
    else:
        print("  ⚠️ body 锚点未匹配（可能已改过）")

    if OLD_FOOTER in t:
        t = t.replace(OLD_FOOTER, NEW_FOOTER, 1)
        print("  ✅ 页脚改成 position:fixed（脱离 flex 流）")
        n += 1
    else:
        print("  ⚠️ 页脚锚点未匹配")

    if n:
        LOGIN.write_text(t, encoding="utf-8")
    print("  改动 %d 处；login.html 现在 %d 行" % (n, len(t.split("\n"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
