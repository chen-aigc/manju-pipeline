# -*- coding: utf-8 -*-
"""生成掘金封面 192x128（3:2）。

尺寸太小，必须极简：只放最重要的两个数字。
另外生成一张 4 倍放大的 768x512 版本（掘金会自己缩，清晰度更好）。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

from PIL import Image, ImageDraw, ImageFont

OUT = Path(r'D:\deepseek文件区\manju\作品集')
OUT.mkdir(exist_ok=True)


def font(size, bold=False):
    cands = [
        r'C:\Windows\Fonts\msyhbd.ttc' if bold else r'C:\Windows\Fonts\msyh.ttc',
        r'C:\Windows\Fonts\msyhbd.ttc',
        r'C:\Windows\Fonts\simhei.ttf',
    ]
    for c in cands:
        if Path(c).exists():
            try:
                return ImageFont.truetype(c, size)
            except Exception:  # noqa: BLE001
                continue
    return ImageFont.load_default()


def draw_cover(w, h, path):
    """画封面：深蓝底 + 金色大数字 + 白字。"""
    # 放大倍数
    scale = w / 192.0

    canvas = Image.new('RGB', (w, h), (23, 37, 84))   # 深蓝
    d = ImageDraw.Draw(canvas)

    # 顶部一条渐变色带（用矩形模拟）
    for i in range(int(6 * scale)):
        c = int(60 + i * 6)
        d.line([(0, i), (w, i)], fill=(23, 37, 84 + min(30, c)))

    # 主数字：168
    num_font = font(int(56 * scale), bold=True)
    d.text((int(18 * scale), int(20 * scale)), '¥168',
           fill=(255, 214, 102), font=num_font)

    # 副标题：一集 40 镜
    sub_font = font(int(17 * scale), bold=True)
    d.text((int(18 * scale), int(82 * scale)), '一集 40 镜',
           fill=(255, 255, 255), font=sub_font)

    # 底部小字
    tiny_font = font(int(12 * scale))
    d.text((int(18 * scale), int(103 * scale)), '人力只花 15 分钟',
           fill=(180, 200, 230), font=tiny_font)

    # 右下角装饰：AI 漫剧
    tag_font = font(int(11 * scale))
    d.text((w - int(62 * scale), h - int(18 * scale)), 'AI 漫剧管线',
           fill=(140, 165, 200), font=tag_font)

    canvas.save(path, quality=95)
    print('生成: %s  %dx%d  %.0f KB'
          % (path.name, w, h, path.stat().st_size / 1024))


# 掘金建议尺寸
draw_cover(192, 128, OUT / '掘金封面_192x128.jpg')

# 大尺寸版（清晰度更好，掘金会自己缩）
draw_cover(768, 512, OUT / '掘金封面_768x512.jpg')

# 再生成一版备选：浅色主题
canvas = Image.new('RGB', (768, 512), (248, 250, 252))
d = ImageDraw.Draw(canvas)

d.text((60, 60), '¥168', fill=(30, 80, 160), font=font(200, bold=True))
d.text((60, 300), '一集 40 镜', fill=(40, 45, 55), font=font(60, bold=True))
d.text((60, 390), '人力 15 分钟 | 开源', fill=(120, 130, 145), font=font(38))
canvas.save(OUT / '掘金封面_浅色_768x512.jpg', quality=95)
print('生成: 掘金封面_浅色_768x512.jpg')
