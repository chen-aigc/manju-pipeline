# -*- coding: utf-8 -*-
"""验证 seed 是否真能复现同一张图。"""
import hashlib
import json
import sys
import urllib.request

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

from manju import config

KEY = getattr(config, 'ARK_API_KEY', '')
BASE = 'https://ark.cn-beijing.volces.com/api/v3'
PROMPT = '一只红苹果放在木桌上'
SEED = 12345


def gen(seed):
    req = urllib.request.Request(
        BASE + '/images/generations',
        data=json.dumps({
            'model': 'doubao-seedream-5-5-261028',
            'prompt': PROMPT,
            'size': '1024x1024',
            'response_format': 'url',
            'watermark': False,
            'seed': seed,
        }, ensure_ascii=False).encode(),
        headers={'Authorization': 'Bearer ' + KEY,
                 'Content-Type': 'application/json'},
        method='POST')
    with urllib.request.urlopen(req, timeout=180) as r:
        d = json.loads(r.read().decode())
    url = d['data'][0]['url']

    with urllib.request.urlopen(url, timeout=120) as r:
        data = r.read()

    return hashlib.md5(data).hexdigest(), len(data)


print("=" * 70)
print("seed 可复现性测试")
print("=" * 70)
print()
print("prompt:", PROMPT)
print()

print("同 seed=%d，出 2 次:" % SEED)
h1, s1 = gen(SEED)
h2, s2 = gen(SEED)
print("  #1  md5=%s  %d B" % (h1[:16], s1))
print("  #2  md5=%s  %d B" % (h2[:16], s2))
print("  相同？", "✅ 是（seed 可复现）" if h1 == h2 else "❌ 否（seed 没用）")
print()

print("不同 seed，各出 1 次:")
h3, s3 = gen(111)
h4, s4 = gen(222)
print("  seed=111  md5=%s  %d B" % (h3[:16], s3))
print("  seed=222  md5=%s  %d B" % (h4[:16], s4))
print("  和 seed=%d 比:" % SEED)
print("    seed=111 相同？", "是" if h3 == h1 else "否")
print("    seed=222 相同？", "是" if h4 == h1 else "否")
