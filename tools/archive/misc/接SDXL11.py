# -*- coding: utf-8 -*-
"""修正风格锚定：去 anime screencap / muted colors（会出剪影和灰暗），
改成"正面受光"类描述。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\image_gen.py'
t = io.open(P, encoding='utf-8').read()
o = t

old = '''STYLE_TAIL_SDXL = ("anime screencap, 2d anime illustration, consistent art style, "
                   "soft shadows, detailed shading, muted natural colors")'''
new = '''# 锚定要「正面受光 + 清晰面部」，否则 SDXL 会画成背光剪影。
# 禁用词（实测都变差）：
#   anime screencap / film still  → 远景剪影
#   muted natural colors          → 整体灰暗
#   flat lighting / cel shading   → 平涂版画
STYLE_TAIL_SDXL = ("2d anime illustration, consistent art style, "
                   "detailed shading, clean colors, "
                   "faces clearly lit, soft key light, sharp focus")'''

if old in t:
    t = t.replace(old, new, 1)
    io.open(P, 'w', encoding='utf-8').write(t)
    print('已替换风格锚定，%d -> %d' % (len(o), len(t)))
else:
    print('锚点未命中')

sys.path.insert(0, r'D:\deepseek文件区\manju\src')
for m in ('manju.config', 'manju.image_gen'):
    sys.modules.pop(m, None)
import json
import manju.image_gen as ig
j = json.load(open(r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\script_优化版2.json', encoding='utf-8'))
pos, _ = ig.build_prompts(j['shots'][5])
print()
print('#6 (%d 词):' % len(pos.split()))
print(pos)
