# -*- coding: utf-8 -*-
"""用修正后的插件测试全部台词。"""
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

import os
from pathlib import Path

os.environ['VOLC_TTS_TOKEN'] = 'b7d193a4-a48d-459c-82e3-63403bc40c08'

from manju.plugins.tts.ark import ArkTTS

OUT = Path(r'D:\deepseek文件区\manju\_tts_最终')
OUT.mkdir(exist_ok=True)

# 按角色分配音色
WANBAI = "zh_female_tianmeixiaoyuan_uranus_bigtts"   # 甜美小源
LINYUE = "zh_male_shaonianzixin_uranus_bigtts"      # 少年梓辛

# 台词 + 情绪
CASES = [
    # 月白
    ("疼就说。", WANBAI, "tender", "月白·疼就说"),
    ("骗人。", WANBAI, "tender", "月白·骗人"),
    ("你手都在抖。", WANBAI, "tender", "月白·你手都在抖"),
    ("林越，城南上元节有灯会。", WANBAI, "happy", "月白·灯会"),
    ("就一天。不许说军情紧急。", WANBAI, "angry", "月白·就一天"),

    # 林越
    ("不疼。", LINYUE, "tender", "林越·不疼"),
    ("好。", LINYUE, "tender", "林越·好"),
]

print("=" * 74)
print("最终配音测试（emotion_scale 固定 1.0）")
print("=" * 74)
print()
print("月白音色: 甜美小源")
print("林越音色: 少年梓辛")
print()

for i, (text, voice, emotion, label) in enumerate(CASES, 1):
    print("-" * 74)
    print("[%d] %s" % (i, label))
    print("    %s" % text)
    print("    音色：%s  情绪：%s"
          % ('甜美小源' if voice == WANBAI else '少年梓辛', emotion))
    print("-" * 74)

    out = OUT / ('%02d_%s.mp3' % (i, label.replace('·', '_')))

    try:
        inst = ArkTTS(config={
            'out_path': str(out),
            'voice': voice,
            'emotion': emotion,
        })
        res = inst.synthesize(text, voice=voice)

        print("  ✅ %-28s %5.1f KB  %.2f 秒"
              % (out.name, Path(res.path).stat().st_size / 1024,
                 res.duration))

    except Exception as e:
        print("  ❌", type(e).__name__, str(e)[:150])

    print()

print("=" * 74)
print("输出:", OUT)
print("=" * 74)
for f in sorted(OUT.glob('*.mp3')):
    print("  %-36s %.1f KB" % (f.name, f.stat().st_size / 1024))
