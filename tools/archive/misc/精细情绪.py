# -*- coding: utf-8 -*-
"""改进情绪判断，重跑全部台词。"""
import json
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

import os
from pathlib import Path

os.environ['VOLC_TTS_TOKEN'] = 'b7d193a4-a48d-459c-82e3-63403bc40c08'

from manju.tts import voice_for
from manju.plugins.tts.ark import ArkTTS

OUT = Path(r'D:\deepseek文件区\manju\_tts_管线验证2')
OUT.mkdir(exist_ok=True)

# 从剧本取台词
P = Path(r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\script.json')
d = json.loads(P.read_text(encoding='utf-8'))

lines = []
for shot in (d.get('shots') or []):
    for dl in (shot.get('dialogues') or []):
        text = (dl.get('text') or '').strip()
        if text:
            lines.append({
                'shot': shot.get('index'),
                'role': dl.get('role', '?'),
                'text': text,
            })


def emotion_for(text):
    """精细的情绪判断。"""
    t = str(text)

    # 生气 / 坚持
    if '不许' in t or '别' in t or '军情' in t:
        return 'angry'

    # 揭穿 / 责问
    if '骗人' in t or '在抖' in t:
        return 'tender'

    # 关心 / 疼
    if '疼' in t:
        return 'tender'

    # 灯会相关内容 = 兴奋
    if any(k in t for k in ('灯会', '龙', '扎成', '排到', '看')):
        return 'happy'

    # 承诺 / 应允
    if t.strip() in ('好', '好。', '行', '嗯'):
        return 'tender'

    # 动作指令
    if '进来' in t:
        return 'tender'

    return 'tender'


print("=" * 74)
print("精细情绪映射")
print("=" * 74)
print()

for ln in lines:
    ln['emotion'] = emotion_for(ln['text'])
    ln['voice'] = voice_for(ln['role'], memory=None)
    print("  镜 %02d  %-4s  %-18s  情绪：%s"
          % (ln['shot'], ln['role'], ln['text'][:14], ln['emotion']))

print()
print("=" * 74)
print("生成")
print("=" * 74)
print()

ok = 0
for i, ln in enumerate(lines, 1):
    out = OUT / ('%02d_镜%02d_%s.mp3' % (i, ln['shot'], ln['role']))
    try:
        inst = ArkTTS(config={
            'out_path': str(out),
            'voice': ln['voice'],
            'emotion': ln['emotion'],
        })
        res = inst.synthesize(ln['text'], voice=ln['voice'])
        print("  [%2d] 镜%02d %-4s %-14s → %5.1f KB  %.2f 秒  %s"
              % (i, ln['shot'], ln['role'], ln['text'][:8],
                 Path(res.path).stat().st_size / 1024,
                 res.duration, ln['emotion']))
        ok += 1
    except Exception as e:
        print("  [%2d] ❌ %s" % (i, str(e)[:50]))

print()
print("=" * 74)
print("成功 %d / %d" % (ok, len(lines)))
print("=" * 74)
print()
print("输出:", OUT)
