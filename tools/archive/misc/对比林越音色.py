# -*- coding: utf-8 -*-
"""对比少年梓辛 vs 清爽男大，用林越的全部台词。"""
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
OUT = Path(r'D:\deepseek文件区\manju\_tts_林越对比')
OUT.mkdir(exist_ok=True)

CANDIDATES = [
    ("zh_male_shaonianzixin_uranus_bigtts", "少年梓辛"),
    ("zh_male_qingshuangnanda_uranus_bigtts", "清爽男大"),
]

# 林越的台词（剧本里全部）
TEXTS = [
    ("不疼。", "tender"),
    ("好。", "tender"),
]


def synth(text, speaker, emotion):
    ap = {
        'format': 'mp3',
        'sample_rate': 24000,
        'emotion': emotion,
        'emotion_scale': 1.0,
    }

    payload = {
        'user': {'uid': 'manju'},
        'req_params': {
            'text': text,
            'speaker': speaker,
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
    except Exception:
        return None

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
    return b''.join(chunks) if chunks else None


print("=" * 74)
print("林越音色对比：少年梓辛 vs 清爽男大")
print("=" * 74)
print()

for speaker, label in CANDIDATES:
    print("-" * 74)
    print(label)
    print("-" * 74)

    for text, emotion in TEXTS:
        audio = synth(text, speaker, emotion)
        if audio:
            out = OUT / ('%s_%s_%s.mp3'
                         % (label, text.rstrip('。'), emotion))
            out.write_bytes(audio)
            print("  ✅ 「%s」  情绪=%s  %.1f KB"
                  % (text, emotion, len(audio) / 1024))
        else:
            print("  ❌ 「%s」 失败" % text)
    print()

print("=" * 74)
print("输出:", OUT)
print("=" * 74)
for f in sorted(OUT.glob('*.mp3')):
    print("  %-36s %.1f KB" % (f.name, f.stat().st_size / 1024))
