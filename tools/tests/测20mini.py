# -*- coding: utf-8 -*-
"""只测 2.0-mini，用和 2.5-flash 相同的参数。"""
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
OUT = Path(r'D:\deepseek文件区\manju\_ark_compare')
OUT.mkdir(exist_ok=True)

IMG_LOCAL = Path(r'D:\deepseek文件区\manju\_ark_test\first_frame.png')
PROMPT = '镜头缓慢推进，雪花飘落，女子侧脸被灯光照亮'

raw = IMG_LOCAL.read_bytes()
data_uri = 'data:image/png;base64,' + base64.b64encode(raw).decode()

print("=" * 74)
print("2.0-mini 测试")
print("=" * 74)
print()

# 2.0-mini 用 text 内嵌参数
payload = {
    'model': 'doubao-seedance-2-0-mini-260615',
    'content': [
        {'type': 'text',
         'text': PROMPT + ' --ratio adaptive --duration 4 --res 720p'},
        {'type': 'image_url',
         'image_url': {'url': data_uri},
         'role': 'first_frame'},
    ],
}

req = urllib.request.Request(
    BASE + '/contents/generations/tasks',
    data=json.dumps(payload, ensure_ascii=False).encode(),
    headers={'Authorization': 'Bearer ' + KEY,
             'Content-Type': 'application/json'},
    method='POST')

try:
    with urllib.request.urlopen(req, timeout=90) as r:
        d = json.loads(r.read().decode())
    tid = d.get('id')
    print("✅ 任务提交:", tid)
except urllib.error.HTTPError as e:
    print("❌ 提交失败:", e.code, e.read().decode()[:300])
    sys.exit(1)

print()
print("等待中...")

t0 = time.time()
for i in range(60):
    time.sleep(5)
    req = urllib.request.Request(
        BASE + '/contents/generations/tasks/' + tid,
        headers={'Authorization': 'Bearer ' + KEY}, method='GET')
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            d = json.loads(r.read().decode())
    except Exception:
        continue

    st = d.get('status', '')
    print("  [%3d 秒] %s" % ((i + 1) * 5, st))

    if st == 'succeeded':
        elapsed = time.time() - t0
        url = (d.get('content') or {}).get('video_url', '')
        usage = d.get('usage') or {}
        tokens = usage.get('completion_tokens', 0)

        print()
        print("✅ 完成  耗时 %.0f 秒  tokens: %s" % (elapsed, tokens))

        with urllib.request.urlopen(url, timeout=180) as r:
            data = r.read()
        vpath = OUT / '2_0-mini.mp4'
        vpath.write_bytes(data)
        print("✅ 下载 %.1f MB → %s" % (len(data) / 1e6, vpath.name))
        print()
        print("成本估算:")
        print("  tokens %s × 46 元/百万 = ¥%.3f"
              % (tokens, tokens / 1e6 * 46))
        break
    elif st in ('failed', 'cancelled'):
        print("❌ 失败:", d.get('error', ''))
        break
