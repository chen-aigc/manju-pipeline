# -*- coding: utf-8 -*-
"""40 镜逐镜评分表（人工目视结论落盘）"""
import sys
import json
import os

sys.stdout.reconfigure(encoding='utf-8')

# 评分：5=好，4=可用，3=微调可用，2=需重跑，1=失败
# 依据：场景对不对 / 人物数量与性别 / 镜头类型 / 有无现代元素
SCORE = {
    1: (3, '场景✓雪✓ 但现代黑大衣，无木门/血污'),
    2: (1, '特写失效：画成两人中远景'),
    3: (1, '死物镜出了人（女性坐长椅）'),
    4: (4, '两人坐石阶、古装，场景基本对'),
    5: (1, '过肩失效：单人女性，无前景肩'),
    6: (5, '两人、中式室内、灯、茶具，全对'),
    7: (1, '死物镜出现现代浴缸'),
    8: (3, '两人但服装偏现代（丝袜/靴）'),
    9: (4, '特写成立，脸清楚'),
    10: (3, '两人倒茶，构图接近过肩'),
    11: (3, '特写成立，但叠加了一个嵌套小脸'),
    12: (5, '两人、室内、构图好'),
    13: (1, '应林越（男）却画成女性'),
    14: (2, '空镜出现现代床+抱枕+地毯'),
    15: (3, '两人但坐现代椅子'),
    16: (1, '应林越（男）却画成女性'),
    17: (3, '两人并排，过肩感弱'),
    18: (2, '应两人却只一人，且女性化'),
    19: (4, '月白特写，情绪对'),
    20: (1, '死物镜出现现代洗手台'),
    21: (5, '两人、室内、动作成立'),
    22: (1, '空镜出现现代床+床头板'),
    23: (3, '应单人林越，画成两人'),
    24: (1, '应两人，只一人，且女性化'),
    25: (1, '过肩失效：单人女性'),
    26: (1, '应两人，只一人'),
    27: (1, '空镜出现现代床/软椅'),
    28: (4, '月白特写，侧脸，可用'),
    29: (3, '两人，但林越被画成女性'),
    30: (4, '月白特写，可用'),
    31: (3, '两人，过肩感弱'),
    32: (5, '两人坐榻，构图好'),
    33: (4, '月白特写，情绪对'),
    34: (1, '应林越（男）却画成女性'),
    35: (1, '死物镜出现现代长凳'),
    36: (1, '空镜出现现代玩偶/吉祥物'),
    37: (4, '两人正面，构图好'),
    38: (2, '特写却画成两人'),
    39: (3, '两人，过肩感弱'),
    40: (5, '两人远景，室内空间对'),
}

META = r'D:\deepseek文件区\manju\_全量_40镜\_meta.json'
meta = {m['index']: m for m in json.load(open(META, encoding='utf-8'))}

# 失败原因归类
def reason(s, txt):
    if s <= 1:
        if '现代' in txt or '浴缸' in txt or '洗手台' in txt or '床' in txt or '玩偶' in txt or '长凳' in txt or '椅子' in txt:
            return '现代元素混入'
        if '女性' in txt or '性别' in txt:
            return '性别错（林越被画成女性）'
        if '出了人' in txt or '只一人' in txt or '应两人' in txt:
            return '人数错'
        if '特写' in txt or '过肩' in txt:
            return '构图错'
        return '其他'
    return ''

rows = []
for idx in range(1, 41):
    s, txt = SCORE[idx]
    m = meta.get(idx, {})
    rows.append(dict(index=idx, scene=m.get('scene'), shot_type=m.get('shot_type'),
                     chars=m.get('characters') or [], score=s,
                     verdict=txt, reason=reason(s, txt)))

good = [r for r in rows if r['score'] >= 4]
half = [r for r in rows if r['score'] == 3]
bad = [r for r in rows if r['score'] <= 2]

print('=' * 78)
print('断剑月白 第1章 40 镜 本地生成评分')
print('=' * 78)
print()
print('【总体】')
print('  可直接用 (4~5分)   %2d / 40   %4.0f%%' % (len(good), len(good) / 40 * 100))
print('  微调可用 (3分)     %2d / 40   %4.0f%%' % (len(half), len(half) / 40 * 100))
print('  需重跑   (1~2分)   %2d / 40   %4.0f%%' % (len(bad), len(bad) / 40 * 100))
print()

print('【失败原因分布】')
from collections import Counter
c = Counter(r['reason'] for r in bad)
for k, v in c.most_common():
    print('  %-24s %2d 镜   %s' % (k, v, '、'.join('#%d' % r['index'] for r in bad if r['reason'] == k)))
print()
c2 = Counter(r['reason'] for r in half)
for k, v in c2.most_common():
    print('  [微调] %-18s %2d 镜' % (k, v))
print()

print('【逐镜明细】')
print('%-4s %-8s %-6s %-14s %-3s %s' % ('镜', '场景', '类型', '角色', '分', '判定'))
print('-' * 78)
for r in rows:
    mark = '✅' if r['score'] >= 4 else ('🟡' if r['score'] == 3 else '❌')
    print('%-4d %-8s %-6s %-14s %s%-1d %s' % (
        r['index'], r['scene'] or '', r['shot_type'] or '',
        ','.join(r['chars']) or '-', mark, r['score'], r['verdict']))

out = r'D:\deepseek文件区\manju\_全量_40镜\评分.json'
json.dump(rows, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
print()
print('评分落盘:', out)
