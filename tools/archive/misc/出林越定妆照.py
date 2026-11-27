# -*- coding: utf-8 -*-
"""出林越定妆照（用 shot_01 远景做参考）。

目标：半身清晰照，能看清脸、服装、气质。
这张之后会用来生成林越的所有其他镜头。
"""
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
OUT = Path(r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\images_new')
OUT.mkdir(parents=True, exist_ok=True)

# 参考图：shot_01（林越远景）
REF = OUT / 'shot_01.png'
if not REF.exists():
    print("❌ 参考图不存在")
    sys.exit(1)

raw = REF.read_bytes()
data_uri = 'data:image/png;base64,' + base64.b64encode(raw).decode()

PROMPT = (
    '同一个男人，半身像，正面略侧，站在雪夜里。'
    '他二十岁上下，头发凌乱半束，脸上有干涸的血痕和擦伤，'
    '神情疲惫而隐忍，嘴唇紧抿，眼神低垂。'
    '穿着深色破旧的布质长衫，肩部有磨损，衣襟染着暗色血迹。'
    '肩头和头发上落着雪。背景是雪夜，虚化。'
    '古风武侠写实，电影质感，低饱和，'
    '竖版，不要任何文字，不要水印'
)

print("=" * 70)
print("出林越定妆照")
print("=" * 70)
print()
print("参考图: shot_01.png (%.0f KB)" % (len(raw) / 1024))
print()

payload = {
    'model': 'doubao-seedream-5-5-261028',
    'prompt': PROMPT,
    'image': data_uri,
    'size': '1080x1920',
    'response_format': 'url',
    'watermark': False,
}

req = urllib.request.Request(
    BASE + '/images/generations',
    data=json.dumps(payload, ensure_ascii=False).encode(),
    headers={'Authorization': 'Bearer ' + KEY,
             'Content-Type': 'application/json'},
    method='POST')

t0 = time.time()
try:
    with urllib.request.urlopen(req, timeout=180) as r:
        d = json.loads(r.read().decode())
    url = d['data'][0]['url']
    usage = d.get('usage') or {}
    print("✅ 生成成功 %.0f 秒" % (time.time() - t0))
    print("   usage:", json.dumps(usage))

    with urllib.request.urlopen(url, timeout=120) as r:
        data = r.read()

    fp = OUT / 'char_linyue.png'
    fp.write_bytes(data)
    print("✅ 保存:", fp.name, "%.0f KB" % (len(data) / 1024))

except urllib.error.HTTPError as e:
    print("❌ HTTP %d: %s" % (e.code, e.read().decode()[:300]))
except Exception as e:
    print("❌", repr(e)[:200])
