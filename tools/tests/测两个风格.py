# -*- coding: utf-8 -*-
"""测试新海诚风 vs 吉卜力风。

同一内容：雨天屋檐下躲雨，两人。
每个风格 2 镜，成本约 ¥16.8。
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
OUT = Path(r'D:\deepseek文件区\manju\风格测试')
OUT.mkdir(parents=True, exist_ok=True)

STYLES = {
    '新海诚': ('新海诚风格，透明感，高饱和天空，云层细节丰富，'
               '光的反射与耀斑，电影级光影，日系动画，'
               '雨滴晶莹，细腻背景，竖版构图，不要任何文字'),
    '吉卜力': ('吉卜力风格，手绘动画质感，柔和自然的色彩，'
               '温暖的光线，细腻的植物和建筑细节，'
               '宫崎骏风，质朴温柔的氛围，竖版构图，不要任何文字'),
}

SHOTS = [
    ('01_屋檐', '雨天傍晚，便利店屋檐下。一个十七岁女孩和男孩并排站着躲雨，'
                '中间隔着一点距离。女孩抱着书包，男孩一手插兜。'
                '雨从屋檐倾泻下来，远处街道被雨水打湿反光。',
     '镜头固定，雨幕持续落下，女孩的头发被风吹动'),
    ('02_偷看', '同一个屋檐下。女孩的侧脸近景，她的视线微微偏向右侧，'
                '看向身边的人。雨声很大，眉眼间有点紧张。'
                '右侧边缘能看到男孩的肩膀和校服一角。',
     '镜头极缓慢推进，她眼睛轻轻转向右侧，睫毛微颤'),
]


def gen_image(prompt):
    req = urllib.request.Request(
        BASE + '/images/generations',
        data=json.dumps({
            'model': 'doubao-seedream-5-5-261028',
            'prompt': prompt,
            'size': '1080x1920',
            'response_format': 'url',
            'watermark': False,
        }, ensure_ascii=False).encode(),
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


print("=" * 74)
print("风格对比：新海诚 vs 吉卜力")
print("=" * 74)
print()
print("内容: 雨天屋檐下躲雨，两人")
print("预计成本: 4 图 ¥0.8 + 4 视频 ¥16 = ¥16.8")
print()

for style_name, style_suffix in STYLES.items():
    print("=" * 74)
    print("风格：%s" % style_name)
    print("=" * 74)
    print()

    for shot_id, shot_desc, motion in SHOTS:
        print("  镜 %s" % shot_id)

        # 出图
        print("    [1/2] 出图...", end='  ')
        sys.stdout.flush()
        t0 = time.time()
        try:
            img = gen_image(shot_desc + style_suffix)
            ip = OUT / ('%s_%s.png' % (style_name, shot_id))
            ip.write_bytes(img)
            print("OK %.0f KB  %.0f 秒"
                  % (len(img) / 1024, time.time() - t0))
        except Exception as e:
            print("FAIL %s" % str(e)[:100])
            continue

        # 出视频
        print("    [2/2] 出视频...", end='  ')
        sys.stdout.flush()
        try:
            vid = gen_video(img, motion)
            vp = OUT / ('%s_%s.mp4' % (style_name, shot_id))
            vp.write_bytes(vid)
            print("OK %.1f MB" % (len(vid) / 1e6))
        except Exception as e:
            print("FAIL %s" % str(e)[:100])

        print()

print("=" * 74)
print("完成")
print("=" * 74)
for f in sorted(OUT.glob('*.*')):
    print("  %-24s %6.1f MB" % (f.name, f.stat().st_size / 1e6))
