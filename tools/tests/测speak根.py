# -*- coding: utf-8 -*-
"""验证 <speak> 根元素是否是关键。"""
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
OUT = Path(r'D:\deepseek文件区\manju\_tts_speak')
OUT.mkdir(exist_ok=True)

SPEAKER = "zh_female_tianmeixiaoyuan_uranus_bigtts"

BASE_AP = {
    'format': 'mp3',
    'sample_rate': 24000,
    'emotion': 'tender',
    'emotion_scale': 1.0,
}


def synth(ssml, label):
    payload = {
        'user': {'uid': 'manju'},
        'req_params': {
            'ssml': ssml,
            'speaker': SPEAKER,
            'audio_params': BASE_AP,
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
        return None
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


CASES = [
    ("00_纯文本", "<speak>疼就说。</speak>"),

    # break：有无 speak
    ("01_break_无speak", '疼，<break time="500ms"></break>就说。'),
    ("02_break_有speak", '<speak>疼，<break time="500ms"></break>就说。</speak>'),

    # prosody：有无 speak
    ("03_prosody_无speak", '<prosody rate="slow">疼就说。</prosody>'),
    ("04_prosody_有speak",
     '<speak><prosody rate="slow">疼就说。</prosody></speak>'),

    # emphasis：有无 speak
    ("05_emphasis_无speak",
     '<emphasis level="strong">疼</emphasis>就说。'),
    ("06_emphasis_有speak",
     '<speak><emphasis level="strong">疼</emphasis>就说。</speak>'),

    # phoneme 读音
    ("07_phoneme", '<speak>疼就<phoneme alphabet="py" ph="shuo4">说</phoneme>。</speak>'),

    # prosody 更多属性
    ("08_prosody_pitch",
     '<speak><prosody pitch="+10%">疼就说。</prosody></speak>'),
    ("09_prosody_volume",
     '<speak><prosody volume="loud">疼就说。</prosody></speak>'),

    # 完整组合
    ("10_完整组合",
     '<speak><prosody rate="slow">疼，'
     '<break time="600ms"></break>'
     '<emphasis level="strong">就说</emphasis>。</prosody></speak>'),

    # effect
    ("11_effect_sad",
     '<speak><emotion_category>sad</emotion_category>疼就说。</speak>'),
]

print("=" * 74)
print("<speak> 根元素测试")
print("=" * 74)
print()

results = []

for i, (label, ssml) in enumerate(CASES):
    audio = synth(ssml, label)
    if audio:
        out = OUT / ('%s.mp3' % label)
        out.write_bytes(audio)
        results.append((label, len(audio)))
        print("  ✅ %-24s %6.1f KB" % (label, len(audio) / 1024))
    else:
        results.append((label, 0))
        print("  ❌ %-24s 失败" % label)

print()
print("=" * 74)
print("对比：有无 <speak> 的差异")
print("=" * 74)
print()

base = next((s for l, s in results if l.startswith('00_')), 0)
print("  基准（<speak>纯文本）: %.1f KB" % (base / 1024))
print()

pairs = [
    ('break', '01_break_无speak', '02_break_有speak'),
    ('prosody', '03_prosody_无speak', '04_prosody_有speak'),
    ('emphasis', '05_emphasis_无speak', '06_emphasis_有speak'),
]

for name, no_speak, with_speak in pairs:
    s1 = dict(results).get(no_speak, 0)
    s2 = dict(results).get(with_speak, 0)
    print("  %-10s 无speak %6.1f KB  |  有speak %6.1f KB  |  差 %+.1f%%"
          % (name, s1 / 1024, s2 / 1024,
             (s2 - s1) / s1 * 100 if s1 else 0))

print()
print("输出:", OUT)
