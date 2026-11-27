# -*- coding: utf-8 -*-
"""穷举 Seedance 2.5 可能的模型名。"""
import json
import sys
import time
import urllib.error
import urllib.request
import uuid

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

from manju import config

KEY = getattr(config, 'ARK_API_KEY', '')
BASE = 'https://ark.cn-beijing.volces.com/api/v3'

# 一张已知能用的图（刚才出的）
IMG_URL = ('https://ark-acg-cn-beijing.tos-cn-beijing.volces.com/'
           'doubao-seedream-5-5/443b861cba7379e745f80732a9c')

# 可能的模型名（穷举）
CANDIDATES = [
    # 2.5 flash 各种写法
    'doubao-seedance-2-5-flash',
    'doubao-seedance-2.5-flash',
    'doubao-seedance-2-5-flash-251015',
    'doubao-seedance-2-5-flash-250915',
    'doubao-seedance-2-5-251015',
    'doubao-seedance-2-5',
    'doubao-seedance-2.5-flash-251015',
    'seedance-2-5-flash',
    'doubao-seedance-2-5-flash-241015',
    # 旧版本对照
    'doubao-seedance-2-0-mini-260615',
    'doubao-seedance-2-0-260615',
    'doubao-seedance-1-0-lite-i2v-250428',
    'doubao-seedance-1-0-pro-250528',
]


def try_model(m):
    """尝试提交任务，返回 (状态, 信息)。"""
    payload = {
        'model': m,
        'content': [
            {'type': 'text',
             'text': 'test --ratio 16:9 --duration 4 --res 720p'},
            {'type': 'image_url',
             'image_url': {'url': IMG_URL},
             'role': 'first_frame'},
        ],
    }
    req = urllib.request.Request(
        BASE + '/contents/generations/tasks',
        data=json.dumps(payload, ensure_ascii=False).encode('utf-8'),
        headers={
            'Authorization': 'Bearer ' + KEY,
            'Content-Type': 'application/json',
        },
        method='POST')
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            d = json.loads(r.read().decode())
            return 'OK', d.get('id', '')
    except urllib.error.HTTPError as e:
        body = e.read().decode()[:200]
        try:
            obj = json.loads(body)
            e2 = obj.get('error') or {}
            code = e2.get('code') or ''
            msg = e2.get('message') or ''
            return code or str(e.code), msg[:80]
        except Exception:
            return str(e.code), body[:80]
    except Exception as e:
        return 'ERR', repr(e)[:80]


print("=" * 74)
print("穷举 Seedance 模型名")
print("=" * 74)
print()
print("判断标准：")
print("  OK          = 模型名正确，任务已提交")
print("  ModelNotOpen = 模型存在但没开通（名字对）")
print("  NotFound     = 模型名不对")
print()

found = []
for m in CANDIDATES:
    code, msg = try_model(m)

    if code == 'OK':
        print("  ✅ %-42s  任务: %s" % (m, msg))
        found.append((m, 'OK'))
    elif 'NotOpen' in str(code) or 'NotOpen' in str(msg):
        print("  🟡 %-42s  %s（名字对，未开通）" % (m, code))
        found.append((m, 'NotOpen'))
    else:
        print("  ❌ %-42s  %s" % (m, str(code)[:30]))

print()
print("=" * 74)
if found:
    print("找到可用模型:")
    for m, s in found:
        print("  %s  (%s)" % (m, s))
else:
    print("❌ 所有名字都不对")
print("=" * 74)
