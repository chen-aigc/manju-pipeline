# -*- coding: utf-8 -*-
"""检查线上首页：新模板（页脚署名）是否生效、页面里有没有角色图引用。

背景：用户上传 templates 后看到页面上叠了两个日系角色图，
需要区分「页面本身带了角色图」还是「浏览器插件（桌宠/Live2D）」叠加的。
"""
import re
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0"


def main():
    req = urllib.request.Request("https://chen-itops.cn/", headers={"User-Agent": UA})
    html = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "replace")

    print("  线上首页长度: %d 字节" % len(html))
    checks = {
        "页脚署名 Font Awesome Free": "Font Awesome Free" in html,
        "页脚署名 CC BY 4.0": "CC BY 4.0" in html,
        "Bootstrap CDN": "bootstrap.min.css" in html,
        "强制改密 forcePasswordChange": "forcePasswordChange" in html,
        "font-family sans-serif": "font-family: sans-serif" in html,
    }
    for k, v in checks.items():
        print("  %-34s %s" % (k, "✅ 有" if v else "❌ 无"))

    # 页面里到底引用了哪些图片
    imgs = re.findall(r"<img[^>]*?src=[\"']([^\"']+)", html)
    print("  <img> 引用: %s" % (imgs or "无（页面不含图片）"))

    exts = re.findall(r"[^\"'\s>]+\.(?:png|webp|jpg|jpeg|gif|svg)", html)
    print("  图片类文件引用: %s" % (sorted(set(exts)) or "无"))

    # 打印页脚片段确认
    if "Font Awesome Free" in html:
        idx = html.find("Font Awesome Free")
        print()
        print("  页脚片段（前后各 120 字）:")
        print("    %s" % html[max(0, idx - 120):idx + 120].replace("\n", " "))

    print()
    if not imgs and not exts:
        print("  结论：页面本身不含任何角色图/图片 → 截图里的角色是浏览器扩展叠加的")
    return 0


if __name__ == "__main__":
    sys.exit(main())
