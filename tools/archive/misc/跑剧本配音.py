# -*- coding: utf-8 -*-
"""用最终配置跑一遍剧本里的台词（走完整管线路径）。"""
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

import os
from pathlib import Path

os.environ['VOLC_TTS_TOKEN'] = 'b7d193a4-a48d-459c-82e3-63403bc40c08'

from manju import config
from manju.tts import voice_for

OUT = Path(r'D:\deepseek文件区\manju\_tts_管线验证')
OUT.mkdir(exist_ok=True)

# 从剧本里取所有台词
import json

P = Path(r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\script.json')
d = json.loads(P.read_text(encoding='utf-8'))

lines = []
for shot in (d.get('shots') or []):
    idx = shot.get('index')
    for dl in (shot.get('dialogues') or []):
        text = (dl.get('text') or '').strip()
        if text:
            lines.append({
                'shot': idx,
                'role': dl.get('role', '?'),
                'text': text,
            })

print("=" * 74)
print("剧本台词清单（%d 句）" % len(lines))
print("=" * 74)
print()

for ln in lines:
    voice = voice_for(ln['role'], memory=None)
    print("  镜 %02d  %-6s  %-20s  → %s"
          % (ln['shot'], ln['role'], ln['text'][:16], voice))

print()
print("=" * 74)
print("开始生成")
print("=" * 74)
print()

from manju.plugins.tts.ark import ArkTTS

# 情绪映射（按台词内容猜）
def guess_emotion(text):
    if any(k in text for k in ('疼', '不疼', '骗人')):
        return 'tender'
    if any(k in text for k in ('灯会', '一天', '好')):
        return 'happy'
    if any(k in text for k in ('军情', '紧急')):
        return 'angry'
    return 'tender'


ok = 0
fail = 0

for i, ln in enumerate(lines, 1):
    voice = voice_for(ln['role'], memory=None)
    emotion = guess_emotion(ln['text'])

    out = OUT / ('%02d_镜%02d_%s.mp3' % (i, ln['shot'], ln['role']))

    try:
        inst = ArkTTS(config={
            'out_path': str(out),
            'voice': voice,
            'emotion': emotion,
        })
        res = inst.synthesize(ln['text'], voice=voice)

        print("  [%d] 镜%02d %-4s %-14s → %5.1f KB  %.2f 秒  (%s)"
              % (i, ln['shot'], ln['role'], ln['text'][:8],
                 Path(res.path).stat().st_size / 1024,
                 res.duration, emotion))
        ok += 1
    except Exception as e:
        print("  [%d] 镜%02d %-4s %-14s → ❌ %s"
              % (i, ln['shot'], ln['role'], ln['text'][:8],
                 str(e)[:40]))
        fail += 1

print()
print("=" * 74)
print("成功 %d / %d，失败 %d" % (ok, len(lines), fail))
print("=" * 74)
print()
print("输出:", OUT)
