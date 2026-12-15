# -*- coding: utf-8 -*-
"""测试火山 2.0 各音色的情绪表现 + emotion 参数。"""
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
OUT = Path(r'D:\deepseek文件区\manju\_tts_compare')
OUT.mkdir(exist_ok=True)

# 待测音色
SPEAKERS = [
    ("zh_female_gaolengyujie_uranus_bigtts", "高冷御姐"),
    ("zh_male_shaonianzixin_uranus_bigtts", "少年梓辛"),
    ("zh_female_wanwanxiaohe_uranus_bigtts", "湾湾小何"),
    ("zh_female_shuangkuaisisi_uranus_bigtts", "爽快思思"),
    ("zh_female_tianmeixiaoyuan_uranus_bigtts", "甜美小源"),
    ("zh_male_yangguangqingnian_uranus_bigtts", "阳光青年"),
    ("zh_male_yuanboxiaoshu_uranus_bigtts", "渊博小叔"),
]

# 测试台词（情感戏）
TEXT = "疼就说。"

# 情绪参数尝试
EMOTIONS = [
    (None, "无情绪参数"),
    ("tender", "温柔"),
    ("sad", "悲伤"),
    ("angry", "生气"),
    ("happy", "开心"),
]


def synth(speaker, emotion=None, text=TEXT, rate=None):
    audio_params = {
        "format": "mp3",
        "sample_rate": 24000,
    }
    if rate is not None:
        audio_params["speech_rate"] = int(rate)
    if emotion:
        audio_params["emotion"] = emotion

    payload = {
        "user": {"uid": "manju"},
        "req_params": {
            "text": text,
            "speaker": speaker,
            "audio_params": audio_params,
        },
    }

    headers = {
        "X-Api-Key": TOKEN,
        "X-Api-Resource-Id": "seed-tts-2.0",
        "X-Api-Request-Id": str(uuid.uuid4()),
        "Content-Type": "application/json",
    }

    req = urllib.request.Request(
        URL,
        data=json.dumps(payload, ensure_ascii=False).encode('utf-8'),
        headers=headers, method='POST')

    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        return None, 'HTTP %d: %s' % (
            e.code, e.read().decode('utf-8', 'replace')[:200])
    except Exception as e:
        return None, repr(e)[:150]

    text_r = raw.decode('utf-8', 'replace')
    chunks = []
    errors = []

    for line in text_r.split('\n'):
        line = line.strip()
        if line.startswith('data:'):
            line = line[5:].strip()
        if not line or line == '[DONE]':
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
                decoded = base64.b64decode(b64)
                if decoded:
                    chunks.append(decoded)
            except Exception:
                pass

    if chunks:
        return b''.join(chunks), None
    return None, '; '.join(errors[:2]) or 'no audio'


print("=" * 74)
print("第一部分：各音色对比（同一句台词）")
print("=" * 74)
print()
print("台词：%s" % TEXT)
print()

results = []
for speaker, label in SPEAKERS:
    audio, err = synth(speaker)
    if audio:
        out = OUT / ('音色_%s.mp3' % label)
        out.write_bytes(audio)
        print("  ✅ %-10s  %.1f KB  → %s" % (label, len(audio) / 1024,
                                            out.name))
        results.append((speaker, label, audio))
    else:
        print("  ❌ %-10s  %s" % (label, err))
    print()

print("=" * 74)
print("第二部分：情绪参数测试（用爽快思思）")
print("=" * 74)
print()

TEST_SPEAKER = "zh_female_shuangkuaisisi_uranus_bigtts"

for emotion, emo_label in EMOTIONS:
    audio, err = synth(TEST_SPEAKER, emotion=emotion)
    tag = emo_label if emotion else '无参数'
    if audio:
        out = OUT / ('情绪_%s.mp3' % tag)
        out.write_bytes(audio)
        print("  ✅ %-10s  %.1f KB  → %s" % (tag, len(audio) / 1024,
                                            out.name))
    else:
        print("  ❌ %-10s  %s" % (tag, str(err)[:80]))
    print()

print("=" * 74)
print("输出目录:", OUT)
print("=" * 74)
