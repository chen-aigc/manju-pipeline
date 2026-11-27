# -*- coding: utf-8 -*-
"""优化后验证：对比 build_prompts 的输出是否带上场景/人数/约束"""
import sys
import json
import re

sys.path.insert(0, r'D:\deepseek文件区\manju\src')
sys.stdout.reconfigure(encoding='utf-8')

from manju.image_gen import build_prompts, MAX_WORDS

S = r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\script.json'
j = json.load(open(S, encoding='utf-8'))
shots = j['shots']

# 场景锚点判别词
ANCHOR_HINT = {
    '破屋内': ('room interior', 'mud walls', 'paper window', 'wooden beams'),
    '屋内':   ('room interior', 'mud walls', 'paper window', 'wooden beams'),
    '院门外': ('courtyard gate', 'stone steps'),
    '院门内': ('inside courtyard', 'stone paved'),
}

def has_anchor(scene, pos):
    low = pos.lower()
    for k, hints in ANCHOR_HINT.items():
        if k in scene:
            return any(h.lower() in low for h in hints)
    return True


print('=' * 78)
print('优化验证：40 镜提示词')
print('=' * 78)
print()

rows = []
for s in shots:
    pos, neg = build_prompts(s)
    wc = len(pos.split())
    ok = has_anchor(s['scene'], pos)
    n_chars = len(s.get('characters') or [])
    two = ('2people' in pos) or (n_chars < 2)
    rows.append((s['index'], s['scene'], s['shot_type'], wc, ok, two, pos, neg))

# 统计
anchor_fail = [r for r in rows if not r[4]]
two_fail = [r for r in rows if not r[5]]
over = [r for r in rows if r[3] > MAX_WORDS]

print('【场景锚点】命中 %d/%d' % (len(rows) - len(anchor_fail), len(rows)))
if anchor_fail:
    for r in anchor_fail:
        print('  ❌ #%-2d %s %s' % (r[0], r[1], r[2]))
print()
print('【双人构图】2people 标记 %d/%d' % (len(rows) - len(two_fail), len(rows)))
if two_fail:
    for r in two_fail:
        print('  ❌ #%-2d %s 角色数=%d' % (r[0], r[1], len(j['shots'][r[0]-1].get('characters') or [])))
print()
print('【词数】超限 %d 个，平均 %.1f 词（上限 %d）'
      % (len(over), sum(r[3] for r in rows) / len(rows), MAX_WORDS))
print()

print('=' * 78)
print('【抽样详看】')
print('=' * 78)
for want in (1, 6, 21, 29, 40):
    r = [x for x in rows if x[0] == want][0]
    print()
    print('#%d  %s / %s   角色=%s' % (
        r[0], r[1], r[2], j['shots'][want-1].get('characters')))
    print('  正向(%d词): %s' % (r[3], r[6]))
    print('  负向: %s' % r[7][:150])

# 全量落盘
out = r'D:\deepseek文件区\manju\_提示词_优化后.json'
json.dump([{'index': r[0], 'scene': r[1], 'shot_type': r[2], 'words': r[3],
            'anchor_ok': r[4], 'positive': r[6], 'negative': r[7]} for r in rows],
          open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
print()
print('全量输出:', out)
