# -*- coding: utf-8 -*-
"""掘金封面：AI 视频的 10 个坑（信息密度版）。

192x128 能读的信息极少，所以：
    - 主标题最大
    - 坑名用小字列出，只要能看出「很多具体问题」
    - 不做任何促销感的设计
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

from PIL import Image, ImageDraw, ImageFont

OUT = Path(r'D:\deepseek文件区\manju\作品集')


def font(size, bold=False):
    cands = [
        (r'C:\Windows\Fonts\msyhbd.ttc' if bold else r'C:\Windows\Fonts\msyh.ttc'),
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


def draw(w, h, path, dark=True):
    """画封面。

    布局（按比例）：
        顶部 8%    留白
        12-38%     主标题「AI 视频的」
        38-58%     「10 个坑」（超大）
        62-88%     坑名列表（两行）
        底部 5%    「实测数据 + 开源代码」
    """
    s = w / 768.0   # 缩放系数，以 768 宽为基准设计

    if dark:
        bg = (24, 28, 42)
        title_c = (255, 255, 255)
        num_c = (255, 196, 87)
        list_c = (150, 165, 195)
        foot_c = (110, 125, 155)
        accent = (255, 196, 87)
    else:
        bg = (250, 250, 252)
        title_c = (25, 28, 38)
        num_c = (220, 100, 40)
        list_c = (95, 105, 125)
        foot_c = (140, 148, 165)
        accent = (220, 100, 40)

    canvas = Image.new('RGB', (w, h), bg)
    d = ImageDraw.Draw(canvas)

    # 左侧竖线装饰
    d.rectangle([0, int(h * 0.10), int(5 * s), int(h * 0.92)], fill=accent)

    x0 = int(34 * s)

    # 主标题
    f_title = font(int(30 * s), bold=False)
    d.text((x0, int(h * 0.11)), 'AI 视频生成的', fill=title_c, font=f_title)

    # 大数字「10 个坑」
    f_big = font(int(64 * s), bold=True)
    d.text((x0, int(h * 0.30)), '10 个坑', fill=num_c, font=f_big)

    # 坑名列表（两行，小字）
    f_list = font(int(15 * s), bold=False)
    line1 = 'seed 不复现 · 参考图失效 · 写实被拒'
    line2 = '手部崩坏 · 色温突变 · 服装不一致'
    d.text((x0, int(h * 0.64)), line1, fill=list_c, font=f_list)
    d.text((x0, int(h * 0.76)), line2, fill=list_c, font=f_list)

    # 底部
    f_foot = font(int(13 * s), bold=True)
    d.text((x0, int(h * 0.875)), '实测数据 + 开源代码', fill=foot_c, font=f_foot)

    canvas.save(path, quality=96)
    print('生成: %s  %dx%d  %.0f KB'
          % (path.name, w, h, path.stat().st_size / 1024))


# 掘金实际尺寸
draw(192, 128, OUT / '掘金封面_A_192x128.jpg', dark=True)
# 高清版（上传用这个）
draw(768, 512, OUT / '掘金封面_A_768x512.jpg', dark=True)
# 高清版浅色
draw(768, 512, OUT / '掘金封面_A_浅色_768x512.jpg', dark=False)

print()
print('=== 小尺寸预览（放大看）===')
# 生成对比图：192x128 原尺寸 + 4 倍放大
srcs = [
    (OUT / '掘金封面_A_192x128.jpg', '192x128 实际'),
    (OUT / '掘金封面_A_768x512.jpg', '768x512 源图'),
]
thumbs = []
for p, label in srcs:
    if p.exists():
        im = Image.open(p).convert('RGB')
        thumbs.append((im, label))

W = 192 + 20 + 400
H = 300
canvas = Image.new('RGB', (W, H), (240, 240, 240))
d = ImageDraw.Draw(canvas)
f = font(17)

x = 10
for im, label in thumbs:
    if im.width == 192:
        canvas.paste(im, (x, 40))
        canvas.paste(im.resize((384, 256), Image.NEAREST), (x, 40))
        x += 400
    else:
        canvas.paste(im.resize((280, 187), Image.LANCZOS), (x, 40))
        x += 300

out = OUT / '_封面A预览.jpg'
canvas.save(out, quality=93)
print('对比图:', out)
