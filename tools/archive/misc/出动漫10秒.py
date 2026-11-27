# -*- coding: utf-8 -*-
"""10 秒动漫风情感短片：现代日常。

3 个镜头，日系动漫风，不加对白。
"""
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
OUT = Path(r'D:\deepseek文件区\manju\动漫测试')
OUT.mkdir(parents=True, exist_ok=True)

# 动漫风格后缀
STYLE = ('日系动画风格，赛璐璐上色，明亮清新的色调，'
         '柔和的光源，精细的线条，电影感构图，浅景深，'
         '竖版构图，不要任何文字，不要水印')

SHOTS = [
    {
        'id': '01',
        'name': '她走出来',
        'prompt': (
            '傍晚，便利店门口。一个十七岁的女孩从店里走出来，'
            '校服外套松松垮垮，低着头看手里拿着的三明治。'
            '夕阳把她的头发染成暖橙色，地砖上有落日的斜光。' + STYLE),
        'motion': '镜头缓慢追随她走动，她低着头，风吹动头发',
    },
    {
        'id': '02',
        'name': '她抬眼',
        'prompt': (
            '傍晚的街道。同一个女孩，正面近景，'
            '她抬起眼睛看向镜头外，瞳孔里有夕阳的反光，'
            '嘴角微微抿着，像是惊讶又不知道该说什么。' + STYLE),
        'motion': '镜头极缓慢推进，她缓缓抬起眼睛，睫毛轻颤',
    },
    {
        'id': '03',
        'name': '捏皱的三明治',
        'prompt': (
            '特写。女孩的双手攥着一个便利店三明治，'
            '包装袋已经被捏得有些皱了，手指用力到泛白。'
            '暖色逆光，背景是虚化的便利店灯箱。' + STYLE),
        'motion': '镜头极缓慢推进，手指轻轻收紧，包装袋褶皱加深',
    },
]


def gen_image(prompt):
    """出图，返回 bytes。"""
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


def gen_video(img_bytes, motion, duration):
    """图生视频。

    注意：duration 必须是整数且通常为 4 的倍数。
    """
    import base64
    data_uri = 'data:image/png;base64,' + base64.b64encode(
        img_bytes).decode()

    payload = {
        'model': 'doubao-seedance-2-5-flash-261115',
        'content': [
            {'type': 'text', 'text': motion},
            {'type': 'image_url',
             'image_url': {'url': data_uri},
             'role': 'first_frame'},
        ],
        'ratio': 'adaptive',
        'duration': duration,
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

    t0 = time.time()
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
                return r4.read(), time.time() - t0
        elif st in ('failed', 'cancelled'):
            raise RuntimeError(str(d2.get('error', ''))[:150])
    raise TimeoutError('超时')


print("=" * 74)
print("10 秒动漫风情感短片")
print("=" * 74)
print()
print("风格: 日系动画 / 赛璐璐")
print("内容: 现代日常，便利店门口，两人相遇")
print("预计成本: 3 图 ¥0.6 + 视频 ¥10 = ¥10.6")
print()

for s in SHOTS:
    print("-" * 74)
    print("镜 %s  %s" % (s['id'], s['name']))
    print("-" * 74)

    # 出图
    print("  [1/2] 出图...", end='  ')
    sys.stdout.flush()
    t0 = time.time()
    try:
        img = gen_image(s['prompt'])
        fp = OUT / ('shot_%s.png' % s['id'])
        fp.write_bytes(img)
        print("OK %.0f KB  %.0f 秒" % (len(img) / 1024, time.time() - t0))
    except urllib.error.HTTPError as e:
        print("FAIL HTTP %d: %s" % (e.code, e.read().decode()[:150]))
        continue
    except Exception as e:
        print("FAIL %r" % str(e)[:100])
        continue

    # 出视频（固定 4 秒，后期剪到 3-3.5 秒）
    print("  [2/2] 出视频（4 秒）...", end='  ')
    sys.stdout.flush()
    try:
        vid, dt = gen_video(img, s['motion'], 4)
        vp = OUT / ('shot_%s.mp4' % s['id'])
        vp.write_bytes(vid)
        print("OK %.1f MB  %.0f 秒" % (len(vid) / 1e6, dt))
    except urllib.error.HTTPError as e:
        body = e.read().decode()[:200]
        print("FAIL HTTP %d: %s" % (e.code, body))
        # 换保守 prompt 重试
        print("       重试...", end='  ')
        sys.stdout.flush()
        try:
            vid, dt = gen_video(
                img, '镜头极缓慢推进，画面有细微光影变化', 4)
            vp = OUT / ('shot_%s.mp4' % s['id'])
            vp.write_bytes(vid)
            print("OK %.1f MB  %.0f 秒" % (len(vid) / 1e6, dt))
        except Exception as e2:
            print("FAIL %s" % str(e2)[:100])
    except Exception as e:
        print("FAIL %r" % str(e)[:100])

    print()

print("=" * 74)
print("完成")
print("=" * 74)
for f in sorted(OUT.glob('*')):
    print("  %-16s %.1f MB" % (f.name, f.stat().st_size / 1e6))
