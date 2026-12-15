# -*- coding: utf-8 -*-
"""测试正确的 SSML 用法：用 ssml 字段而不是 text。"""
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
OUT = Path(r'D:\deepseek文件区\manju\_tts_ssml2')
OUT.mkdir(exist_ok=True)

SPEAKER = "zh_female_tianmeixiaoyuan_uranus_bigtts"


def synth(payload_req, label):
    payload = {
        'user': {'uid': 'manju'},
        'req_params': payload_req,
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
        return None, 'HTTP %d: %s' % (
            e.code, e.read().decode('utf-8', 'replace')[:150])
    except Exception as e:
        return None, repr(e)[:60]

    chunks = []
    errors = []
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
        if not isinstance(obj, dict):
            continue
        code = obj.get('code')
        if code and code != 0:
            errors.append('%s:%s' % (code, obj.get('message', '')))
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
    return None, '; '.join(errors[:2]) or 'no audio'


BASE_AP = {
    'format': 'mp3',
    'sample_rate': 24000,
    'emotion': 'tender',
    'emotion_scale': 1.0,
}

CASES = [
    # 方案 1: text 字段（基准）
    ("A_text基准", {
        'text': '疼就说。',
        'speaker': SPEAKER,
        'audio_params': BASE_AP,
    }),

    # 方案 2: ssml 字段 + break 闭合标签
    ("B_ssml字段_break闭合", {
        'ssml': '疼，<break time="500ms"></break>就说。',
        'speaker': SPEAKER,
        'audio_params': BASE_AP,
    }),

    # 方案 3: ssml 字段 + 自闭合
    ("C_ssml字段_break自闭合", {
        'ssml': '疼，<break time="500ms"/>就说。',
        'speaker': SPEAKER,
        'audio_params': BASE_AP,
    }),

    # 方案 4: ssml 字段 + 无属性
    ("D_ssml字段_break默认", {
        'ssml': '疼，<break></break>就说。',
        'speaker': SPEAKER,
        'audio_params': BASE_AP,
    }),

    # 方案 5: ssml 字段 + 长停顿
    ("E_ssml字段_1s", {
        'ssml': '疼，<break time="1s"></break>就说。',
        'speaker': SPEAKER,
        'audio_params': BASE_AP,
    }),

    # 方案 6: ssml 字段 + prosody 语速
    ("F_ssml_prosody慢", {
        'ssml': '<prosody rate="slow">疼就说。</prosody>',
        'speaker': SPEAKER,
        'audio_params': BASE_AP,
    }),

    # 方案 7: ssml 字段 + emphasis
    ("G_ssml_emphasis", {
        'ssml': '<emphasis level="strong">疼</emphasis>就说。',
        'speaker': SPEAKER,
        'audio_params': BASE_AP,
    }),
]

print("=" * 74)
print("SSML 正确用法测试")
print("=" * 74)
print()

results = []

for label, req_params in CASES:
    print("-" * 74)
    print(label)
    kind = 'text' if 'text' in req_params else 'ssml'
    content = req_params.get(kind, '')
    print("  字段: %s" % kind)
    print("  内容: %s" % content)
    print("-" * 74)

    audio, err = synth(req_params, label)

    if audio:
        out = OUT / ('%s.mp3' % label)
        out.write_bytes(audio)
        print("  ✅ %.1f KB" % (len(audio) / 1024))
        results.append((label, len(audio)))
    else:
        print("  ❌ %s" % str(err)[:150])
        results.append((label, 0))

    print()

print("=" * 74)
print("汇总")
print("=" * 74)
print()

base = next((s for l, s in results if l.startswith('A_')), 0)

for label, size in results:
    if size:
        diff = (size - base) / base * 100 if base else 0
        print("  %-28s %6.1f KB  (%+.1f%%)"
              % (label, size / 1024, diff))
    else:
        print("  %-28s ❌ 失败" % label)
