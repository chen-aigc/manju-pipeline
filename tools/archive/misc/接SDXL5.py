# -*- coding: utf-8 -*-
"""SDXL 模式下去掉 SD1.5 专用结构词（visible: / motion: / depth layers:）
这些词在 SDXL 里会被理解成「平面分层」，导致画风变平涂。
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\image_gen.py'
t = io.open(P, encoding='utf-8').read()
o = t
log = []

# 1) 物件：SDXL 不要 "visible: " 前缀
old1 = '''        if en_props:
            parts.append("visible: " + ", ".join(en_props))'''
new1 = '''        if en_props:
            # SDXL 认自然语言，"visible: xxx" 这种冒号前缀会被当成平面图层
            if getattr(config, "IMAGE_MODEL", "sd15") == "sdxl":
                parts.append(", ".join(en_props))
            else:
                parts.append("visible: " + ", ".join(en_props))'''
if old1 in t:
    t = t.replace(old1, new1, 1)
    log.append('OK   物件前缀按模型区分')
else:
    log.append('SKIP 物件锚点未命中')

# 2) env_motion / depth：SDXL 跳过（静帧里这两项只会把画面拉平）
old2 = '''    env_motion = str(shot.get("env_motion") or "").strip()
    if env_motion:
        parts.append("motion: " + _clean(env_motion, 6))'''
new2 = '''    env_motion = str(shot.get("env_motion") or "").strip()
    _is_sdxl = getattr(config, "IMAGE_MODEL", "sd15") == "sdxl"
    if env_motion and not _is_sdxl:
        # SD1.5 需要 "motion:" 这种结构化提示；SDXL 会把它当图层说明，跳过
        parts.append("motion: " + _clean(env_motion, 6))'''
if old2 in t:
    t = t.replace(old2, new2, 1)
    log.append('OK   env_motion 在 SDXL 下跳过')
else:
    log.append('SKIP env_motion 锚点未命中')

old3 = '''    depth = str(shot.get("depth") or "").strip()
    if depth:'''
new3 = '''    depth = str(shot.get("depth") or "").strip()
    if depth and not _is_sdxl:'''
if old3 in t:
    t = t.replace(old3, new3, 1)
    log.append('OK   depth 在 SDXL 下跳过')
else:
    log.append('SKIP depth 锚点未命中')

if t != o:
    io.open(P, 'w', encoding='utf-8').write(t)
    print('已写入 %d -> %d' % (len(o), len(t)))
print()
for l in log:
    print(' ', l)

sys.path.insert(0, r'D:\deepseek文件区\manju\src')
for m in ('manju.config', 'manju.image_gen'):
    sys.modules.pop(m, None)
import manju.config as c
import manju.image_gen as ig
import json

j = json.load(open(r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\script_优化版2.json', encoding='utf-8'))
print()
print('IMAGE_MODEL =', c.IMAGE_MODEL)
pos, neg = ig.build_prompts(j['shots'][5])
print('#6 正向:', pos)
print('词数:', len(pos.split()))
print()
print('#6 负向:', neg[:200])
