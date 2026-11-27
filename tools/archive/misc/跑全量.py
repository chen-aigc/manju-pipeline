# -*- coding: utf-8 -*-
"""跑完整 40 镜：生成 + 落盘 + 记录 seed/耗时/评分素材"""
import sys
import os
import json
import time
import traceback

sys.path.insert(0, r'D:\deepseek文件区\manju\src')
sys.stdout.reconfigure(encoding='utf-8')

from manju.image_gen import build_prompts, generate_one, is_alive

OUT = r'D:\deepseek文件区\manju\_全量_40镜'
META = os.path.join(OUT, '_meta.json')
os.makedirs(OUT, exist_ok=True)

S = r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\script.json'
j = json.load(open(S, encoding='utf-8'))
shots = j['shots']

if not is_alive():
    print('ComfyUI 没在跑')
    sys.exit(1)

# 断点续跑：已有 meta 就接着来
done = {}
if os.path.exists(META):
    try:
        prev = json.load(open(META, encoding='utf-8'))
        for r in prev:
            if r.get('ok') and os.path.exists(r.get('path', '')):
                done[r['index']] = r
    except Exception:
        pass

print('=' * 74)
print('全量 40 镜生成   已完成 %d 个' % len(done))
print('=' * 74)

meta = list(done.values())
t_start = time.time()

for s in shots:
    idx = s['index']
    if idx in done:
        continue
    pos, neg = build_prompts(s)
    img = os.path.join(OUT, 'shot%02d.png' % idx)
    rec = {
        'index': idx, 'scene': s['scene'], 'shot_type': s['shot_type'],
        'characters': s.get('characters') or [],
        'words': len(pos.split()), 'positive': pos, 'negative': neg,
        'ok': False, 'path': img, 'seed': None, 'tries': None, 'seconds': None,
        'error': None,
    }
    print()
    print('[%2d/40] #%-2d %-8s %-6s %s' % (
        len(done) + 1, idx, s['scene'], s['shot_type'], s.get('characters')))
    t0 = time.time()
    try:
        p, seed, tries = generate_one(
            pos, neg, size=(768, 768), out_path=img, require_head=False,
        )
        rec.update(ok=True, path=str(p), seed=int(seed), tries=int(tries),
                   seconds=round(time.time() - t0, 1))
        print('        OK  %.0fs  tries=%d  seed=%s' % (rec['seconds'], tries, seed))
    except Exception as ex:
        rec['error'] = str(ex)[:200]
        print('        FAIL', rec['error'][:120])
        traceback.print_exc(limit=1)
    meta.append(rec)
    # 每张都写盘，中途崩溃不丢进度
    json.dump(sorted(meta, key=lambda x: x['index']),
              open(META, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)

ok = [m for m in meta if m['ok']]
elapsed = time.time() - t_start
print()
print('=' * 74)
print('完成 %d/%d   本次耗时 %.1f 分钟   平均 %.1f 秒/张'
      % (len(ok), len(shots), elapsed / 60,
         sum(m['seconds'] or 0 for m in ok) / max(1, len(ok))))
print('输出:', OUT)
print('元数据:', META)
print('=' * 74)
