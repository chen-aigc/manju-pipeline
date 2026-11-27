# -*- coding: utf-8 -*-
"""重做写实镜 02：改成真正的深夜。

修正：prompt 里明确写"深夜、窗外漆黑"。
用镜 01 做参考图保持场景一致。
"""
import base64
import json
import shutil
import sys
import time
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

from manju import config

KEY = getattr(config, 'ARK_API_KEY', '')
BASE = 'https://ark.cn-beijing.volces.com/api/v3'
SRC = Path(r'D:\deepseek文件区\manju\风格剧情测试')

# 用镜 01 做参考，保证店里布局和光线一致
REF = SRC / '写实_01_柜台.png'

PROMPT = (
    '深夜凌晨的便利店，和参考图同一个店。'
    '一个二十出头的男人穿深色外套推门进来，低着头看手机，'
    '正走向画面右侧的冰柜。'
    '【光线】店内是惨白的日光灯，天花板灯管反光；'
    '玻璃门外是彻底的漆黑，只有远处路灯一点微光，'
    '看不到任何白天的景物、天空或人。'
    '【改动的部分】画面里出现这个男人，女孩在收银台后抬头看他。'
    '【不变的部分】店面布局、货架、吊灯、地板、墙面都和参考图一致。'
    '电影级写实摄影，浅景深，真实斑驳质感，竖版构图，'
    '不要任何文字，不要水印'
)

MOTION = '镜头从收银台视角缓慢平移，男人推门进来走向冰柜，'
'她抬头看了他一眼'


def gen_image(prompt, ref_path):
    payload = {
        'model': 'doubao-seedream-5-5-261028',
        'prompt': prompt,
        'size': '1080x1920',
        'response_format': 'url',
        'watermark': False,
    }
    if ref_path and Path(ref_path).exists():
        payload['image'] = ('data:image/png;base64,'
                            + base64.b64encode(Path(ref_path).read_bytes()).decode())

    req = urllib.request.Request(
        BASE + '/images/generations',
        data=json.dumps(payload, ensure_ascii=False).encode(),
        headers={'Authorization': 'Bearer ' + KEY,
                 'Content-Type': 'application/json'},
        method='POST')
    with urllib.request.urlopen(req, timeout=180) as r:
        d = json.loads(r.read().decode())
    with urllib.request.urlopen(d['data'][0]['url'], timeout=120) as r:
        return r.read()


def gen_video(img, motion):
    data_uri = 'data:image/png;base64,' + base64.b64encode(img).decode()
    payload = {
        'model': 'doubao-seedance-2-5-flash-261115',
        'content': [
            {'type': 'text', 'text': motion},
            {'type': 'image_url',
             'image_url': {'url': data_uri},
             'role': 'first_frame'},
        ],
        'ratio': 'adaptive',
        'duration': 4,
        'resolution': '720p',
    }
    req = urllib.request.Request(
        BASE + '/contents/generations/tasks',
        data=json.dumps(payload, ensure_ascii=False).encode(),
        headers={'Authorization': 'Bearer ' + KEY,
                 'Content-Type': 'application/json'},
        method='POST')
    with urllib.request.urlopen(req, timeout=120) as r:
        d = json.loads(r.read().decode())
    tid = d.get('id')

    for _ in range(80):
        time.sleep(5)
        r2 = urllib.request.Request(
            BASE + '/contents/generations/tasks/' + tid,
            headers={'Authorization': 'Bearer ' + KEY}, method='GET')
        with urllib.request.urlopen(r2, timeout=30) as r3:
            d2 = json.loads(r3.read().decode())
        st = d2.get('status')
        if st == 'succeeded':
            url = (d2.get('content') or {}).get('video_url', '')
            with urllib.request.urlopen(url, timeout=180) as r4:
                return r4.read()
        elif st in ('failed', 'cancelled'):
            raise RuntimeError(str(d2.get('error', ''))[:120])
    raise TimeoutError('超时')


print("=" * 70)
print("重做写实 镜02（改成深夜）")
print("=" * 70)
print()
print("参考图:", REF.name)
print("成本: 1 图 ¥0.20 + 1 视频 ¥4.02 ≈ ¥4.22")
print()

# 备份旧的
old_img = SRC / '写实_02_男人进门.png'
old_vid = SRC / '写实_02_男人进门.mp4'
if old_img.exists():
    shutil.copy2(old_img, SRC / '_写实_02_白天版.png')
if old_vid.exists():
    shutil.copy2(old_vid, SRC / '_写实_02_白天版.mp4')
print("旧版已备份为 _写实_02_白天版.*")
print()

# 出图
print("[1/2] 出图...", end='  ')
sys.stdout.flush()
t0 = time.time()
img = gen_image(PROMPT, REF)
new_img = SRC / '写实_02_男人进门.png'
new_img.write_bytes(img)
print("OK %.0f KB  %.0f 秒" % (len(img) / 1024, time.time() - t0))
print()

# 出视频
print("[2/2] 出视频...", end='  ')
sys.stdout.flush()
t0 = time.time()
vid = gen_video(img, MOTION)
new_vid = SRC / '写实_02_男人进门.mp4'
new_vid.write_bytes(vid)
print("OK %.1f MB  %.0f 秒" % (len(vid) / 1e6, time.time() - t0))
print()

print("=" * 70)
print("完成")
print("=" * 70)
print("新图:", new_img)
print("新视频:", new_vid)
