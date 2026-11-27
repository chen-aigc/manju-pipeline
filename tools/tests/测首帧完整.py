# -*- coding: utf-8 -*-
"""完整流程：出图 → 下载 → 用本地图做首帧视频。

关键：图要先下载到本地，再上传给视频接口，
或者用完整的签名 URL。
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
OUT = Path(r'D:\deepseek文件区\manju\_ark_test')
OUT.mkdir(exist_ok=True)


def gen_image(prompt, size='1080x1920'):
    """出一张图，返回完整 URL 和本地路径。"""
    req = urllib.request.Request(
        BASE + '/images/generations',
        data=json.dumps({
            'model': 'doubao-seedream-5-5-261028',
            'prompt': prompt,
            'size': size,
            'response_format': 'url',
            'watermark': False,
        }, ensure_ascii=False).encode(),
        headers={'Authorization': 'Bearer ' + KEY,
                 'Content-Type': 'application/json'},
        method='POST')
    with urllib.request.urlopen(req, timeout=180) as r:
        d = json.loads(r.read().decode())
    url = d['data'][0]['url']

    # 下载到本地
    with urllib.request.urlopen(url, timeout=120) as r:
        data = r.read()
    local = OUT / 'first_frame.png'
    local.write_bytes(data)
    print("  ✅ 图 %.0f KB" % (len(data) / 1024))
    return url, local


def i2v_complete_url(img_url, prompt, dur=4, res='720p'):
    """用完整签名 URL 做首帧视频。"""
    payload = {
        'model': 'doubao-seedance-2-5-flash-261115',
        'content': [
            {'type': 'text', 'text': prompt},
            {'type': 'image_url',
             'image_url': {'url': img_url},
             'role': 'first_frame'},
        ],
        'ratio': 'adaptive',
        'duration': dur,
        'resolution': res,
    }
    req = urllib.request.Request(
        BASE + '/contents/generations/tasks',
        data=json.dumps(payload, ensure_ascii=False).encode(),
        headers={'Authorization': 'Bearer ' + KEY,
                 'Content-Type': 'application/json'},
        method='POST')
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            d = json.loads(r.read().decode())
        return d.get('id')
    except urllib.error.HTTPError as e:
        print("  ❌ HTTP %d: %s" % (e.code, e.read().decode()[:250]))
        return None


def i2v_base64(local_path, prompt, dur=4, res='720p'):
    """用 base64 直接传图（不依赖 URL 有效期）。"""
    raw = Path(local_path).read_bytes()
    b64 = base64.b64encode(raw).decode()
    mime = 'image/png'
    data_uri = 'data:%s;base64,%s' % (mime, b64)

    payload = {
        'model': 'doubao-seedance-2-5-flash-261115',
        'content': [
            {'type': 'text', 'text': prompt},
            {'type': 'image_url',
             'image_url': {'url': data_uri},
             'role': 'first_frame'},
        ],
        'ratio': 'adaptive',
        'duration': dur,
        'resolution': res,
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
        return d.get('id')
    except urllib.error.HTTPError as e:
        print("  ❌ HTTP %d: %s" % (e.code, e.read().decode()[:250]))
        return None


def wait(tid, timeout=240):
    for i in range(timeout // 5):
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
        if st == 'succeeded':
            return (d.get('content') or {}).get('video_url', '')
        elif st in ('failed', 'cancelled'):
            print("   失败:", d.get('error', ''))
            return None
    return None


print("=" * 72)
print("1. 出图（月白·雪夜院门）")
print("=" * 72)
img_url, local = gen_image(
    '古风武侠，十八岁少女站在雪夜院门内，米白襦裙，'
    '手扶门框，油灯暖光照亮侧脸，水墨宣纸质感，竖版，不要任何文字')
print()

print("=" * 72)
print("2. 首帧生视频（完整签名 URL）")
print("=" * 72)
tid = i2v_complete_url(
    img_url, '镜头缓慢推进，雪花飘落，女子侧脸被灯光照亮')
print("  task:", tid)

if tid:
    url = wait(tid)
    if url:
        print("  ✅ 视频完成")
        with urllib.request.urlopen(url, timeout=180) as r:
            data = r.read()
        (OUT / 'v_full_url.mp4').write_bytes(data)
        print("  ✅ 下载 %.1f MB → v_full_url.mp4" % (len(data) / 1e6))
    else:
        print("  ❌ 失败或超时")

print()
print("=" * 72)
print("3. 首帧生视频（base64 内嵌图）")
print("=" * 72)
tid2 = i2v_base64(
    local, '镜头缓慢推进，雪花飘落，女子侧脸被灯光照亮')
print("  task:", tid2)

if tid2:
    url = wait(tid2)
    if url:
        print("  ✅ 视频完成")
        with urllib.request.urlopen(url, timeout=180) as r:
            data = r.read()
        (OUT / 'v_base64.mp4').write_bytes(data)
        print("  ✅ 下载 %.1f MB → v_base64.mp4" % (len(data) / 1e6))
    else:
        print("  ❌ 失败或超时")

print()
print("=" * 72)
print("输出")
print("=" * 72)
for f in sorted(OUT.glob('*.mp4')):
    print("  %-24s %.1f MB" % (f.name, f.stat().st_size / 1e6))
