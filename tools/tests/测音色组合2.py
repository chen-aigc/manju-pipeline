# -*- coding: utf-8 -*-
"""修正解析后重测。"""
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
OUT = Path(r'D:\deepseek文件区\manju\_tts_test')
OUT.mkdir(exist_ok=True)

# 只测确认能用的
COMBOS = [
    ("zh_female_gaolengyujie_uranus_bigtts", "seed-tts-2.0", "高冷御姐2.0"),
    ("zh_male_shaonianzixin_uranus_bigtts", "seed-tts-2.0", "少年梓辛2.0"),
]


def test(speaker, resource, label):
    payload = {
        "user": {"uid": "manju"},
        "req_params": {
            "text": "疼就说。",
            "speaker": speaker,
            "audio_params": {"format": "mp3", "sample_rate": 24000},
        },
    }
    headers = {
        "X-Api-Key": TOKEN,
        "X-Api-Resource-Id": resource,
        "X-Api-Request-Id": str(uuid.uuid4()),
        "Content-Type": "application/json",
    }

    print("-" * 72)
    print(label)

    try:
        req = urllib.request.Request(
            URL,
            data=json.dumps(payload, ensure_ascii=False).encode('utf-8'),
            headers=headers,
            method='POST')
        with urllib.request.urlopen(req, timeout=90) as r:
            raw = r.read()

        text = raw.decode('utf-8', 'replace')
        chunks = []
        errors = []

        # 逐行解析 SSE
        for line in text.split('\n'):
            line = line.strip()
            if not line:
                continue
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

            # 错误
            code = obj.get('code')
            if code and code != 0:
                errors.append('%s: %s' % (code, obj.get('message', '')))

            # 音频：data 字段，不管长度
            b64 = obj.get('data')
            if isinstance(b64, str) and b64:
                try:
                    decoded = base64.b64decode(b64)
                    if decoded:
                        chunks.append(decoded)
                except Exception:
                    pass

        total = sum(len(c) for c in chunks)

        if total > 500:
            out = OUT / ('%s.mp3' % label)
            out.write_bytes(b''.join(chunks))
            print("  ✅ 成功  音频 %.1f KB  %d 块" % (total / 1024, len(chunks)))
            print("  已保存:", out)
            return True
        else:
            print("  ❌ 无音频  errors=%s" % (errors[:3] or '无'))
            print("  原始响应:", text[:200])
            return False

    except urllib.error.HTTPError as e:
        body = e.read().decode('utf-8', 'replace')[:200]
        print("  ❌ HTTP %d: %s" % (e.code, body))
        return False
    except Exception as e:
        print("  ❌ 异常: %r" % str(e)[:150])
        return False


print("=" * 72)
print("修正解析重测")
print("=" * 72)
print()

ok = []
for s, r, l in COMBOS:
    if test(s, r, l):
        ok.append(l)
    print()

print("=" * 72)
print("成功: %d / %d" % (len(ok), len(COMBOS)))
print("=" * 72)

# 检查文件
if ok:
    print()
    print("生成的音频文件:")
    for f in sorted(OUT.glob('*.mp3')):
        print("  %-24s %.1f KB" % (f.name, f.stat().st_size / 1024))
