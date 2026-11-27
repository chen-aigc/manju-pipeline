# -*- coding: utf-8 -*-
"""
生成「剧本优化版」：原文件不动，另存 script_优化版.json

原则：不改剧情、不改台词、不改分镜节奏，
只把「本地 SD1.5 画不出来」的镜头表达换成等效但可实现的写法。

改动依据：40 镜实跑评分（_全量_40镜/评分_最终.json）
"""
import json
import io
import os
import sys
import copy

sys.stdout.reconfigure(encoding='utf-8')

SRC = r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\script.json'
DST = r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\script_优化版.json'

j = json.load(open(SRC, encoding='utf-8'))
out = copy.deepcopy(j)
shots = {s['index']: s for s in out['shots']}

CHANGES = []


def chg(idx, why, **kw):
    s = shots[idx]
    before = {k: copy.deepcopy(s.get(k)) for k in kw}
    s.update(kw)
    CHANGES.append({'index': idx, 'why': why, 'before': before,
                    'after': {k: s.get(k) for k in kw}})


# ============ 必改 7 镜 ============

# #2 特写 → 近景
# 原因：特写在本地会退化成半身甚至画成小孩；改成「近景（胸像）」后构图可预测。
chg(2, '特写退化成半身/画成小孩 → 改近景（胸像）',
    shot_type='近景',
    image_prompt='林越的胸像，低垂的眼睛，睫毛上沾着雪花，脸上有干涸的血痕，神情疲惫而犹豫。',
    action_en='adult man, tired eyes looking down, snow melting on his face, dried blood on cheek',
    props_in_frame=['雪花', '血痕'])

# #5 过肩 → 中景
# 原因：过肩在本地只画出一个人（前景肩膀没画出来，主角也丢）。
# 改为中景双人同框，动作保留「拽手腕往屋里拉」。
chg(5, '过肩只剩一人 → 改中景双人同框',
    shot_type='中景',
    image_prompt='门内，月白拽住林越的手腕往屋里拉，两人并肩站在门框下，油灯在身后。',
    action_en='she grips his wrist pulling him inside, both standing side by side',
    props_in_frame=['门框', '油灯', '手腕'])

# #13 特写 → 近景
chg(13, '特写半身、男性化不足 → 改近景',
    shot_type='近景',
    image_prompt='林越的胸像，微微低头看着下方，喉结微动，眼神从隐忍变得柔软，油灯侧光。',
    action_en='adult man looking down, softened eyes, candlelight from the side',
    props_in_frame=['油灯'])

# #16 特写 → 近景（并清空道具，道具会把镜头拉远）
chg(16, '特写变全身 → 改近景，并去掉道具避免拉远镜头',
    shot_type='近景',
    image_prompt='林越的胸像，微微别过头，嘴唇紧抿，眉头轻皱，眼神避开，油灯侧光照出脸上的血迹。',
    action_en='adult man turning his head away, lips pressed tight, dried blood on cheek',
    props_in_frame=[])

# #35 死物：保留静物，但换成纯古风小物、场景锚到破屋
chg(35, '死物出现现代长凳 → 换纯古风静物并锚定破屋',
    scene='破屋屋内',
    image_prompt='矮木桌上放着一件缝补到一半的衣袍，针还插在布上，旁边一盏油灯和一只粗陶碗，光线昏暗。',
    action_en='needle stuck in cloth, thread trailing on low wooden table',
    props_in_frame=['衣袍', '针线', '油灯'])

# #36 空镜 → 死物（只拍窗纸与雪，避免空镜自己长出床和沙发）
chg(36, '空镜长出白沙发 → 改死物，只拍窗纸与雪',
    scene='破屋屋内',
    shot_type='死物',
    image_prompt='贴着旧窗纸的木窗特写，窗外夜色深沉，雪花轻轻落在窗纸上，屋内昏黄的灯光透过来。',
    action_en='snowflakes drifting down, old paper window glowing from inside',
    props_in_frame=['窗纸', '雪花'])

# #38 特写 → 近景
chg(38, '特写半身 → 改近景',
    shot_type='近景',
    image_prompt='月白的胸像，眼神坚定，嘴角带着一丝笑意，油灯光从侧面照过来。',
    action_en='young woman eyes locked forward, lips firm, slight smile',
    props_in_frame=[])

# ============ 建议改 3 镜 ============

# #8 中景：两人坐长凳，露出现代丝袜和靴子 → 加「长袍下摆遮脚」
chg(8, '两人服装现现代丝袜/靴 → 强调长袍下摆遮住脚',
    image_prompt='室内，月白坐在木凳上替林越缝合肩头伤口，两人都穿着长及地面的汉服长袍，下摆遮住脚。',
    action_en='she sews his shoulder, long robes reaching the floor, both seated close',
    props_in_frame=['针线', '肩头伤口', '油灯'])

# #15 中景：坐现代椅子 → 改为站姿
chg(15, '坐现代椅子 → 改站姿',
    shot_type='中景',
    image_prompt='两人在屋内相对而立，林越低头，月白抬头看他，中间隔着半步距离。',
    action_en='both standing face to face, him looking down, her looking up',
    props_in_frame=['油灯'])

# #34 中景：应单人林越，画成两人 → 明确单人并给遮挡理由
chg(34, '单人镜画成两人 → 明确单人 + 灯影遮挡',
    image_prompt='林越独自坐在屋内，侧脸对着灯光，身后是斑驳的土墙，没有其他人。',
    action_en='adult man sitting alone, profile against the lamp light',
    props_in_frame=['油灯', '土墙'])

# ---- 写盘 ----
io.open(DST, 'w', encoding='utf-8').write(
    json.dumps(out, ensure_ascii=False, indent=2))

NOTES = r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\剧本改动说明.md'
lines = ['# 剧本优化版 改动说明', '',
         '**原文件**：`script.json`（未修改）',
         '**新文件**：`script_优化版.json`', '',
         '改动原则：不改剧情、不改台词、不改节奏；',
         '只把本地 SD1.5 画不出来的镜头表达，换成等效但可实现的写法。', '',
         '依据：40 镜实跑评分（`_全量_40镜/评分_最终.json`）', '',
         '| 镜 | 原因 | 改动 |', '|---|---|---|']
for c in CHANGES:
    keys = '、'.join(c['after'].keys())
    lines.append('| #%d | %s | %s |' % (c['index'], c['why'], keys))
lines.append('')
lines.append('## 逐条明细')
lines.append('')
for c in CHANGES:
    lines.append('### #%d' % c['index'])
    lines.append('')
    lines.append('原因：%s' % c['why'])
    lines.append('')
    for k, v in c['after'].items():
        b = c['before'].get(k)
        if isinstance(b, list):
            b = ' | '.join(str(x) for x in b)
        if isinstance(v, list):
            v = ' | '.join(str(x) for x in v)
        if str(b) == str(v):
            continue
        lines.append('- `%s`' % k)
        lines.append('  - 原：%s' % str(b)[:160])
        lines.append('  - 新：%s' % str(v)[:160])
    lines.append('')
io.open(NOTES, 'w', encoding='utf-8').write('\n'.join(lines))

print('已生成：')
print('  剧本：', DST)
print('  说明：', NOTES)
print()
print('改动 %d 镜：%s' % (len(CHANGES), '、'.join('#%d' % c['index'] for c in CHANGES)))
print()
for c in CHANGES:
    print('  #%-2d %s' % (c['index'], c['why']))
