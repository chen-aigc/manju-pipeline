# -*- coding: utf-8 -*-
"""测试 SSML 支持：气口停顿、重音、语速变化。"""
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
OUT = Path(r'D:\deepseek文件区\manju\_tts_ssml')
OUT.mkdir(exist_ok=True)

SPEAKER_WANBAI = "zh_female_tianmeixiaoyuan_uranus_bigtts"
SPEAKER_LINYUE = "zh_male_qingshuangnanda_uranus_bigtts"


def synth(text, speaker, emotion='tender', enable_ssml=True):
    ap = {
        'format': 'mp3',
        'sample_rate': 24000,
        'emotion': emotion,
        'emotion_scale': 1.0,
    }
    if enable_ssml:
        ap['enable_ssml'] = True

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


CASES = [
    # (标签, 文本, 音色, 情绪, 开SSML)
    ("基准_无SSML", "疼就说。", SPEAKER_WANBAI, 'tender', False),

    ("断句_句号停顿", "疼，<break time='500ms'/>就说。",
     SPEAKER_WANBAI, 'tender', True),

    ("断句_长停顿", "疼，<break time='1s'/>就说。",
     SPEAKER_WANBAI, 'tender', True),

    ("强调_疼", "<emphasis level='strong'>疼</emphasis>就说。",
     SPEAKER_WANBAI, 'tender', True),

    ("语速_慢", "<prosody rate='slow'>疼就说。</prosody>",
     SPEAKER_WANBAI, 'tender', True),

    ("语速_快", "<prosody rate='fast'>疼就说。</prosody>",
     SPEAKER_WANBAI, 'tender', True),

    ("组合_停顿+强调",
     "疼<break time='300ms'/><emphasis level='strong'>就说</emphasis>。",
     SPEAKER_WANBAI, 'tender', True),

    ("林越_气口",
     "不疼<break time='800ms'/>。",
     SPEAKER_LINYUE, 'tender', True),
]

print("=" * 74)
print("SSML 支持测试")
print("=" * 74)
print()

results = []

for i, (label, text, speaker, emotion, ssml) in enumerate(CASES, 1):
    print("-" * 74)
    print("[%d] %s" % (i, label))
    print("    文本: %s" % text)
    print("    SSML: %s" % ('开' if ssml else '关'))
    print("-" * 74)

    audio, err = synth(text, speaker, emotion, ssml)

    if audio:
        out = OUT / ('%02d_%s.mp3' % (i, label))
        out.write_bytes(audio)
        print("  ✅ %.1f KB" % (len(audio) / 1024))
        results.append((label, len(audio), 'OK'))
    else:
        print("  ❌ %s" % str(err)[:150])
        results.append((label, 0, str(err)[:50]))

    print()

print("=" * 74)
print("汇总")
print("=" * 74)
print()

base = next((s for l, s, _ in results if '基准' in l), 0)

for label, size, status in results:
    if size:
        diff = (size - base) / base * 100 if base else 0
        print("  %-24s %6.1f KB  (%+.1f%%)"
              % (label, size / 1024, diff))
    else:
        print("  %-24s ❌ %s" % (label, status))
