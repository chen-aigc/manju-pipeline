# -*- coding: utf-8 -*-
"""测 audio_params 里的腔调参数（不用 SSML）。"""
import os
import base64
import json
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

TOKEN = os.environ.get('VOLC_TTS_TOKEN', '')
URL = "https://openspeech.bytedance.com/api/v3/tts/unidirectional"
OUT = Path(r'D:\deepseek文件区\manju\_tts_params')
OUT.mkdir(exist_ok=True)

SPEAKER = "zh_female_tianmeixiaoyuan_uranus_bigtts"
TEXT = "疼就说。"


def synth(extra, label):
    ap = {
        'format': 'mp3',
        'sample_rate': 24000,
        'emotion': 'tender',
        'emotion_scale': 1.0,
    }
    ap.update(extra)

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
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        return None, 'HTTP %d' % e.code
    except Exception as e:
        return None, repr(e)[:40]

    chunks = []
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
                    d = base64.b64decode(b64)
                    if d:
                        chunks.append(d)
                except Exception:
                    pass
    return (b''.join(chunks) if chunks else None), None


CASES = [
    # 基准
    ("00_基准", {}),

    # 语速
    ("01_rate_-30_慢", {'speech_rate': -30}),
    ("02_rate_-50_最慢", {'speech_rate': -50}),
    ("03_rate_+30_快", {'speech_rate': 30}),

    # 音高
    ("04_pitch_-30_低", {'pitch_rate': -30}),
    ("05_pitch_+30_高", {'pitch_rate': 30}),

    # 音量
    ("06_loudness_+30", {'loudness_rate': 30}),
    ("07_loudness_-30", {'loudness_rate': -30}),

    # 备用字段名
    ("08_alt_pitch_semitone", {'pitch': -3}),
    ("09_alt_pitch_lowsemitone", {'pitch_semitone': -3}),
    ("10_alt_speech_rate", {'rate': -30}),
]

print("=" * 74)
print("腔调参数测试（audio_params，无 SSML）")
print("=" * 74)
print()
print("台词: %s" % TEXT)
print("音色: 甜美小源")
print()

results = []

for label, extra in CASES:
    audio, err = synth(extra, label)
    if audio:
        out = OUT / ('%s.mp3' % label)
        out.write_bytes(audio)
        results.append((label, len(audio)))
        print("  ✅ %-26s %6.1f KB" % (label, len(audio) / 1024))
    else:
        results.append((label, 0))
        print("  ❌ %-26s %s" % (label, err or ''))

print()
print("=" * 74)
print("与基准对比")
print("=" * 74)
print()

base = next((s for l, s in results if l.startswith('00_')), 0)
print("  基准: %.1f KB" % (base / 1024))
print()

for label, size in results[1:]:
    if size:
        diff = (size - base) / base * 100 if base else 0
        mark = '✅' if abs(diff) > 3 else '~'
        print("  %s %-26s %6.1f KB  (%+.1f%%)"
              % (mark, label, size / 1024, diff))
    else:
        print("  ❌ %-26s 失败" % label)

print()
print("输出:", OUT)
