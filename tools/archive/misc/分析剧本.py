# -*- coding: utf-8 -*-
"""分析剧本 40 镜：场景/镜头类型/角色分布，找画面风险的镜头"""
import sys
import os
import json
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding='utf-8')

S = r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\script.json'
j = json.load(open(S, encoding='utf-8'))
shots = j['shots']

print('=' * 76)
print('《%s》%s  共 %d 镜' % (j.get('chapter', ''), j.get('title', ''), len(shots)))
print('=' * 76)
print()

# 场景分布
scenes = Counter(s['scene'] for s in shots)
print('【场景分布】%d 个不同场景' % len(scenes))
for sc, n in scenes.most_common():
    print('  %-14s %2d 镜' % (sc, n))
print()

# 镜头类型
types = Counter(s['shot_type'] for s in shots)
print('【镜头类型】')
for t, n in types.most_common():
    print('  %-10s %2d 镜' % (t, n))
print()

# 角色出场
chars = Counter()
for s in shots:
    for c in (s.get('characters') or []):
        chars[c] += 1
print('【角色出场】')
for c, n in chars.most_common():
    print('  %-10s %2d 镜' % (c, n))
print()

# 高风险镜头：特写 + 手部 + 多人
print('=' * 76)
print('【高风险镜头排查】')
print('=' * 76)
HAND_KW = ['手', '指', '握', '掌', '扶', '推门', '递', '接', '拿', '提']
risky = []
for s in shots:
    flags = []
    txt = ' '.join([s.get('image_prompt', ''), ' '.join(s.get('props_in_frame') or []), s.get('action_en', '')])
    if s['shot_type'] in ('特写', '近景') and any(k in txt for k in HAND_KW):
        flags.append('手部特写')
    if len(s.get('characters') or []) >= 2:
        flags.append('多人')
    if s['shot_type'] == '特写':
        flags.append('特写')
    if flags:
        risky.append((s['index'], s['scene'], s['shot_type'], '、'.join(flags), s.get('narration', '')))

for idx, sc, st, fl, nar in risky:
    print('  #%-2d %-10s %-6s %-16s %s' % (idx, sc, st, fl, nar[:30]))
print()
print('高风险镜头合计: %d / %d' % (len(risky), len(shots)))
print()

# 场景词检查：是否有日式/现代词
print('=' * 76)
print('【场景词风险检查】（可能出现日式/现代元素）')
print('=' * 76)
JP_KW = ['日式', '和室', '榻榻米', '拉门', '障子', '暖帘', '町', '和服', '木屋',
         '室内', '房间', '床', '沙发', '窗', '玻璃', '门框']
hit = False
for s in shots:
    txt = s.get('image_prompt', '') + ' ' + s.get('image_prompt_en', '')
    found = [k for k in JP_KW if k in txt]
    if found:
        print('  #%-2d %-10s 命中: %s' % (s['index'], s['scene'], '、'.join(found)))
        hit = True
if not hit:
    print('  未发现明显日式/现代词')
print()

# 词数检查（CLIP 77 token）
print('=' * 76)
print('【提示词长度检查】（62 词 ≈ 75 token 上限）')
print('=' * 76)
over = []
for s in shots:
    en = s.get('image_prompt_en', '')
    wc = len(en.split())
    if wc > 62:
        over.append((s['index'], wc, en))
print('  超过 62 词的镜头: %d 个' % len(over))
for idx, wc, en in over:
    print('    #%-2d %d 词: %s' % (idx, wc, en[:80]))
if not over:
    print('  全部在 62 词以内')
print()

# 输出完整清单供优化用
out = r'D:\deepseek文件区\manju\_剧本分析.json'
data = {
    'shot_count': len(shots),
    'scenes': dict(scenes),
    'shot_types': dict(types),
    'characters': dict(chars),
    'risky_shots': [{'index': r[0], 'scene': r[1], 'shot_type': r[2], 'flags': r[3]} for r in risky],
    'over_length': [{'index': o[0], 'words': o[1]} for o in over],
}
json.dump(data, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
print('分析结果: %s' % out)
