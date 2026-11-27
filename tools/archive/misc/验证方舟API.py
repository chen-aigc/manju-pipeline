# -*- coding: utf-8 -*-
"""验证火山方舟 API 是否可用（图像 + 视频）。"""
import json
import sys
import time
import urllib.error
import urllib.request

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

from manju import config

KEY = getattr(config, 'ARK_API_KEY', '')
BASE = 'https://ark.cn-beijing.volces.com/api/v3'

print("=" * 72)
print("火山方舟 API 验证")
print("=" * 72)
print()
print("API Key:", KEY[:10] + '...' + KEY[-4:] if KEY else '<空>')
print("Base:  ", BASE)
print()

if not KEY:
    print("❌ 没有 API Key")
    sys.exit(1)


def post(path, data, timeout=120):
    """POST 请求。"""
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(data, ensure_ascii=False).encode(),
        headers={
            'Authorization': 'Bearer ' + KEY,
            'Content-Type': 'application/json',
        },
        method='POST')
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode()[:500]
        try:
            return e.code, json.loads(body)
        except Exception:
            return e.code, body
    except Exception as e:
        return 0, repr(e)


def get(path, timeout=30):
    """GET 请求。"""
    req = urllib.request.Request(
        BASE + path,
        headers={'Authorization': 'Bearer ' + KEY},
        method='GET')
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:300]
    except Exception as e:
        return 0, repr(e)


# ================================================================
# 1. 图像模型测试
# ================================================================
print("=" * 72)
print("1. 图像模型（Seedream）")
print("=" * 72)
print()

image_models = [
    'doubao-seedream-5-5-261028',      # 当前配置的
    'doubao-seedream-4-0-250828',
    'doubao-seedream-3-0-t2i-250415',
]

for m in image_models:
    print("  测试: %s" % m)
    st, d = post('/images/generations', {
        'model': m,
        'prompt': '一只猫',
        'size': '1024x1024',
        'response_format': 'url',
        'watermark': False,
    }, timeout=120)

    if st == 200:
        print("    ✅ 可用")
        if isinstance(d, dict):
            items = d.get('data') or []
            if items:
                print("    URL:", (items[0].get('url') or '')[:80])
        print()
        print("  ⭐ 这个模型能用，建议用它")
        break
    else:
        err = ''
        if isinstance(d, dict):
            e = d.get('error') or {}
            err = e.get('code') or e.get('message') or json.dumps(
                d, ensure_ascii=False)[:200]
        else:
            err = str(d)[:200]
        print("    ❌ %s: %s" % (st, err))
        print()

# ================================================================
# 2. 视频模型测试
# ================================================================
print()
print("=" * 72)
print("2. 视频模型（Seedance）")
print("=" * 72)
print()

video_models = [
    'doubao-seedance-2-0-mini-260615',    # 当前配置
    'doubao-seedance-1-0-lite-i2v-250428',
]

for m in video_models:
    print("  测试: %s" % m)
    # 文生视频（不需要图片）
    st, d = post('/contents/generations/tasks', {
        'model': m,
        'content': [
            {'type': 'text',
             'text': '一只猫在草地上跑 --ratio 16:9 --duration 4 --res 720p'},
        ],
    }, timeout=60)

    if st == 200:
        tid = d.get('id', '') if isinstance(d, dict) else ''
        print("    ✅ 可用  任务 ID: %s" % tid)
        print()
        print("  ⭐ 这个模型能用，建议用它")
        break
    else:
        err = ''
        if isinstance(d, dict):
            e = d.get('error') or {}
            err = e.get('code') or e.get('message') or str(d)[:200]
        else:
            err = str(d)[:200]
        print("    ❌ %s: %s" % (st, err))
        print()

print()
print("=" * 72)
print("验证完成")
print("=" * 72)
