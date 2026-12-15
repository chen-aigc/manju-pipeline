# -*- coding: utf-8 -*-
"""测每个音色支持哪些情绪。"""
import os
import base64
import json
import sys
import urllib.error
import urllib.request
import uuid

sys.stdout.reconfigure(encoding='utf-8')

TOKEN = os.environ.get('VOLC_TTS_TOKEN', '')
URL = "https://openspeech.bytedance.com/api/v3/tts/unidirectional"

SPEAKERS = [
    ("zh_female_shuangkuaisisi_uranus_bigtts", "爽快思思"),
    ("zh_female_tianmeixiaoyuan_uranus_bigtts", "甜美小源"),
    ("zh_male_shaonianzixin_uranus_bigtts", "少年梓辛"),
    ("zh_male_yangguangqingnian_uranus_bigtts", "阳光青年"),
    ("zh_male_yuanboxiaoshu_uranus_bigtts", "渊博小叔"),
    ("zh_female_gaolengyujie_uranus_bigtts", "高冷御姐"),
]

EMOTIONS = ["tender", "happy", "sad", "angry", "serious",
            "comfort", "neutral", "surprised"]

TEXT = "疼就说。"


def test(speaker, emotion):
    ap = {'format': 'mp3', 'sample_rate': 24000}
    if emotion:
        ap['emotion'] = emotion

    payload = {
        'user': {'uid': 'manju'},
        'req_params': {
            'text': TEXT,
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
        return total, None
    except urllib.error.HTTPError as e:
        return 0, 'HTTP %d' % e.code
    except Exception as e:
        return 0, repr(e)[:50]


print("=" * 76)
print("音色 × 情绪 支持矩阵")
print("=" * 76)
print()
print("台词：%s" % TEXT)
print()

# 表头
header = "%-10s" % "音色"
for e in EMOTIONS:
    header += " %-9s" % e[:8]
print(header)
print("-" * 76)

# 记录各音色的基准大小（无情绪）
results = {}

for speaker, label in SPEAKERS:
    base_size, err = test(speaker, None)
    row = "%-10s" % label
    results[label] = {'base': base_size, 'supported': []}

    for emo in EMOTIONS:
        size, e2 = test(speaker, emo)
        if size > 500 and size != base_size:
            # 和基准不同 = 情绪生效
            row += " %-9s" % "✅"
            results[label]['supported'].append(emo)
        elif size > 500:
            # 和基准一样 = 用了但无效果
            row += " %-9s" % "~"
        else:
            row += " %-9s" % "❌"
    print(row)

print()
print("=" * 76)
print("✅ = 有情绪效果   ~ = 接受但无差异   ❌ = 不支持/报错")
print("=" * 76)
print()

for label, r in results.items():
    if r['supported']:
        print("  %-10s 支持: %s" % (label, ', '.join(r['supported'])))
    else:
        print("  %-10s 没有可用情绪参数" % label)
