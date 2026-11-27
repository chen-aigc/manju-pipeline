# -*- coding: utf-8 -*-
"""把三张截图合成一个 PDF 合集（横向，每页一张）。"""
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')

from PIL import Image

DIR = r'D:\deepseek文件区\manju\架构图\截图'
OUT = r'D:\deepseek文件区\manju\架构图\架构图合集.pdf'

files = ['01_总体架构.png', '02_流水线数据流.png', '03_安全与可回溯.png']

images = []
for f in files:
    p = os.path.join(DIR, f)
    if not os.path.exists(p):
        print("  ❌ 缺文件:", f)
        continue
    img = Image.open(p).convert('RGB')
    images.append(img)
    print("  %-24s %dx%d" % (f, img.size[0], img.size[1]))

if not images:
    print("没有图片")
    sys.exit(1)

# 统一宽度，高度按比例（保持清晰，不缩放）
max_w = max(i.size[0] for i in images)
resized = []
for img in images:
    w, h = img.size
    if w != max_w:
        new_h = int(h * max_w / w)
        img = img.resize((max_w, new_h), Image.LANCZOS)
    resized.append(img)

# 保存为 PDF
first, rest = resized[0], resized[1:]
first.save(OUT, 'PDF', resolution=150, save_all=True, append_images=rest)
print()
print("✅ 已生成:", OUT)
print("   大小: %.0f KB" % (os.path.getsize(OUT) / 1024))
print("   页数:", len(resized))
