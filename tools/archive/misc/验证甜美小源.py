# -*- coding: utf-8 -*-
"""验证：甜美小源加不同情绪，效果差异有多大。"""
import base64
import hashlib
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
OUT = Path(r'D:\deepseek文件区\manju\_tts_甜美小源验证')
OUT.mkdir(exist_ok=True)

SPEAKER = "zh_female_tianmeixiaoyuan_uranus_bigtts"
TEXT = "林越，城南上元节有灯会。"

EMOTIONS = [None, "happy", "tender", "sad", "serious",
            "comfort", "surprised", "neutral"]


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

    if not chunks:
        return None, 'no audio'
    return b''.join(chunks), None


print("=" * 74)
print("甜美小源 · 情绪效果验证")
print("=" * 74)
print()
print("音色: 甜美小源（女·少女）")
print("台词: %s" % TEXT)
print()

results = []

for emo in EMOTIONS:
    label = emo if emo else '无情绪'
    audio, err = synth(emo)

    if audio:
        # 计算指纹（判断是否相同音频）
        md5 = hashlib.md5(audio).hexdigest()[:8]
        out = OUT / ('%s.mp3' % label)
        out.write_bytes(audio)

        results.append((label, len(audio), md5))
        print("  %-10s  %6.1f KB  md5=%s" % (label, len(audio) / 1024, md5))
    else:
        print("  %-10s  ❌ %s" % (label, err))

print()
print("=" * 74)
print("分析")
print("=" * 74)
print()

if results:
    # 按大小分组
    groups = {}
    for label, size, md5 in results:
        groups.setdefault(md5, []).append(label)

    print("相同音频的组（说明这些情绪被忽略，退化为同一个）:")
    for md5, labels in groups.items():
        if len(labels) > 1:
            print("  %s: %s" % (md5, ', '.join(labels)))

    print()
    print("独有效果（真的改变了音频）:")
    for md5, labels in groups.items():
        if len(labels) == 1:
            print("  %s: %s" % (md5, ', '.join(labels)))

print()
print("=" * 74)
print("输出:", OUT)
print("=" * 74)
