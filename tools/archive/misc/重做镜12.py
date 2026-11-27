# -*- coding: utf-8 -*-
"""重做镜 12（第三次）：改成"握手腕"，避免手指堆叠。"""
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

# 改：不拍"捧着"，改成"握住手腕"
PROMPTS = [
    '特写。女人的两只手握住男人的手腕。'
    '女人十指自然分开，包住男人的手腕。'
    '男人的手掌摊开朝上，手背上有冻疮和伤口。'
    '只画女人的两只手和男人的一只手腕，画面不出现其他手。'
    '背景是虚化的油灯暖光。' + STYLE,

    '特写。一只手轻轻覆在另一只手的手背上。'
    '上面是女人的手，下面是男人的手。'
    '男人的手背有伤口。'
    '画面只出现这两只手，手指数量正常。' + STYLE,

    '中景。少女半跪着，低头专注地看着男人的手。'
    '她的手在画面左下角握着他的手腕。'
    '重点表现她专注的神情。' + STYLE,
]


def gen_image(prompt):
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


print("=" * 70)
print("重做镜 12（第 3 次）")
print("=" * 70)
print()

# 先只出一张图，看手部对不对
print("先生成方案 1 的图...")
t0 = time.time()
img = gen_image(PROMPTS[0])
img_path = IMGDIR / 'shot_12_v3.png'
img_path.write_bytes(img)
print("✅ %.0f KB  %.0f 秒" % (len(img) / 1024, time.time() - t0))
print()
print("图已保存:", img_path)
print()
print("请先看图。如果手部正常，我再生成视频。")
