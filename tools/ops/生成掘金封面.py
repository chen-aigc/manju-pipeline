# -*- coding: utf-8 -*-
"""生成掘金第二篇文章封面（1200×600，严谨风格）。

设计取舍（每次改动的原因都记在这，避免下次又绕回去）：
    第 1 版：大数字 + 右下角条形 → 两者抢同一水平带，1.44 压到标签上
    第 2 版：标签移到条形上方 → 不重叠了，但标题还是「LoRA 训练吞吐优化」
    第 3 版：标题改成「LoRA 训练：14.49 → 1.44 秒/步」
             → 标题已有数字，中间那排大数字就重复了，删掉
             → 省出的高度给条形图，三组数据更清楚

最终结构：
    左上环境标签 / 大标题（含关键数字）/ 一行结论 / 三条实测横条 / 署名
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

from PIL import Image, ImageDraw, ImageFont

W, H = 1200, 600
BG = (13, 17, 26)
GRID = (23, 29, 42)
ACCENT = (64, 196, 155)
WARN = (232, 112, 92)
MID = (208, 168, 84)
TEXT = (233, 237, 245)
SUB = (138, 150, 170)

F_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"
F_REG = r"C:\Windows\Fonts\msyh.ttc"
F_MONO = r"C:\Windows\Fonts\consolab.ttf"

OUT_DIR = Path(r"D:\deepseek文件区\求职材料\封面")
OUT_DIR.mkdir(parents=True, exist_ok=True)

# 实测数据（训练日志实测，见文章第 7 节）
ROWS = [
    ("workers=2 · 512×768", 14.49, WARN),
    ("workers=2 · 512×512（探针最优）", 9.30, MID),
    ("workers=0 · 512×768", 1.44, ACCENT),
]


def font(path, size):
    return ImageFont.truetype(path, size)


def main():
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    for x in range(0, W, 40):
        d.line([(x, 0), (x, H)], fill=GRID, width=1)
    for y in range(0, H, 40):
        d.line([(0, y), (W, y)], fill=GRID, width=1)

    L = 64

    # ---------- 环境标签 ----------
    d.text((L, 48),
           "RTX 3060 Laptop  ·  PyTorch 2.5.1+cu121  ·  Windows  ·  32 张图 / 1200 步",
           font=font(F_REG, 21), fill=SUB)

    # ---------- 主标题（含关键数字）----------
    d.text((L, 94), "LoRA 训练：14.49 → 1.44 秒/步",
           font=font(F_BOLD, 56), fill=TEXT)

    # ---------- 一行结论 ----------
    f_con = font(F_REG, 26)
    d.text((L, 176), "1200 步从 4.8 小时降到 29 分钟，约 10 倍",
           font=f_con, fill=ACCENT)

    # ---------- 三条实测横条 ----------
    bar_x = L
    bar_w_max = W - L - 130
    max_v = max(r[1] for r in ROWS)
    y0 = 246
    gap = 92
    bar_h = 22

    f_lab = font(F_REG, 19)
    f_val = font(F_MONO, 22)

    for i, (label, v, color) in enumerate(ROWS):
        y = y0 + i * gap
        d.text((L, y), label, font=f_lab, fill=SUB)
        w = max(int(bar_w_max * (v / max_v)), 6)
        d.rounded_rectangle([bar_x, y + 26, bar_x + w, y + 26 + bar_h],
                            radius=4, fill=color)
        d.text((bar_x + w + 12, y + 22), "%.2f" % v, font=f_val, fill=TEXT)

    # ---------- 署名 ----------
    sign = "chen-aigc  ·  github.com/chen-aigc/manju-pipeline"
    f_sign = font(F_REG, 20)
    sw = d.textlength(sign, font=f_sign)
    d.text((W - L - sw, H - 50), sign, font=f_sign, fill=SUB)

    p1 = OUT_DIR / "封面_训练提速_1200x600.png"
    img.save(p1, quality=95)
    print("  ✅ %s (%.0f KB)" % (p1.name, p1.stat().st_size / 1024))

    p2 = OUT_DIR / "封面_训练提速_1200x800.png"
    img.resize((1200, 800), Image.LANCZOS).save(p2, quality=95)
    print("  ✅ %s (%.0f KB)" % (p2.name, p2.stat().st_size / 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())
