# -*- coding: utf-8 -*-
"""给监控项目两个页面加页脚署名（Font Awesome CC BY 4.0 要求）。

为什么加页脚而不是只写 README：
    CC BY 4.0 要求「以合理方式署名」。放在每个页面的页脚是最稳的做法 ——
    别人打开页面就能看到来源，不依赖他是否读了 README。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

TPL = Path(r"D:\deepseek文件区\github-it-monitor\templates")

FOOTER = """
<div style="text-align:center;padding:12px 0 18px;font-size:11px;color:#8a97a6">
  图标 by <a href="https://fontawesome.com" target="_blank" rel="noopener"
  style="color:#8a97a6;text-decoration:underline">Font Awesome Free</a> (CC BY 4.0)
  · UI 框架 <a href="https://getbootstrap.com" target="_blank" rel="noopener"
  style="color:#8a97a6;text-decoration:underline">Bootstrap</a> (MIT)
</div>
"""


def main():
    for name in ("index.html", "login.html"):
        p = TPL / name
        t = p.read_text(encoding="utf-8")
        if "Font Awesome Free" in t:
            print("  - %s 已有署名" % name)
            continue
        if "</body>" not in t:
            print("  ⚠️ %s 找不到 </body>" % name)
            continue
        t = t.replace("</body>", FOOTER.strip() + "\n" + "</body>", 1)
        p.write_text(t, encoding="utf-8")
        print("  ✅ %s 加了页脚署名" % name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
