# -*- coding: utf-8 -*-
"""混合出图续跑：先全部 SD1.5，再全部 SDXL（避免来回切模型导致崩溃）"""
import sys
import os
import json
import time

sys.path.insert(0, r'D:\deepseek文件区\manju\src')
sys.stdout.reconfigure(encoding='utf-8')

import manju.config as config
from manju.image_gen import (build_prompts_model, model_for_shot, generate_one,
                             build_sdxl_workflow, is_alive)

OUT = r'D:\deepseek文件区\manju\_混合40'
META = os.path.join(OUT, '_meta.json')
SCRIPT = r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\script_优化版2.json'

j = json.load(open(SCRIPT, encoding='utf-8'))
shots = j['shots']

done = {}
if os.path.exists(META):
    for r in json.load(open(META, encoding='utf-8')):
        if r.get('ok') and os.path.exists(r.get('path', '')):
            done[r['index']] = r

meta = list(done.values())
todo = [s for s in shots if s['index'] not in done]
# 关键：按模型分组，SD1.5 全跑完再跑 SDXL
todo.sort(key=lambda s: (0 if model_for_shot(s) == 'sd15' else 1, s['index']))

print('=' * 74)
print('续跑 %d 镜（已完成 %d）' % (len(todo), len(done)))
print('顺序：SD1.5 先，SDXL 后')
print('=' * 74)

t_all = time.time()
for k, s in enumerate(todo, 1):
    if not is_alive():
        print('  ComfyUI 掉了，停止。请重启后重跑本脚本（会断点续跑）')
        break
    idx = s['index']
    model = model_for_shot(s)
    pos, neg = build_prompts_model(s, model)
    img = os.path.join(OUT, 'shot%02d.png' % idx)
    kw = {}
    if model == 'sdxl':
        kw['workflow'] = build_sdxl_workflow()
        kw['size'] = (config.SDXL_DRAFT_W, config.SDXL_DRAFT_H)
        kw['seed'] = config.SDXL_BASE_SEED + idx * config.SDXL_SEED_STRIDE
    rec = {'index': idx, 'scene': s['scene'], 'shot_type': s['shot_type'],
           'characters': s.get('characters') or [], 'model': model,
           'words': len(pos.split()), 'positive': pos, 'negative': neg,
           'ok': False, 'path': img, 'seconds': None, 'error': None}
    print('[%2d/%2d] #%-2d %-8s %-5s %-4s' % (k, len(todo), idx, s['scene'],
                                              s['shot_type'], model))
    t0 = time.time()
    try:
        p, sd, tries = generate_one(pos, neg, out_path=img, require_head=False, **kw)
        rec.update(ok=True, path=str(p), seconds=round(time.time() - t0, 1), seed=int(sd))
        print('        OK %.0fs' % rec['seconds'])
    except Exception as ex:
        rec['error'] = str(ex)[:160]
        print('        FAIL', rec['error'][:100])
    meta.append(rec)
    json.dump(sorted(meta, key=lambda x: x['index']),
              open(META, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)

ok = [m for m in meta if m['ok']]
print()
print('=' * 74)
print('累计完成 %d/40  本次 %.1f 分钟' % (len(ok), (time.time() - t_all) / 60))
by = {}
for m in ok:
    by.setdefault(m['model'], []).append(m)
for k, v in by.items():
    print('  %s: %d 张' % (k, len(v)))
