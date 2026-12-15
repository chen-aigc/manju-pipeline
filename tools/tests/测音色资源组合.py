# -*- coding: utf-8 -*-
"""测试正确的音色 + Resource ID 组合。"""
import base64
import json
import sys
import os
import urllib.error
import urllib.request
import uuid

sys.stdout.reconfigure(encoding='utf-8')

TOKEN = os.environ.get('VOLC_TTS_TOKEN', '')
URL = "https://openspeech.bytedance.com/api/v3/tts/unidirectional"

# 音色 → Resource ID 映射
COMBOS = [
    # 1.0 音色 + 1.0 资源
    ("zh_female_shuangkuaisisi_moon_bigtts", "seed-tts-1.0", "爽快思思 1.0"),
    ("zh_male_yangguangqingnian_moon_bigtts", "seed-tts-1.0", "阳光青年 1.0"),
    ("zh_female_cancan_mars_bigtts", "seed-tts-1.0", "灿灿 1.0"),
    ("zh_male_yuanboxiaoshu_moon_bigtts", "seed-tts-1.0", "渊博小叔 1.0"),
    # 2.0 音色 + 2.0 资源
    ("zh_female_gaolengyujie_uranus_bigtts", "seed-tts-2.0", "高冷御姐 2.0"),
    ("zh_female_wanwanxiaohe_uranus_bigtts", "seed-tts-2.0", "湾湾小何 2.0"),
    ("zh_male_shaonianzixin_uranus_bigtts", "seed-tts-2.0", "少年梓辛 2.0"),
]


def test(speaker, resource, label):
    payload = {
        "user": {"uid": "manju"},
        "req_params": {
            "text": "疼就说。",
            "speaker": speaker,
            "audio_params": {
                "format": "mp3",
                "sample_rate": 24000,
            },
        },
    }
    headers = {
        "X-Api-Key": TOKEN,
        "X-Api-Resource-Id": resource,
        "X-Api-Request-Id": str(uuid.uuid4()),
        "Content-Type": "application/json",
    }

    print("-" * 72)
    print("%s" % label)
    print("  speaker:  %s" % speaker)
    print("  resource: %s" % resource)

    try:
        req = urllib.request.Request(
            URL,
            data=json.dumps(payload, ensure_ascii=False).encode('utf-8'),
            headers=headers,
            method='POST')
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()

        # 解析
        text = raw.decode('utf-8', 'replace')
        audio_chunks = []
        error = None

        for line in text.split('\n'):
            line = line.strip()
            if not line.startswith('data:'):
                continue
            payload_s = line[5:].strip()
            if not payload_s or payload_s == '[DONE]':
                continue
            try:
                obj = json.loads(payload_s)
            except json.JSONDecodeError:
                continue

            b64 = obj.get('data')
            if isinstance(b64, str) and len(b64) > 100:
                try:
                    audio_chunks.append(base64.b64decode(b64))
                except Exception:
                    pass
            elif obj.get('code') and obj.get('code') != 0:
                error = obj.get('message') or str(obj)

        total = sum(len(c) for c in audio_chunks)
        if total > 1000:
            print("  ✅ 成功  音频 %d KB  块数 %d"
                  % (total // 1024, len(audio_chunks)))
            # 保存
            from pathlib import Path
            out = Path(r'D:\deepseek文件区\manju\_tts_test') / (
                '%s.mp3' % label.replace(' ', '_'))
            out.parent.mkdir(exist_ok=True)
            out.write_bytes(b''.join(audio_chunks))
            print("  已保存:", out)
            return True
        else:
            print("  ❌ 无音频  %s" % (error or text[:150]))
            return False

    except urllib.error.HTTPError as e:
        body = e.read().decode('utf-8', 'replace')[:200]
        print("  ❌ HTTP %d: %s" % (e.code, body))
        return False
    except Exception as e:
        print("  ❌ 异常: %r" % str(e)[:150])
        return False


print("=" * 72)
print("音色 + Resource ID 组合测试")
print("=" * 72)
print()

ok = []
for speaker, resource, label in COMBOS:
    if test(speaker, resource, label):
        ok.append((speaker, resource, label))
    print()

print("=" * 72)
print("可用组合: %d / %d" % (len(ok), len(COMBOS)))
print("=" * 72)
for s, r, l in ok:
    print("  ✅ %-20s %s" % (l, s))
