# -*- coding: utf-8 -*-
"""测试大量女声，找出你账号能用的。"""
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
OUT = Path(r'D:\deepseek文件区\manju\_tts_女声全集')
OUT.mkdir(exist_ok=True)

# 尽可能多的女声候选（豆包 2.0 系列）
FEMALE_VOICES = [
    # 已测
    ("zh_female_tianmeixiaoyuan_uranus_bigtts", "甜美小源", "少女·甜"),
    ("zh_female_shuangkuaisisi_uranus_bigtts", "爽快思思", "活泼"),
    ("zh_female_gaolengyujie_uranus_bigtts", "高冷御姐", "冷漠"),
    ("zh_female_wanwanxiaohe_uranus_bigtts", "湾湾小何", "温柔"),

    # 未测候选
    ("zh_female_qingxinnvsheng_uranus_bigtts", "清新女声", "清新"),
    ("zh_female_wenrouxiaoya_uranus_bigtts", "温柔小雅", "温柔"),
    ("zh_female_linjianvhai_uranus_bigtts", "邻家女孩", "亲切"),
    ("zh_female_yingyujiaoxue_uranus_bigtts", "英语教学", "清晰"),
    ("zh_female_kefunvsheng_uranus_bigtts", "客服女声", "标准"),
    ("zh_female_zhixingnvsheng_uranus_bigtts", "知性女声", "成熟"),
    ("zh_female_roumeinvyou_uranus_bigtts", "柔美女友", "柔和"),
    ("zh_female_meilinvyou_uranus_bigtts", "美丽女友", "甜"),
    ("zh_female_xiaohe_uranus_bigtts", "小何", "温柔"),
    ("zh_female_yuanqi_uranus_bigtts", "元气", "活力"),
    ("zh_female_shaonv_uranus_bigtts", "少女", "少女"),
    ("zh_female_venus_uranus_bigtts", "维纳斯", "优雅"),
    ("zh_female_taozi_uranus_bigtts", "桃子", "可爱"),
]

TEXT = "疼就说。"


def test(speaker):
    ap = {'format': 'mp3', 'sample_rate': 24000,
          'emotion': 'tender', 'emotion_scale': 1.0}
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
    except urllib.error.HTTPError as e:
        return 0, 'HTTP %d' % e.code
    except Exception as e:
        return 0, repr(e)[:50]

    text = raw.decode('utf-8', 'replace')
    total = 0
    err = None
    for line in text.split('\n'):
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
            err = obj.get('message', '')
        b64 = obj.get('data')
        if isinstance(b64, str) and b64:
            try:
                total += len(base64.b64decode(b64))
            except Exception:
                pass
    return total, err


print("=" * 74)
print("女声全集测试")
print("=" * 74)
print()
print("台词: %s" % TEXT)
print("情绪: tender (scale=1.0)")
print()

ok = []
fail = []

for speaker, label, desc in FEMALE_VOICES:
    size, err = test(speaker)

    if size > 500:
        out = OUT / ('%s_%s.mp3' % (label, desc))
        out.write_bytes(
            # 重新生成一遍保存（上面只统计大小）
            b'')
        # 重新调用保存
        ap = {'format': 'mp3', 'sample_rate': 24000,
              'emotion': 'tender', 'emotion_scale': 1.0}
        payload = {
            'user': {'uid': 'manju'},
            'req_params': {'text': TEXT, 'speaker': speaker,
                           'audio_params': ap},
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
        chunks = []
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                raw2 = r.read()
            for line in raw2.decode('utf-8', 'replace').split('\n'):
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
            out.write_bytes(b''.join(chunks))
        except Exception:
            pass

        print("  ✅ %-10s %-6s %6.1f KB" % (label, desc, size / 1024))
        ok.append((label, desc, size))
    else:
        reason = (err or 'unknown')[:40]
        print("  ❌ %-10s %-6s %s" % (label, desc, reason))
        fail.append((label, desc, reason))

print()
print("=" * 74)
print("可用: %d / %d" % (len(ok), len(FEMALE_VOICES)))
print("=" * 74)
print()
for label, desc, size in ok:
    print("  ✅ %-10s %-6s %6.1f KB" % (label, desc, size / 1024))

print()
print("输出:", OUT)
