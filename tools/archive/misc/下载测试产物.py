# -*- coding: utf-8 -*-
"""下载刚生成的图和视频。"""
import json
import sys
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

from manju import config

KEY = getattr(config, 'ARK_API_KEY', '')
BASE = 'https://ark.cn-beijing.volces.com/api/v3'
OUT = Path(r'D:\deepseek文件区\manju\_ark_test')
OUT.mkdir(exist_ok=True)

# 刚生成的任务 id
TASK_ID = 'cgt-20261120132816-ug0wc'

print("=" * 70)
print("下载测试产物")
print("=" * 70)
print()

# 1. 查视频 URL
print("查询任务:", TASK_ID)
req = urllib.request.Request(
    BASE + '/contents/generations/tasks/' + TASK_ID,
    headers={'Authorization': 'Bearer ' + KEY}, method='GET')
with urllib.request.urlopen(req, timeout=30) as r:
    d = json.loads(r.read().decode())

video_url = (d.get('content') or {}).get('video_url', '')
print("  状态:", d.get('status'))
print("  视频 URL 长度:", len(video_url))

# 2. 下载视频
if video_url:
    print()
    print("下载视频...")
    try:
        with urllib.request.urlopen(video_url, timeout=180) as r:
            data = r.read()
        vpath = OUT / 'test_video.mp4'
        vpath.write_bytes(data)
        print("  ✅ %s  %.1f MB" % (vpath.name, len(data) / 1e6))
    except Exception as e:
        print("  ❌", e)

# 3. 重新出一张图并下载
print()
print("出一张新图...")
req2 = urllib.request.Request(
    BASE + '/images/generations',
    data=json.dumps({
        'model': 'doubao-seedream-5-5-261028',
        'prompt': ('古风武侠，十八岁少女站在雪夜院门内，'
                   '米白襦裙，手扶门框，油灯暖光照亮侧脸，'
                   '水墨宣纸质感，竖版，不要任何文字'),
        'size': '1080x1920',
        'response_format': 'url',
        'watermark': False,
    }, ensure_ascii=False).encode(),
    headers={
        'Authorization': 'Bearer ' + KEY,
        'Content-Type': 'application/json',
    },
    method='POST')

try:
    with urllib.request.urlopen(req2, timeout=180) as r:
        d2 = json.loads(r.read().decode())
    img_url = d2['data'][0]['url']
    print("  URL:", img_url[:80])

    with urllib.request.urlopen(img_url, timeout=120) as r:
        data = r.read()
    ipath = OUT / 'test_image.png'
    ipath.write_bytes(data)
    print("  ✅ %s  %.0f KB" % (ipath.name, len(data) / 1024))
except Exception as e:
    print("  ❌", e)

print()
print("=" * 70)
print("输出目录:", OUT)
print("=" * 70)
for f in sorted(OUT.iterdir()):
    print("  %-20s %.1f KB" % (f.name, f.stat().st_size / 1024))
