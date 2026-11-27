# -*- coding: utf-8 -*-
"""混合出图 40 镜：空镜→SDXL，其余→SD1.5"""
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
os.makedirs(OUT, exist_ok=True)

if not is_alive():
    print('ComfyUI 没在跑')
    sys.exit(1)

j = json.load(open(SCRIPT, encoding='utf-8'))
shots = j['shots']

done = {}
if os.path.exists(META):
    for r in json.load(open(META, encoding='utf-8')):
        if r.get('ok') and os.path.exists(r.get('path', '')):
            done[r['index']] = r

print('=' * 74)
print('混合出图 40 镜   SDXL 只用于: %s' % sorted(config.SDXL_SHOT_TYPES))
print('已完成 %d' % len(done))
print('=' * 74)

meta = list(done.values())
t_all = time.time()

for s in shots:
    idx = s['index']
    if idx in done:
        continue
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
    print()
    print('[%2d/40] #%-2d %-8s %-5s %-4s' % (
        len(done) + 1, idx, s['scene'], s['shot_type'], model))
    t0 = time.time()
    try:
        p, sd, tries = generate_one(pos, neg, out_path=img, require_head=False, **kw)
        rec.update(ok=True, path=str(p), seconds=round(time.time() - t0, 1), seed=int(sd))
        print('        OK  %.0fs' % rec['seconds'])
    except Exception as ex:
        rec['error'] = str(ex)[:200]
        print('        FAIL', rec['error'][:110])
    meta.append(rec)
    json.dump(sorted(meta, key=lambda x: x['index']),
              open(META, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)

ok = [m for m in meta if m['ok']]
print()
print('=' * 74)
print('完成 %d/40   %.1f 分钟   平均 %.1f 秒/张' % (
    len(ok), (time.time() - t_all) / 60,
    sum(m['seconds'] or 0 for m in ok) / max(1, len(ok))))
by = {}
for m in ok:
    by.setdefault(m['model'], []).append(m)
for k, v in by.items():
    print('  %s: %d 张' % (k, len(v)))
print('输出:', OUT)
