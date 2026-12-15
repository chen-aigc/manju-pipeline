# -*- coding: utf-8 -*-
"""区分：是随机差异，还是情绪真的生效。

方法：
    同一参数调用 3 次，看大小波动范围
    不同情绪调用 2 次，看是否超出波动范围
"""
import os
import base64
import json
import statistics
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

TOKEN = os.environ.get('VOLC_TTS_TOKEN', '')
URL = "https://openspeech.bytedance.com/api/v3/tts/unidirectional"
OUT = Path(r'D:\deepseek文件区\manju\_tts_统计')
OUT.mkdir(exist_ok=True)

SPEAKER = "zh_female_tianmeixiaoyuan_uranus_bigtts"
TEXT = "林越，城南上元节有灯会。"


def synth(emotion, scale=None):
    ap = {'format': 'mp3', 'sample_rate': 24000}
    if emotion:
        ap['emotion'] = emotion
    if scale and 0.5 <= scale <= 2.0:
        ap['emotion_scale'] = round(float(scale), 2)

    payload = {
        'user': {'uid': 'manju'},
        'req_params': {
            'text': TEXT,
            'speaker': SPEAKER,
            'audio_params': ap,
        },
    }
    headers = {
        'X-Api-Key': TOKEN,
        'X-Api-Resource-Id': 'seed-tts-2.0',
        'X-Api-Request-Id': str(uuid.uuid4()),
        'Content-Type': 'application/json',
    }
    req = urllib.request.Request(
        URL,
        data=json.dumps(payload, ensure_ascii=False).encode(),
        headers=headers, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            raw = r.read()
    except Exception:
        return 0

    total = 0
    for line in raw.decode('utf-8', 'replace').split('\n'):
        line = line.strip()
        if line.startswith('data:'):
            line = line[5:].strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            b64 = obj.get('data')
            if isinstance(b64, str) and b64:
                try:
                    total += len(base64.b64decode(b64))
                except Exception:
                    pass
    return total


print("=" * 74)
print("统计验证：随机差异 vs 情绪差异")
print("=" * 74)
print()
print("同一参数重复 3 次，看波动")
print()

# 基准：无情绪，3 次
base_sizes = []
for i in range(3):
    s = synth(None)
    base_sizes.append(s)
    print("  无情绪 #%d: %d B" % (i + 1, s))

base_mean = statistics.mean(base_sizes)
base_stdev = statistics.stdev(base_sizes) if len(base_sizes) > 1 else 0
print()
print("  均值: %.0f  标准差: %.0f  波动范围: ±%.1f%%"
      % (base_mean, base_stdev,
         base_stdev / base_mean * 100 if base_mean else 0))

print()
print("=" * 74)
print("各情绪 × 2 次")
print("=" * 74)
print()

EMOTIONS = ["happy", "tender", "sad", "angry", "serious", "comfort"]

for emo in EMOTIONS:
    sizes = []
    for i in range(2):
        s = synth(emo)
        sizes.append(s)

    mean = statistics.mean(sizes)
    diff = (mean - base_mean) / base_mean * 100 if base_mean else 0

    # 判断：超出基准波动 3 倍 = 真的生效
    threshold = max(base_stdev * 3, base_mean * 0.02)
    real = abs(mean - base_mean) > threshold

    mark = "✅ 生效" if real else "~ 无差异"
    print("  %-10s %6.1f KB  (%+.1f%%)  %s"
          % (emo, mean / 1024, diff, mark))

print()
print("=" * 74)
print("基准大小: %.1f KB   3σ 阈值: ±%.1f%%"
      % (base_mean / 1024,
         threshold / base_mean * 100 if base_mean else 0))
print("=" * 74)
