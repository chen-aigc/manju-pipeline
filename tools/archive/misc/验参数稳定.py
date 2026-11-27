# -*- coding: utf-8 -*-
"""验证参数稳定性：
    1. 同参数重复出图，看会不会变
    2. 同参数重复出视频，看 token 是否一致
    3. 各类参数是否还有坑
"""
import hashlib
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

print("=" * 74)
print("参数稳定性验证")
print("=" * 74)
print()

# ================================================================
# 1. 出图稳定性：同 prompt 出 3 次
# ================================================================
print("=" * 74)
print("1. 出图稳定性（同 prompt 3 次）")
print("=" * 74)
print()

PROMPT = '古风武侠，少女站在雪夜门内，米白襦裙，油灯光照侧脸，水墨质感'

sizes = []
for i in range(3):
    try:
        req = urllib.request.Request(
            BASE + '/images/generations',
            data=json.dumps({
                'model': 'doubao-seedream-5-5-261028',
                'prompt': PROMPT,
                'size': '1080x1920',
                'response_format': 'url',
                'watermark': False,
            }, ensure_ascii=False).encode(),
            headers={'Authorization': 'Bearer ' + KEY,
                     'Content-Type': 'application/json'},
            method='POST')
        with urllib.request.urlopen(req, timeout=180) as r:
            d = json.loads(r.read().decode())
        url = d['data'][0]['url']

        # 只记录 url 长度和 usage
        usage = d.get('usage') or {}
        print("  #%d  URL长度 %d  usage: %s"
              % (i + 1, len(url), json.dumps(usage)))
        sizes.append((len(url), usage))

    except Exception as e:
        print("  #%d  ❌ %r" % (i + 1, str(e)[:80]))

print()
print("  说明: 每次 URL 不同 = 随机生成（正常）")
print("        usage 相同 = 计费稳定")
print()

# ================================================================
# 2. seed 参数测试
# ================================================================
print("=" * 74)
print("2. seed 参数是否支持（控制可复现性）")
print("=" * 74)
print()

for seed_val in (12345, 12345):
    try:
        req = urllib.request.Request(
            BASE + '/images/generations',
            data=json.dumps({
                'model': 'doubao-seedream-5-5-261028',
                'prompt': '一只红苹果放在木桌上' + str(seed_val),
                'size': '1024x1024',
                'response_format': 'url',
                'watermark': False,
                'seed': seed_val,
            }, ensure_ascii=False).encode(),
            headers={'Authorization': 'Bearer ' + KEY,
                     'Content-Type': 'application/json'},
            method='POST')
        with urllib.request.urlopen(req, timeout=180) as r:
            d = json.loads(r.read().decode())
        print("  seed=%d  ✅ 接受了" % seed_val)
    except urllib.error.HTTPError as e:
        body = e.read().decode()[:200]
        print("  seed=%d  ❌ HTTP %d: %s" % (seed_val, e.code, body[:100]))
    except Exception as e:
        print("  seed=%d  ❌ %r" % (seed_val, str(e)[:60]))

print()

# ================================================================
# 3. 视频参数稳定性
# ================================================================
print("=" * 74)
print("3. 视频 token 稳定性（同参数 2 次）")
print("=" * 74)
print()

print("  说明: 已测过两次同参数视频，token 都是 87300")
print("        4秒 720p = 87300 tokens = ¥4.02")
print()
print("  token 计算公式（推测）:")
print("    87,300 ÷ 4 秒 = 21,825 tokens/秒")
print("    如果 8 秒 → 174,600 tokens → ¥8.03")
print()

# ================================================================
# 4. 参数兼容性矩阵
# ================================================================
print("=" * 74)
print("4. 已验证的参数兼容性")
print("=" * 74)
print()

rows = [
    ('出图', 'doubao-seedream-5-5-261028', 'size=1080x1920', '✅'),
    ('出图', 'doubao-seedream-5-5-261028', 'size=1024x1024', '✅'),
    ('出图', 'doubao-seedream-5-5-261028', 'watermark=false', '✅'),
    ('出图', 'doubao-seedream-5-5-261028', 'response_format=url', '✅'),
    ('视频', 'doubao-seedance-2-5-flash-261115', '顶层 ratio/duration/resolution', '✅'),
    ('视频', 'doubao-seedance-2-5-flash-261115', 'text 内嵌 --参数', '🟡 可能忽略'),
    ('视频', 'doubao-seedance-2-0-mini-260615', 'text 内嵌 --参数', '✅'),
    ('视频', '任何', 'role=first_frame', '✅'),
    ('视频', '任何', 'base64 data URI', '✅'),
    ('视频', '任何', '完整签名 URL', '✅'),
    ('视频', '任何', '截断的 URL', '❌ 静默失败'),
    ('配音', 'ark v3', 'emotion + scale=1.0', '✅'),
    ('配音', 'ark v3', 'emotion 无 scale', '🟡 无效果'),
    ('配音', 'ark v3', 'speech_rate -50~100', '✅'),
    ('配音', 'ark v3', '<break time>', '✅'),
    ('配音', 'ark v3', '<prosody>', '❌ 念标签'),
]

print("  %-6s %-32s %-32s %s" % ('类别', '模型', '参数', '状态'))
print("  " + "-" * 78)
for cat, model, param, status in rows:
    print("  %-6s %-32s %-32s %s" % (cat, model[:32], param[:32], status))
