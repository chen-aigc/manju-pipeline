# -*- coding: utf-8 -*-
"""生成 4 张验证图：优化后的提示词到底能不能把场景画对"""
import sys
import os
import json
import time

sys.path.insert(0, r'D:\deepseek文件区\manju\src')
sys.stdout.reconfigure(encoding='utf-8')

from manju.image_gen import build_prompts, generate_one, is_alive

OUT = r'D:\deepseek文件区\manju\_验证_优化_v2'
os.makedirs(OUT, exist_ok=True)

S = r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\script.json'
j = json.load(open(S, encoding='utf-8'))
shots = {s['index']: s for s in j['shots']}

# 4 个代表性镜头
TARGETS = [
    (6,  '破屋屋内 / 中景 / 双人'),
    (29, '屋内灯下 / 中景 / 双人'),
    (1,  '院门外 / 远景 / 单人'),
    (14, '破屋屋内 / ? / ?'),
]

if not is_alive():
    print('❌ ComfyUI 没在跑')
    sys.exit(1)

print('=' * 70)
print('优化后生成验证（4 张）')
print('=' * 70)

results = []
for idx, label in TARGETS:
    s = shots.get(idx)
    if not s:
        print('  跳过 #%d（不存在）' % idx)
        continue
    pos, neg = build_prompts(s)
    print()
    print('#' % 0 if False else '')
    print('--- #%d  %s ---' % (idx, label))
    print('  场景:', s['scene'], '/', s['shot_type'], '/ 角色:', s.get('characters'))
    print('  提示词(%d词): %s' % (len(pos.split()), pos[:150]))
    t0 = time.time()
    try:
        path, seed, tries = generate_one(
            pos, neg, size=(768, 768),
            out_path=os.path.join(OUT, 'shot%02d.png' % idx),
            require_head=False,
        )
        dt = time.time() - t0
        print('  ✅ %.0f 秒  尝试 %d 次  seed=%s' % (dt, tries, seed))
        print('     %s' % path)
        results.append((idx, label, path, seed, dt))
    except Exception as ex:
        print('  ❌ 失败:', ex)

print()
print('=' * 70)
print('完成 %d 张，输出目录:' % len(results), OUT)
for r in results:
    print('  #%-2d %s' % (r[0], r[2]))
