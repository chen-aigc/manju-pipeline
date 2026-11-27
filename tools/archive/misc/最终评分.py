# -*- coding: utf-8 -*-
"""最终评分 + 全 40 镜总览图"""
import sys
import os
import json
from PIL import Image, ImageDraw, ImageFont

sys.stdout.reconfigure(encoding='utf-8')

SRC = r'D:\deepseek文件区\manju\_全量_40镜'
META = os.path.join(SRC, '_meta.json')
OUT = r'D:\deepseek文件区\manju\_全量_最终'

FINAL = {
    1: 3, 2: 2, 3: 4, 4: 4, 5: 2, 6: 5, 7: 4, 8: 3, 9: 4, 10: 3,
    11: 3, 12: 5, 13: 2, 14: 4, 15: 3, 16: 2, 17: 3, 18: 4, 19: 4, 20: 4,
    21: 5, 22: 4, 23: 3, 24: 3, 25: 4, 26: 5, 27: 4, 28: 4, 29: 3, 30: 4,
    31: 3, 32: 5, 33: 4, 34: 3, 35: 2, 36: 2, 37: 4, 38: 2, 39: 3, 40: 5,
}

NOTE = {
    2: '特写仍半身', 5: '过肩只剩一人', 13: '特写半身、男性化不足',
    16: '特写变全身', 35: '死物出现现代长凳', 36: '空镜仍有白沙发',
    38: '特写半身',
}

meta = {m['index']: m for m in json.load(open(META, encoding='utf-8'))}
good = [i for i, s in FINAL.items() if s >= 4]
half = [i for i, s in FINAL.items() if s == 3]
bad = [i for i, s in FINAL.items() if s <= 2]

print('=' * 76)
print('断剑月白 第1章 40 镜  最终评分（三轮迭代后）')
print('=' * 76)
print()
print('  ✅ 可直接用 (4~5)   %2d / 40   %4.0f%%' % (len(good), len(good) / 40 * 100))
print('  🟡 微调可用 (3)     %2d / 40   %4.0f%%' % (len(half), len(half) / 40 * 100))
print('  ❌ 需重跑 (1~2)     %2d / 40   %4.0f%%' % (len(bad), len(bad) / 40 * 100))
print()
print('  首轮（未优化）：30% / 25% / 45%')
print('  现在：          %.0f%% / %.0f%% / %.0f%%'
      % (len(good) / 40 * 100, len(half) / 40 * 100, len(bad) / 40 * 100))
print()
print('  仍需重跑的 %d 镜：' % len(bad))
for i in bad:
    m = meta.get(i, {})
    print('    #%-2d %-8s %-5s %s' % (i, m.get('scene', ''), m.get('shot_type', ''), NOTE.get(i, '')))

# 总览图：8 列 x 5 行
os.makedirs(OUT, exist_ok=True)
CELL, PAD, HEADER = 190, 4, 22
COLS, ROWS = 8, 5
font = ImageFont.truetype(r'C:\Windows\Fonts\msyh.ttc', 14)
sh = Image.new('RGB', (COLS * (CELL + PAD) + PAD, ROWS * (CELL + HEADER + PAD) + PAD), (24, 24, 26))
d = ImageDraw.Draw(sh)
for idx in range(1, 41):
    k = idx - 1
    r, c = divmod(k, COLS)
    x = PAD + c * (CELL + PAD)
    y = PAD + r * (CELL + HEADER + PAD)
    p = os.path.join(SRC, 'shot%02d.png' % idx)
    if not os.path.exists(p):
        continue
    sh.paste(Image.open(p).convert('RGB').resize((CELL, CELL), Image.LANCZOS), (x, y + HEADER))
    s = FINAL[idx]
    color = (120, 230, 120) if s >= 4 else ((255, 210, 90) if s == 3 else (255, 90, 90))
    mark = 'OK' if s >= 4 else ('~' if s == 3 else 'X')
    d.text((x + 3, y + 3), '#%02d %s %d' % (idx, mark, s), fill=color, font=font)
f = os.path.join(OUT, 'all40.png')
sh.save(f, quality=90)
print()
print('总览图:', f, '%dx%d' % (sh.width, sh.height))

json.dump([{'index': i, 'score': FINAL[i], 'note': NOTE.get(i, '')} for i in range(1, 41)],
          open(os.path.join(SRC, '评分_最终.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=2)
print('评分:', os.path.join(SRC, '评分_最终.json'))
