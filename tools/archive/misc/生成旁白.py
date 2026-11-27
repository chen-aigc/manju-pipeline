# -*- coding: utf-8 -*-
"""生成旁白配音（前 21 镜的旁白）。

旁白用低沉男声，节奏慢，适合叙事。
"""
import base64
import json
import sys
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')
import os

os.environ['VOLC_TTS_TOKEN'] = 'b7d193a4-a48d-459c-82e3-63403bc40c08'

from manju.plugins.tts.ark import ArkTTS

OUT = Path(r'D:\deepseek文件区\manju\_tts_旁白')
OUT.mkdir(exist_ok=True)

# 旁白音色：渊博小叔（沉稳男声）
VOICE = 'zh_male_yuanboxiaoshu_uranus_bigtts'

# 前 21 镜的旁白（从剧本取）
NARRATIONS = [
    (1, '那年雪夜，他站在院门外。'),
    (3, '他怕血弄脏她刚扫净的台阶。'),
    (6, '她把他按在灯下。'),
    (14, '窗外雪落无声。'),
    (21, '林越低下头，喉结动了动。'),
]

print("=" * 70)
print("生成旁白")
print("=" * 70)
print()
print("音色: 渊博小叔（沉稳男声）")
print()

ok = 0
for shot, text in NARRATIONS:
    out = OUT / ('旁白_镜%02d.mp3' % shot)
    print("镜%02d  %s" % (shot, text), end='  ')
    sys.stdout.flush()

    try:
        inst = ArkTTS(config={
            'out_path': str(out),
            'voice': VOICE,
            'emotion': 'tender',   # 温柔，像是在讲述往事
        })
        res = inst.synthesize(text, voice=VOICE)
        print("✅ %.1f KB  %.2f 秒"
              % (out.stat().st_size / 1024, res.duration))
        ok += 1
    except Exception as e:
        print("❌ %s" % str(e)[:80])

print()
print("=" * 70)
print("成功 %d / %d" % (ok, len(NARRATIONS)))
print("=" * 70)
print("输出:", OUT)
