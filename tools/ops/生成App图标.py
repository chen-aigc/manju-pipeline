# -*- coding: utf-8 -*-
"""把新设计图做成 Android App 图标，并写进 uni-app 工程的 manifest。

为什么要裁切：
    原图 2048×1832（比例 1.118），不是正方形。App 图标必须是 1:1，
    直接拉伸会让服务器和光环变形，所以取**中心正方形**裁切
    （主体「服务器 + 断点弧 + 网络节点」正好在中间，左右各裁掉一点虚化背景）。

输出：
    unpackage/res/icons/72x72.png   (hdpi)
    96x96 / 144x144 / 192x192       (xhdpi / xxhdpi / xxxhdpi)
    1024x1024.png                   (商店/桌面高清备用)
    static/icon-1024.png            (工程内留一份源，方便以后改)
"""
import sys
from pathlib import Path

from PIL import Image

sys.stdout.reconfigure(encoding="utf-8")

SRC = Path(r"C:\Users\ASUS\.dsh\attachments\v1\objects\22\2286d980c684ea577cce476b680b51a9e7c48ab9a06d06def41ceeb82a03a0a5")
PROJ = Path(r"D:\HBuilderX\HBuilderX\AssetMonitorUni")
ICON_DIR = PROJ / "unpackage" / "res" / "icons"
STATIC_DIR = PROJ / "static"


def main():
    img = Image.open(SRC).convert("RGBA")
    w, h = img.size

    # 中心正方形裁切
    side = min(w, h)
    left = (w - side) // 2
    top = (h - side) // 2
    square = img.crop((left, top, left + side, top + side))
    print("  中心裁切: %dx%d → %dx%d 正方形" % (w, h, side, side))

    master = square.resize((1024, 1024), Image.LANCZOS)
    ICON_DIR.mkdir(parents=True, exist_ok=True)
    STATIC_DIR.mkdir(parents=True, exist_ok=True)

    # 工程内留源图 + 商店图
    master.save(STATIC_DIR / "icon-1024.png", "PNG", optimize=True)
    print("  ✅ static/icon-1024.png（源图，1024）")

    for size in (72, 96, 144, 192):
        out = ICON_DIR / ("%dx%d.png" % (size, size))
        master.resize((size, size), Image.LANCZOS).save(out, "PNG", optimize=True)
        print("  ✅ unpackage/res/icons/%s" % out.name)

    master.save(ICON_DIR / "1024x1024.png", "PNG", optimize=True)
    print("  ✅ unpackage/res/icons/1024x1024.png（商店图）")

    # 顺手把页面左上角那个 fa-server 小图标也用同一张？不做 —— 那是字体图标，保持轻量
    return 0


if __name__ == "__main__":
    sys.exit(main())
