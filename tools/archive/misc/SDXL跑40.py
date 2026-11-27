# -*- coding: utf-8 -*-
"""SDXL 40 镜全量（断点续跑，输出到独立目录）"""
import sys
import os
import json
import time

sys.path.insert(0, r'D:\deepseek文件区\manju\src')
sys.stdout.reconfigure(encoding='utf-8')

from manju.image_gen import build_prompts, generate_one, is_alive
import manju.config as config

OUT = r'D:\deepseek文件区\manju\_SDXL40'
META = os.path.join(OUT, '_meta.json')
SCRIPT = r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\script_优化版2.json'
os.makedirs(OUT, exist_ok=True)

if not is_alive():
    print('ComfyUI 没在跑')
    sys.exit(1)

print('=' * 74)
print('SDXL 全量 40 镜   IMAGE_MODEL=%s   ckpt=%s' % (
    config.IMAGE_MODEL, getattr(config, 'SDXL_MODEL', '?')))
print('=' * 74)

j = json.load(open(SCRIPT, encoding='utf-8'))
shots = j['shots']

done = {}
if os.path.exists(META):
    try:
        for r in json.load(open(META, encoding='utf-8')):
            if r.get('ok') and os.path.exists(r.get('path', '')):
                done[r['index']] = r
    except Exception:
        pass

if done:
    print('已有 %d 张，继续补齐' % len(done))

meta = list(done.values())
t0 = time.time()

for s in shots:
    idx = s['index']
    if idx in done:
        continue
    pos, neg = build_prompts(s)
    img = os.path.join(OUT, 'shot%02d.png' % idx)
    rec = {'index': idx, 'scene': s['scene'], 'shot_type': s['shot_type'],
           'characters': s.get('characters') or [], 'words': len(pos.split()),
           'positive': pos, 'negative': neg,
           'ok': False, 'path': img, 'seed': None, 'tries': None,
           'seconds': None, 'error': None}
    print()
    print('[%2d/40] #%-2d %-8s %-5s %s' % (
        len(done) + 1, idx, s['scene'], s['shot_type'], s.get('characters')))
    ts = time.time()
    try:
        p, seed, tries = generate_one(pos, neg, out_path=img, require_head=False)
        rec.update(ok=True, path=str(p), seed=int(seed), tries=int(tries),
                   seconds=round(time.time() - ts, 1))
        print('        OK  %.0fs  tries=%d' % (rec['seconds'], tries))
    except Exception as ex:
        rec['error'] = str(ex)[:200]
        print('        FAIL', rec['error'][:110])
    meta.append(rec)
    json.dump(sorted(meta, key=lambda x: x['index']),
              open(META, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)

ok = [m for m in meta if m['ok']]
el = time.time() - t0
print()
print('=' * 74)
print('完成 %d/40   本次 %.1f 分钟   平均 %.1f 秒/张' % (
    len(ok), el / 60, sum(m['seconds'] or 0 for m in ok) / max(1, len(ok))))
print('输出:', OUT)
