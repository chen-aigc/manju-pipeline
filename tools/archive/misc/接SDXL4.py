# -*- coding: utf-8 -*-
"""修 SDXL 接入的两个问题：
   1. generate_one 默认尺寸没走 image_gen_size()（SDXL 拿到 720x1280）
   2. SDXL 的正向风格词还是 SD1.5 版（缺 very aesthetic, absurdres）
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\image_gen.py'
t = io.open(P, encoding='utf-8').read()
o = t
log = []

# ---- 1. 默认尺寸 ----
old1 = 'W, H = size or (config.IMAGE_DRAFT_W, config.IMAGE_DRAFT_H)'
new1 = ('W, H = size or (config.image_gen_size()\n'
        '                            if getattr(config, "IMAGE_MODEL", "sd15") == "sdxl"\n'
        '                            else (config.IMAGE_DRAFT_W, config.IMAGE_DRAFT_H))')
if old1 in t:
    t = t.replace(old1, new1, 1)
    log.append('OK   generate_one 默认尺寸走 image_gen_size()')
else:
    log.append('SKIP 尺寸锚点未命中')

# ---- 2. SDXL 专用风格前缀 ----
old2 = 'STYLE_PREFIX = "masterpiece, best quality, anime style, "'
new2 = ('STYLE_PREFIX = "masterpiece, best quality, anime style, "\n'
        '# SDXL（Animagine 系）需要它自己的质量词；\n'
        '# 实测加 flat lighting / cel shading / clean lineart 会变成平涂版画，千万别加。\n'
        'STYLE_PREFIX_SDXL = ("masterpiece, best quality, very aesthetic, absurdres, "\n'
        '                     "anime style, ")')
if 'STYLE_PREFIX_SDXL' not in t and old2 in t:
    t = t.replace(old2, new2, 1)
    log.append('OK   新增 STYLE_PREFIX_SDXL')
else:
    log.append('SKIP 前缀已存在或锚点未命中')

# ---- 3. build_prompts 里选前缀 ----
old3 = '    parts = [STYLE_PREFIX.strip().rstrip(",")]'
new3 = ('    _style = (STYLE_PREFIX_SDXL\n'
        '              if getattr(config, "IMAGE_MODEL", "sd15") == "sdxl"\n'
        '              else STYLE_PREFIX)\n'
        '    parts = [_style.strip().rstrip(",")]')
if old3 in t:
    t = t.replace(old3, new3, 1)
    log.append('OK   build_prompts 按模型选风格前缀')
else:
    log.append('SKIP 风格前缀使用点未命中')

if t != o:
    io.open(P, 'w', encoding='utf-8').write(t)
    print('已写入 %d -> %d' % (len(o), len(t)))
print()
for l in log:
    print(' ', l)

# 验证
sys.path.insert(0, r'D:\deepseek文件区\manju\src')
for m in ('manju.config', 'manju.image_gen'):
    sys.modules.pop(m, None)
import manju.config as c
import manju.image_gen as ig
import json
print()
print('验证（IMAGE_MODEL=%s）：' % c.IMAGE_MODEL)
print('  image_gen_size() =', c.image_gen_size())
j = json.load(open(r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\script_优化版2.json', encoding='utf-8'))
pos, neg = ig.build_prompts(j['shots'][5])
print('  #6 正向前 90 字:', pos[:90])
print('  词数:', len(pos.split()))
