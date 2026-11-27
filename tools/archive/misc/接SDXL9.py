# -*- coding: utf-8 -*-
"""SDXL 风格锚定：
   ① 固定风格尾缀（压住画风漂移，但避开会导致平涂的 flat/cel 词）
   ② 固定 seed 采样（整集同一 base seed + 固定步长，提升一致性）
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

CFG = r'D:\deepseek文件区\manju\src\manju\config.py'
IMG = r'D:\deepseek文件区\manju\src\manju\image_gen.py'
log = []

# ---------- config：seed 参数 ----------
c = io.open(CFG, encoding='utf-8').read()
c0 = c
if 'SDXL_BASE_SEED' not in c:
    anchor = 'SDXL_CFG = float(env("SDXL_CFG", "6.0"))'
    add = anchor + '''
# 整集一致性：同一 base seed + 固定步长偏移
# 实测同一集用固定 seed 家族，人物脸和画风都更稳
SDXL_BASE_SEED = int(env("SDXL_BASE_SEED", "20261030"))
SDXL_SEED_STRIDE = int(env("SDXL_SEED_STRIDE", "7919"))'''
    if anchor in c:
        c = c.replace(anchor, add, 1)
        log.append('OK   config: 加 SDXL_BASE_SEED / SDXL_SEED_STRIDE')
    else:
        log.append('SKIP config: 锚点未命中')
else:
    log.append('SKIP config: 已存在')
if c != c0:
    io.open(CFG, 'w', encoding='utf-8').write(c)

# ---------- image_gen：风格尾缀 ----------
t = io.open(IMG, encoding='utf-8').read()
t0 = t

if 'STYLE_TAIL_SDXL' not in t:
    anchor = 'NEG_SDXL = ('
    tail = '''# 风格锚定：整集用同一串，压住画风漂移。
# ⚠ 不要写 flat lighting / cel shading / clean lineart ——
#   实测会把 SDXL 推成平涂版画，比 SD1.5 还差。
STYLE_TAIL_SDXL = ("anime screencap, 2d anime illustration, consistent art style, "
                   "soft shadows, detailed shading, muted natural colors")

NEG_SDXL = ('''
    if anchor in t:
        t = t.replace(anchor, tail, 1)
        log.append('OK   image_gen: 新增 STYLE_TAIL_SDXL')
    else:
        log.append('SKIP image_gen: NEG_SDXL 锚点未命中')
else:
    log.append('SKIP image_gen: STYLE_TAIL_SDXL 已存在')

# 拼进正向
old = '''    positive = ("masterpiece, best quality, very aesthetic, absurdres, anime style, "
                + ", ".join(b for b in body if b))'''
new = '''    positive = ("masterpiece, best quality, very aesthetic, absurdres, anime style, "
                + ", ".join(b for b in body if b)
                + ", " + STYLE_TAIL_SDXL)'''
if old in t:
    t = t.replace(old, new, 1)
    log.append('OK   image_gen: 尾缀拼进正向')
else:
    log.append('SKIP image_gen: 正向拼接锚点未命中')

if t != t0:
    io.open(IMG, 'w', encoding='utf-8').write(t)
    print('image_gen 已写入 %d -> %d' % (len(t0), len(t)))
print()
for l in log:
    print(' ', l)

sys.path.insert(0, r'D:\deepseek文件区\manju\src')
for m in ('manju.config', 'manju.image_gen'):
    sys.modules.pop(m, None)
import json
import manju.config as cc
import manju.image_gen as ig
j = json.load(open(r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\script_优化版2.json', encoding='utf-8'))
print()
print('IMAGE_MODEL =', cc.IMAGE_MODEL, ' base_seed =', getattr(cc, 'SDXL_BASE_SEED', '?'),
      ' stride =', getattr(cc, 'SDXL_SEED_STRIDE', '?'))
pos, _ = ig.build_prompts(j['shots'][5])
print('#6 词数:', len(pos.split()))
print(pos)
