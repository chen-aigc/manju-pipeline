# -*- coding: utf-8 -*-
"""把风格尾缀移到正向开头（68 词上限会砍末尾）"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\image_gen.py'
t = io.open(P, encoding='utf-8').read()
o = t

old = '''    positive = ("masterpiece, best quality, very aesthetic, absurdres, anime style, "
                + ", ".join(b for b in body if b)
                + ", " + STYLE_TAIL_SDXL)'''
new = '''    # 风格尾缀必须放前面：68 词上限会砍掉末尾，放最后等于没写
    positive = ("masterpiece, best quality, very aesthetic, absurdres, anime style, "
                + STYLE_TAIL_SDXL + ", "
                + ", ".join(b for b in body if b))'''

if old in t:
    t = t.replace(old, new, 1)
    io.open(P, 'w', encoding='utf-8').write(t)
    print('OK 风格尾缀已提前，长度 %d -> %d' % (len(o), len(t)))
else:
    print('锚点未命中')

sys.path.insert(0, r'D:\deepseek文件区\manju\src')
for m in ('manju.config', 'manju.image_gen'):
    sys.modules.pop(m, None)
import json
import manju.image_gen as ig

j = json.load(open(r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\script_优化版2.json', encoding='utf-8'))
print()
for i in (6, 14, 34):
    pos, _ = ig.build_prompts(j['shots'][i - 1])
    print('#%d (%d 词)' % (i, len(pos.split())))
    print('  ', pos)
    print()
