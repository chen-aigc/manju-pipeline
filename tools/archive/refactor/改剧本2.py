# -*- coding: utf-8 -*-
"""
生成「剧本优化版2」：按本轮实测结论再改一版

结论依据（40 镜实跑）：
  · 室内空镜/死物 → 必长出床、桌椅、沙发（SD1.5 的「室内=卧室」强先验）
  · 特写/近景     → 总退化成半身或站姿（模型对构图裁切响应弱）
  · 过肩          → 多数只剩一个人

改法（不改剧情/台词/节奏，只换拍法）：
  ① 特写 + 近景 → 全部改「中景」，情绪靠后期裁切放大
  ② 空镜        → 移到「院门外」室外雪景（实测室外无人镜头 OK）
  ③ 死物        → 改「近景 + 手托物件」：画面有人手 + 物件，靠人压住床的先验
"""
import json
import io
import copy
import sys

sys.stdout.reconfigure(encoding='utf-8')

SRC = r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\script_优化版.json'
DST = r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\script_优化版2.json'
NOTES = r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\剧本改动说明2.md'

j = json.load(open(SRC, encoding='utf-8'))
out = copy.deepcopy(j)
shots = {s['index']: s for s in out['shots']}
CH = []


def chg(idx, why, **kw):
    s = shots[idx]
    before = {k: copy.deepcopy(s.get(k)) for k in kw}
    s.update(kw)
    CH.append({'index': idx, 'why': why, 'before': before,
               'after': {k: s.get(k) for k in kw}})


# ========== ① 特写 + 近景 → 中景 ==========
CLOSE = {
    9:  '月白低头看着灯焰，眼里映着火光，神情安静。',
    11: '月白把针线搁在膝上，抬头看向对面，眼里有话。',
    19: '月白抬眼，视线落在对面，眼里有犹豫。',
    28: '月白垂眼侧头，看着手里的针，神情专注。',
    30: '月白抬眼看向对方，嘴角有一丝笑，眼神温和。',
    33: '月白看着对方，眼神坚定，缓缓开口。',
    2:  '林越站在门外，低垂着眼睛，睫毛上沾着雪花，脸上有干涸的血痕。',
    13: '林越微微低头看着下方，眼神从隐忍变得柔软。',
    16: '林越微微别过头，嘴唇紧抿，眉头轻皱，眼神避开。',
    38: '月白抬眼，眼神坚定，嘴角带着一丝笑意。',
}
for i, desc in CLOSE.items():
    chg(i, '特写/近景在本地会退化成半身或站姿 → 改中景，情绪靠后期裁切',
        shot_type='中景',
        image_prompt=desc,
        props_in_frame=[])

# ========== ② 空镜 → 室外雪夜 ==========
OUTDOOR = {
    14: dict(image_prompt='院门外的雪地，木门半掩，门缝漏出一线暖光，雪上有一行脚印。',
             action_en='snow covered ground, wooden gate ajar, warm light from crack',
             props_in_frame=['院门', '积雪', '脚印']),
    22: dict(image_prompt='院墙外的雪坡，枯枝覆雪，远处屋顶低垂，夜色沉静。',
             action_en='snowy slope, bare branches with snow, distant roofs',
             props_in_frame=['雪坡', '枯枝']),
    27: dict(image_prompt='门槛前的积雪，一只陶罐放在台阶上，雪花落进罐口。',
             action_en='snow on stone step, clay jar on step, snowflakes falling',
             props_in_frame=['门槛', '陶罐', '积雪']),
}
for i, kw in OUTDOOR.items():
    kw.setdefault('scene', '院门外')
    chg(i, '室内空镜必长出床与沙发 → 移到室外雪夜（实测室外无人镜头可用）',
        shot_type='空镜', **kw)

# ========== ③ 死物 → 近景 + 手托物件 ==========
HANDS = {
    3:  dict(image_prompt='一只手按在门板上，指节泛白，手背有干涸血迹，门板木纹粗糙。',
             action_en='a hand pressed on wooden door, blood on the back of the hand',
             props_in_frame=['木门', '血手']),
    7:  dict(image_prompt='一只手把浸湿的布搭在盆沿上，热气从水里升起，旁边是木桌。',
             action_en='a hand draping wet cloth over basin edge, steam rising',
             props_in_frame=['湿布', '木盆', '热气']),
    20: dict(image_prompt='一双手把破开的衣袍摊在膝上，指腹压着裂口，布料粗糙。',
             action_en='two hands flattening a torn robe on the lap',
             props_in_frame=['破衣袍', '裂口']),
    35: dict(image_prompt='一双手捏着针，把线穿过缝到一半的衣袍，旁边一盏油灯。',
             action_en='hands holding needle stitching a robe, oil lamp beside',
             props_in_frame=['针线', '衣袍', '油灯']),
    36: dict(image_prompt='一只手掀开窗纸一角，窗外雪花飘落，夜风灌进来。',
             action_en='a hand lifting the corner of paper window, snow outside',
             props_in_frame=['窗纸', '雪花']),
}
for i, kw in HANDS.items():
    chg(i, '室内死物必长出床/长凳 → 改「手托物件」近景，用人物手压住室内先验',
        shot_type='近景', characters=['林越'], **kw)

io.open(DST, 'w', encoding='utf-8').write(json.dumps(out, ensure_ascii=False, indent=2))

# ---- 说明文件 ----
L = ['# 剧本改动说明（第二版）', '',
     '**依据**：40 镜实跑 + 三轮补丁后的实测结论', '',
     '- 原 `script.json`：未修改',
     '- 上一版 `script_优化版.json`：保留',
     '- 本版 `script_优化版2.json`：新生成', '',
     '## 改动原则', '',
     '不改剧情、不改台词、不改节奏；只换「拍法」。', '',
     '| 类型 | 问题 | 改法 |', '|---|---|---|',
     '| 特写 / 近景（10 镜） | 总退化成半身或站姿 | 全改**中景**，情绪靠后期裁切 |',
     '| 空镜（3 镜） | 室内必长出床/沙发 | 移到**室外雪夜** |',
     '| 死物（5 镜） | 室内必长出长凳/床 | 改**近景 + 手托物件**，用人物手压住先验 |', '',
     '## 逐镜明细', '']
for c in CH:
    L.append('### #%d' % c['index'])
    L.append('')
    L.append('原因：%s' % c['why'])
    L.append('')
    for k, v in c['after'].items():
        b = c['before'].get(k)
        if isinstance(b, list):
            b = ' | '.join(str(x) for x in b)
        if isinstance(v, list):
            v = ' | '.join(str(x) for x in v)
        if str(b) == str(v):
            continue
        L.append('- `%s`：%s → %s' % (k, str(b)[:90], str(v)[:90]))
    L.append('')
io.open(NOTES, 'w', encoding='utf-8').write('\n'.join(L))

print('已生成：')
print('  剧本：', DST)
print('  说明：', NOTES)
print()
print('改动 %d 镜' % len(CH))
from collections import Counter
print('新分布:', dict(Counter(s['shot_type'] for s in out['shots'])))
