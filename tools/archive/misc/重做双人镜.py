# -*- coding: utf-8 -*-
"""重做双人手部镜头：改 prompt 避免多手。

策略：
    1. 强调"只有两只手"、"没有其他手"
    2. 用构图切掉多余的肢体（手部特写、局部）
    3. 简化动作描述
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
IMGDIR = Path(
    r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\images_v2')
VIDDIR = Path(
    r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\videos_v2')

STYLE = ('中国水墨画风格，宣纸质感，水墨笔触明显，写意留白，'
         '低饱和浅灰调，竖版，不要任何文字，不要水印')

# 重做方案：改成局部特写，避免双人全身
REDO = [
    {
        'id': '08',
        'name': '洗伤口（改：手部特写）',
        # 只拍手和铜盆，不拍人脸，避免多手
        'prompt': (
            '特写。一只女人的手和一只男人的手。'
            '女人的手轻轻托着男人的手背，两只手握在一起，'
            '停在铜盆的水面上方。男人手背上有冻疮和伤口。'
            '画面里只有这两只手，没有其他手，没有其他人。'
            '铜盆边缘占画面下半部分，水面有波纹。'
            '油灯暖光从侧面照来。' + STYLE),
    },
    {
        'id': '12',
        'name': '她握他的手（改：她的手部特写）',
        'prompt': (
            '特写。一双女人的手，双手合拢，'
            '掌心向上捧着一只男人的手。'
            '男人的手背上有冻疮和刀口。'
            '画面里只有这两只手，没有其他手。'
            '背景是虚化的油灯暖光。' + STYLE),
    },
    {
        'id': '18',
        'name': '吹气（改：侧面半身）',
        'prompt': (
            '中景。少女的侧脸半身像，她双手捧着男人的一只手，'
            '低头靠近手背轻轻吹气。男人的手臂只露出小臂。'
            '画面里女孩有两只手，男人有一只手的部分。'
            '没有其他手。'
            '她身后是油灯，火苗被吹得歪斜。' + STYLE),
    },
]


def gen_image(prompt):
    """生成一张图，返回 bytes。"""
    payload = {
        'model': 'doubao-seedream-5-5-261028',
        'prompt': prompt,
        'size': '1080x1920',
        'response_format': 'url',
        'watermark': False,
    }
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


def gen_video(img_bytes, motion):
    """图生视频，返回 bytes。"""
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
            raise RuntimeError(str(d2.get('error', ''))[:150])
    raise TimeoutError('超时')


MOTIONS = {
    '08': '水面泛起细小波纹，两只手微微上下移动',
    '12': '两只手轻轻合拢，镜头极缓慢推进',
    '18': '她轻轻吹气，火苗被吹歪又立起来',
}

print("=" * 74)
print("重做 3 个双人镜头")
print("=" * 74)
print()
print("策略：改成局部特写，避免双人全身多手问题")
print("成本: 3 张图 ¥0.6 + 3 段视频 ¥12 = ¥12.6")
print()

for item in REDO:
    sid = item['id']
    print("-" * 74)
    print("镜 %s  %s" % (sid, item['name']))
    print("-" * 74)

    # 1. 出图
    print("  [1/2] 出图...", end='  ')
    sys.stdout.flush()
    t0 = time.time()
    try:
        img = gen_image(item['prompt'])
        img_path = IMGDIR / ('shot_%s_v2.png' % sid)
        img_path.write_bytes(img)
        print("✅ %.0f KB  %.0f 秒"
              % (len(img) / 1024, time.time() - t0))
    except urllib.error.HTTPError as e:
        print("❌ HTTP %d: %s"
              % (e.code, e.read().decode()[:100]))
        continue
    except Exception as e:
        print("❌", repr(e)[:100])
        continue

    # 2. 出视频
    print("  [2/2] 出视频...", end='  ')
    sys.stdout.flush()
    t0 = time.time()
    for attempt, motion in enumerate(
            [MOTIONS[sid],
             '机位固定不动，画面上有细微的光影变化'],
            1):
        try:
            vid = gen_video(img, motion)
            vid_path = VIDDIR / ('shot_%s.mp4' % sid)
            vid_path.write_bytes(vid)
            print("✅ %.1f MB  %.0f 秒"
                  % (len(vid) / 1e6, time.time() - t0))
            break
        except urllib.error.HTTPError as e:
            body = e.read().decode()[:120]
            print("❌ HTTP %d: %s" % (e.code, body))
            if attempt == 1:
                print("       重试（换保守 prompt）...", end='  ')
                sys.stdout.flush()
        except Exception as e:
            print("❌", repr(e)[:100])
            break

    print()
