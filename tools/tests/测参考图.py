# -*- coding: utf-8 -*-
"""测 Seedream 的参考图功能（image 参数）——能否保持人物一致。"""
import base64
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

from manju import config

KEY = getattr(config, 'ARK_API_KEY', '')
BASE = 'https://ark.cn-beijing.volces.com/api/v3'
OUT = Path(r'D:\deepseek文件区\manju\_ark_ref')
OUT.mkdir(exist_ok=True)

# 用已有的月白图做参考
REF = Path(r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\images_new\shot_04.png')
if not REF.exists():
    print("❌ 参考图不存在:", REF)
    sys.exit(1)

raw = REF.read_bytes()
b64 = base64.b64encode(raw).decode()
data_uri = 'data:image/png;base64,' + b64

print("=" * 70)
print("Seedream 参考图测试")
print("=" * 70)
print()
print("参考图:", REF.name, "%.0f KB" % (len(raw) / 1024))
print()

# 不同的参数写法
CASES = [
    ('A_image字段_字符串', {
        'model': 'doubao-seedream-5-5-261028',
        'prompt': '同一个少女，坐在木凳上低头缝衣，油灯暖光，水墨质感',
        'image': data_uri,
        'size': '1080x1920',
        'response_format': 'url',
        'watermark': False,
    }),
    ('B_image字段_数组', {
        'model': 'doubao-seedream-5-5-261028',
        'prompt': '同一个少女，坐在木凳上低头缝衣，油灯暖光，水墨质感',
        'image': [data_uri],
        'size': '1080x1920',
        'response_format': 'url',
        'watermark': False,
    }),
    ('C_reference_image', {
        'model': 'doubao-seedream-5-5-261028',
        'prompt': '同一个少女，坐在木凳上低头缝衣，油灯暖光，水墨质感',
        'reference_image': data_uri,
        'size': '1080x1920',
        'response_format': 'url',
        'watermark': False,
    }),
]


def gen(payload, label):
    req = urllib.request.Request(
        BASE + '/images/generations',
        data=json.dumps(payload, ensure_ascii=False).encode(),
        headers={'Authorization': 'Bearer ' + KEY,
                 'Content-Type': 'application/json'},
        method='POST')
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            d = json.loads(r.read().decode())
        url = d['data'][0]['url']
        usage = d.get('usage') or {}

        with urllib.request.urlopen(url, timeout=120) as r:
            data = r.read()

        fp = OUT / ('%s.png' % label)
        fp.write_bytes(data)
        print("  ✅ 成功  %.0f KB  usage: %s"
              % (len(data) / 1024, json.dumps(usage)))
        return fp

    except urllib.error.HTTPError as e:
        print("  ❌ HTTP %d: %s" % (e.code, e.read().decode()[:200]))
        return None
    except Exception as e:
        print("  ❌", repr(e)[:100])
        return None


for label, payload in CASES:
    print("-" * 70)
    print(label)
    print("-" * 70)
    gen(payload, label)
    print()

print("=" * 70)
print("输出")
print("=" * 70)
for f in sorted(OUT.glob('*.png')):
    print("  %-24s %.0f KB" % (f.name, f.stat().st_size / 1024))
