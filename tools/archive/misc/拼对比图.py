# -*- coding: utf-8 -*-
"""把 40 张拼成 4 张对比图（每张 10 镜，带编号和场景/类型标签）"""
import sys
import os
import json
from PIL import Image, ImageDraw, ImageFont

sys.stdout.reconfigure(encoding='utf-8')

SRC = r'D:\deepseek文件区\manju\_全量_40镜'
META = os.path.join(SRC, '_meta.json')
OUT = r'D:\deepseek文件区\manju\_全量_对比图'
os.makedirs(OUT, exist_ok=True)

meta = {m['index']: m for m in json.load(open(META, encoding='utf-8'))}

CELL = 300
COLS, ROWS = 5, 2
PAD = 6
HEADER = 26

font = None
for cand in (r'C:\Windows\Fonts\msyh.ttc', r'C:\Windows\Fonts\simhei.ttf',
             r'C:\Windows\Fonts\arial.ttf'):
    if os.path.exists(cand):
        try:
            font = ImageFont.truetype(cand, 16)
            break
        except Exception:
            pass
if font is None:
    font = ImageFont.load_default()

print('字体:', '已加载' if font else '默认')

for page in range(4):
    sheet = Image.new('RGB', (COLS * (CELL + PAD) + PAD,
                              ROWS * (CELL + HEADER + PAD) + PAD),
                      (28, 28, 30))
    d = ImageDraw.Draw(sheet)
    for k in range(10):
        idx = page * 10 + k + 1
        r, c = divmod(k, COLS)
        x = PAD + c * (CELL + PAD)
        y = PAD + r * (CELL + HEADER + PAD)
        m = meta.get(idx)
        if not m:
            continue
        p = m.get('path') or os.path.join(SRC, 'shot%02d.png' % idx)
        if not os.path.exists(p):
            continue
        im = Image.open(p).convert('RGB').resize((CELL, CELL), Image.LANCZOS)
        sheet.paste(im, (x, y + HEADER))
        label = '#%02d %s %s' % (idx, m.get('scene', ''), m.get('shot_type', ''))
        d.text((x + 4, y + 4), label, fill=(240, 240, 240), font=font)
        # 双人标记
        if len(m.get('characters') or []) >= 2:
            d.text((x + CELL - 22, y + CELL + 4), '2P', fill=(255, 210, 90), font=font)
    out = os.path.join(OUT, 'sheet%d.png' % (page + 1))
    sheet.save(out, quality=92)
    print('  %s  %dx%d' % (out, sheet.width, sheet.height))
print()
print('输出目录:', OUT)
