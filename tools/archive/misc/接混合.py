# -*- coding: utf-8 -*-
"""混合出图支持：
   · 按镜头类型自动选模型（默认只有「空镜」走 SDXL）
   · 新增 build_prompts_model(shot, model)，不改全局 IMAGE_MODEL
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

CFG = r'D:\deepseek文件区\manju\src\manju\config.py'
IMG = r'D:\deepseek文件区\manju\src\manju\image_gen.py'
log = []

# ---------- config：哪些镜头类型走 SDXL ----------
c = io.open(CFG, encoding='utf-8').read()
c0 = c
if 'SDXL_SHOT_TYPES' not in c:
    anchor = 'SDXL_SEED_STRIDE = int(env("SDXL_SEED_STRIDE", "7919"))'
    add = anchor + '''

# 混合出图：这些镜头类型用 SDXL，其余用 SD1.5
# 只放"无人物"类型 —— 纯景物镜不会暴露画风差异，也不会换脸
SDXL_SHOT_TYPES = set(
    t.strip() for t in env("SDXL_SHOT_TYPES", "空镜").split(",") if t.strip()
)'''
    if anchor in c:
        c = c.replace(anchor, add, 1)
        log.append('OK   config: SDXL_SHOT_TYPES（默认 空镜）')
    else:
        log.append('SKIP config: 锚点未命中')
else:
    log.append('SKIP config: 已存在')
if c != c0:
    io.open(CFG, 'w', encoding='utf-8').write(c)

# ---------- image_gen：按模型构造提示词 ----------
t = io.open(IMG, encoding='utf-8').read()
t0 = t
if 'def build_prompts_model' not in t:
    anchor = 'def build_prompts(shot, memory=None):'
    fn = '''def build_prompts_model(shot, model):
    """按指定模型构造提示词（不改全局 IMAGE_MODEL，便于混合出图）。"""
    if model == "sdxl":
        return build_prompts_sdxl(shot)
    old = getattr(config, "IMAGE_MODEL", "sd15")
    try:
        config.IMAGE_MODEL = "sd15"
        return build_prompts(shot)
    finally:
        config.IMAGE_MODEL = old


def model_for_shot(shot):
    """混合出图：无人物镜头走 SDXL，其余走 SD1.5。"""
    st = str(shot.get("shot_type") or "")
    types = getattr(config, "SDXL_SHOT_TYPES", set())
    if st in types:
        return "sdxl"
    return "sd15"


'''
    if anchor in t:
        t = t.replace(anchor, fn + anchor, 1)
        log.append('OK   image_gen: 新增 build_prompts_model / model_for_shot')
    else:
        log.append('SKIP image_gen: 锚点未命中')
else:
    log.append('SKIP image_gen: 已存在')

if t != t0:
    io.open(IMG, 'w', encoding='utf-8').write(t)
    print('image_gen 已写入 %d -> %d' % (len(t0), len(t)))
print()
for l in log:
    print(' ', l)

# 验证
sys.path.insert(0, r'D:\deepseek文件区\manju\src')
for m in ('manju.config', 'manju.image_gen'):
    sys.modules.pop(m, None)
import json
import manju.config as cc
import manju.image_gen as ig

j = json.load(open(r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\script_优化版2.json', encoding='utf-8'))
print()
print('SDXL_SHOT_TYPES =', cc.SDXL_SHOT_TYPES)
for i in (6, 14, 22, 27, 40):
    s = j['shots'][i - 1]
    mdl = ig.model_for_shot(s)
    pos, _ = ig.build_prompts_model(s, mdl)
    print('#%-2d %-4s -> %-4s  (%d 词)' % (i, s['shot_type'], mdl, len(pos.split())))
    print('   ', pos[:120])
