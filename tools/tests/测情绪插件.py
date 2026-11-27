# -*- coding: utf-8 -*-
"""测试带情绪的完整插件。"""
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

import os
from pathlib import Path

os.environ['VOLC_TTS_TOKEN'] = 'b7d193a4-a48d-459c-82e3-63403bc40c08'

from manju.plugins.tts.ark import ArkTTS, EMOTIONS, VOICES

OUT = Path(r'D:\deepseek文件区\manju\_tts_emotion_final')
OUT.mkdir(exist_ok=True)

print("=" * 74)
print("带情绪的完整插件测试")
print("=" * 74)
print()
print("可用情绪:", ', '.join(sorted(EMOTIONS)))
print()

# 剧本台词 + 情绪设计
CASES = [
    # 月白
    ("疼就说。", "zh_female_shuangkuaisisi_uranus_bigtts",
     "tender", 1.3, "月白·关切（温柔，慢）"),
    ("骗人。", "zh_female_shuangkuaisisi_uranus_bigtts",
     "tender", 1.1, "月白·嗔怪（温柔）"),
    ("你手都在抖。", "zh_female_shuangkuaisisi_uranus_bigtts",
     "tender", 1.0, "月白·心疼（改爽快思思）"),
    ("林越，城南上元节有灯会。", "zh_female_tianmeixiaoyuan_uranus_bigtts",
     "happy", 1.2, "月白·期待（开心）"),
    ("就一天。不许说军情紧急。", "zh_female_shuangkuaisisi_uranus_bigtts",
     "angry", 1.1, "月白·坚持（俏皮生气）"),

    # 林越
    ("不疼。", "zh_male_shaonianzixin_uranus_bigtts",
     "sad", 1.0, "林越·隐忍（悲伤，慢）"),
    ("好。", "zh_male_shaonianzixin_uranus_bigtts",
     "serious", 1.0, "林越·郑重"),
]

for i, (text, voice, emotion, scale, label) in enumerate(CASES, 1):
    print("-" * 74)
    print("[%d] %s" % (i, label))
    print("    台词：%s" % text)
    print("    音色：%s  情绪：%s  强度：%d"
          % (VOICES.get(voice, voice), emotion, scale))
    print("-" * 74)

    out = OUT / ('%02d_%s.mp3' % (i, label.split('·')[0]))

    try:
        inst = ArkTTS(config={
            'out_path': str(out),
            'voice': voice,
            'emotion': emotion,
            'emotion_scale': scale,
        })
        res = inst.synthesize(text, voice=voice, rate=100)

        print("  ✅ %-10s %.1f KB  %.2f 秒"
              % (out.name, Path(res.path).stat().st_size / 1024,
                 res.duration))

    except Exception as e:
        print("  ❌", type(e).__name__, str(e)[:200])

    print()

print("=" * 74)
print("输出:", OUT)
print("=" * 74)
print()
for f in sorted(OUT.glob('*.mp3')):
    print("  %-40s %.1f KB" % (f.name, f.stat().st_size / 1024))
