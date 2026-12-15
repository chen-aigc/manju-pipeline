# -*- coding: utf-8 -*-
"""用阳光青年测全部台词，配合适的情绪。"""
import base64
import json
import sys
import os
import urllib.error
import urllib.request
import uuid
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

TOKEN = os.environ.get('VOLC_TTS_TOKEN', '')
URL = "https://openspeech.bytedance.com/api/v3/tts/unidirectional"
OUT = Path(r'D:\deepseek文件区\manju\_tts_阳光青年')
OUT.mkdir(exist_ok=True)

SPEAKER = "zh_male_yangguangqingnian_uranus_bigtts"

# 全部台词 + 情绪设计
CASES = [
    # 月白（试用阳光青年，看男声能否假装女声... 不行的话就只测林越）
    # 先测林越的台词
    ("不疼。", "sad", 1.0, "林越·隐忍"),
    ("好。", "tender", 1.0, "林越·郑重"),
    ("疼就说。", "tender", 1.0, "测试·温柔"),
    ("骗人。", "tender", 1.0, "测试·嗔怪"),
    ("林越，城南上元节有灯会。", "happy", 1.0, "测试·期待"),
    ("就一天。不许说军情紧急。", "angry", 1.0, "测试·坚持"),
]


def synth(text, emotion, scale):
    ap = {'format': 'mp3', 'sample_rate': 24000}
    if emotion:
        ap['emotion'] = emotion
    if scale is not None and 0.5 <= scale <= 2.0:
        ap['emotion_scale'] = round(float(scale), 2)

    payload = {
        'user': {'uid': 'manju'},
        'req_params': {
            'text': text,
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
    except urllib.error.HTTPError as e:
        return None, 'HTTP %d' % e.code
    except Exception as e:
        return None, repr(e)[:50]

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
    if chunks:
        return b''.join(chunks), None
    return None, 'no audio'


print("=" * 74)
print("阳光青年 · 全情绪测试")
print("=" * 74)
print()

for i, (text, emotion, scale, label) in enumerate(CASES, 1):
    print("-" * 74)
    print("[%d] %s" % (i, label))
    print("    %s" % text)
    print("    情绪：%s  强度：%.1f" % (emotion, scale))
    print("-" * 74)

    audio, err = synth(text, emotion, scale)
    if audio:
        out = OUT / ('%02d_%s_%s.mp3' % (i, label.split('·')[0], emotion))
        out.write_bytes(audio)
        print("  ✅ %-32s %.1f KB" % (out.name, len(audio) / 1024))
    else:
        print("  ❌", err)
    print()

print("=" * 74)
print("输出:", OUT)
print("=" * 74)
for f in sorted(OUT.glob('*.mp3')):
    print("  %-40s %.1f KB" % (f.name, f.stat().st_size / 1024))
