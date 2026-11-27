# -*- coding: utf-8 -*-
"""测新开通的模型：Seedream-5.5 + Seedance-2.5-flash。"""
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

print("=" * 74)
print("新模型验证")
print("=" * 74)
print()
print("API Key:", (KEY[:10] + '...' + KEY[-4:]) if KEY else '<空>')
print()


def post(path, data, timeout=180):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(data, ensure_ascii=False).encode('utf-8'),
        headers={
            'Authorization': 'Bearer ' + KEY,
            'Content-Type': 'application/json',
        },
        method='POST')
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode()[:400]
        try:
            return e.code, json.loads(body)
        except Exception:
            return e.code, body
    except Exception as e:
        return 0, repr(e)


# ================================================================
# 1. 出图：Seedream 5.5
# ================================================================
print("=" * 74)
print("1. 出图 Doubao-Seedream-5.5")
print("=" * 74)
print()

IMG_MODELS = [
    'doubao-seedream-5-5-261028',
    'doubao-seedream-5-5',
]

ok_img = None
for m in IMG_MODELS:
    print("  尝试模型: %s" % m)
    st, d = post('/images/generations', {
        'model': m,
        'prompt': '古风武侠，少年侠客站在雪夜院门外，水墨风格',
        'size': '1080x1920',
        'response_format': 'url',
        'watermark': False,
    })

    if st == 200:
        url = (d.get('data') or [{}])[0].get('url', '')
        print("    ✅ 成功")
        print("    URL:", url[:100])
        ok_img = (m, url)
        break
    else:
        err = ''
        if isinstance(d, dict):
            e = d.get('error') or {}
            err = e.get('code') or e.get('message') or str(d)[:150]
        else:
            err = str(d)[:150]
        print("    ❌ %s: %s" % (st, err))
    print()

# ================================================================
# 2. 出视频：Seedance 2.5-flash
# ================================================================
print()
print("=" * 74)
print("2. 出视频 Doubao-Seedance-2.5-flash")
print("=" * 74)
print()

VID_MODELS = [
    'doubao-seedance-2-5-flash',
    'doubao-seedance-2-5-flash-251015',
]

ok_vid = None

if ok_img:
    # 用刚出的图做图生视频
    for m in VID_MODELS:
        print("  尝试模型: %s" % m)
        st, d = post('/contents/generations/tasks', {
            'model': m,
            'content': [
                {'type': 'text',
                 'text': '镜头缓慢推进 --ratio adaptive --duration 4 --res 720p'},
                {'type': 'image_url',
                 'image_url': {'url': ok_img[1]},
                 'role': 'first_frame'},
            ],
        }, timeout=90)

        if st == 200:
            tid = d.get('id', '')
            print("    ✅ 任务已提交")
            print("    task_id:", tid)
            ok_vid = (m, tid)
            break
        else:
            err = ''
            if isinstance(d, dict):
                e = d.get('error') or {}
                err = e.get('code') or e.get('message') or str(d)[:150]
            else:
                err = str(d)[:150]
            print("    ❌ %s: %s" % (st, err))
        print()
else:
    print("  （跳过：出图没成功，没法做图生视频）")

# ================================================================
# 3. 轮询视频
# ================================================================
if ok_vid:
    print()
    print("=" * 74)
    print("3. 等待视频生成完成")
    print("=" * 74)
    print()

    model, tid = ok_vid
    for i in range(60):
        time.sleep(5)
        req = urllib.request.Request(
            '%s/contents/generations/tasks/%s' % (BASE, tid),
            headers={'Authorization': 'Bearer ' + KEY},
            method='GET')
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                d = json.loads(r.read().decode())
        except Exception as e:
            print("  查询失败:", e)
            break

        status = d.get('status', '?')
        print("  [%3d 秒] %s" % ((i + 1) * 5, status))

        if status == 'succeeded':
            content = d.get('content') or {}
            url = content.get('video_url', '')
            print()
            print("  ✅ 视频完成")
            print("     URL:", url[:120])
            break
        elif status in ('failed', 'cancelled'):
            print("  ❌ 失败:", d.get('error', ''))
            break

print()
print("=" * 74)
print("总结")
print("=" * 74)
print()
print("  出图模型:", ok_img[0] if ok_img else "❌ 失败")
print("  出视频模型:", ok_vid[0] if ok_vid else "❌ 失败")
