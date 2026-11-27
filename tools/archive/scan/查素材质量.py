# -*- coding: utf-8 -*-
"""检查 8 张素材的尺寸和质量。"""
import sys

sys.stdout.reconfigure(encoding='utf-8')

from pathlib import Path

from PIL import Image

D = Path(r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\images')

print("=" * 72)
print("素材检查")
print("=" * 72)
print()

files = sorted(D.glob("shot_*.png"))
for p in files:
    sz = p.stat().st_size
    try:
        img = Image.open(p)
        w, h = img.size
        mode = img.mode

        # 估算信息量（用文件大小 / 像素数，判断是否纯色）
        bits_per_px = sz * 8 / (w * h) if w * h else 0

        # 检测是否纯色（取中心区域方差）
        small = img.convert('RGB').resize((32, 32))
        px = list(small.getdata())
        r_vals = [c[0] for c in px]
        variance = max(r_vals) - min(r_vals)

        quality = "空占位" if bits_per_px < 0.05 else (
            "低" if bits_per_px < 0.5 else
            "中" if bits_per_px < 1.5 else "高")

        print("  %-14s %4dx%-4d %-5s %8d B  %.2f bpp  方差%3d  %s"
              % (p.name, w, h, mode, sz, bits_per_px, variance, quality))
    except Exception as e:
        print("  %-14s ❌ 无法打开: %r" % (p.name, str(e)[:60]))

print()
print("=" * 72)
