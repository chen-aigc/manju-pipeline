# -*- coding: utf-8 -*-
"""按剧本出 6 张关键图（前 21 镜选出的代表镜头）。"""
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
OUT = Path(r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\images_new')
OUT.mkdir(parents=True, exist_ok=True)

MODEL = 'doubao-seedream-5-5-261028'

# 统一风格后缀
STYLE = ('古风武侠写实，水墨质感，低饱和，电影感构图，'
         '竖版，不要任何文字，不要水印，不要多余人物')

# 6 张关键图
SHOTS = [
    {
        'id': '01',
        'name': '林越雪夜院门外',
        'prompt': (
            '远景。大雪纷飞的夜晚，一座小院木门外，'
            '一个满身血污的年轻男人站在台阶下，'
            '衣衫破旧，肩上落满雪，头发凌乱，形容憔悴。'
            '门缝里透出暖黄灯光。深蓝色夜空，雪花飘落。' + STYLE),
    },
    {
        'id': '04',
        'name': '月白开门伸手',
        'prompt': (
            '中景。古风破屋的木门半开，'
            '一位十八岁少女站在门内，左手扶着门框，'
            '右手伸向门外。米白色交领襦裙，长发披肩，'
            '屋内油灯的暖光照亮她的侧脸和半边身子，'
            '门外是雪夜。她神情关切。' + STYLE),
    },
    {
        'id': '07',
        'name': '铜盆温水',
        'prompt': (
            '特写死物。斑驳的木桌上放着一个旧铜盆，'
            '盆中温水冒着热气，水面微微晃动。'
            '盆边搭着一块粗布巾。旁边是一盏点着的油灯，'
            '昏黄的光照在铜盆上。背景是昏暗的土墙。' + STYLE),
    },
    {
        'id': '09',
        'name': '月白抬眼特写',
        'prompt': (
            '特写。十八岁少女的脸部特写，'
            '她抬起眼睛看向镜头外，眉头微蹙，嘴唇轻启，'
            '眼里带着关切和心疼。油灯的暖光从侧面打在她脸上，'
            '米白襦裙的领口，长发垂在肩侧。背景虚化是昏暗室内。'
            + STYLE),
    },
    {
        'id': '10',
        'name': '林越别过脸',
        'prompt': (
            '特写。年轻男人的脸部，他微微别过头看向画面外，'
            '下巴绷紧，嘴唇紧抿，脸上有干涸的血痕和擦伤，'
            '眼神避开。油灯光从侧面打在他脸上，'
            '映出他压抑的表情。深色破旧衣领。背景虚化。' + STYLE),
    },
    {
        'id': '14',
        'name': '木窗雪',
        'prompt': (
            '空镜。破屋的木窗半开着，窗外大雪纷飞，'
            '窗台上积着厚雪。窗棂是旧的木格，'
            '窗内一侧被油灯照出暖黄的边缘光。'
            '远处是一片漆黑的夜。安静，孤寂。' + STYLE),
    },
]


def gen(prompt, size='1080x1920'):
    req = urllib.request.Request(
        BASE + '/images/generations',
        data=json.dumps({
            'model': MODEL,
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
    return d['data'][0]['url']


print("=" * 74)
print("按剧本出 6 张关键图")
print("=" * 74)
print()
print("模型:", MODEL)
print("尺寸: 1080x1920")
print("预计成本: 6 × ¥0.20 = ¥1.20")
print()

ok = 0
fail = 0

for s in SHOTS:
    print("-" * 74)
    print("镜 %s  %s" % (s['id'], s['name']))
    print("-" * 74)

    t0 = time.time()
    try:
        url = gen(s['prompt'])
        print("  ✅ 生成成功 %.0f 秒" % (time.time() - t0))

        # 下载
        with urllib.request.urlopen(url, timeout=180) as r:
            data = r.read()

        fp = OUT / ('shot_%s.png' % s['id'])
        fp.write_bytes(data)
        print("  ✅ 保存 %s  %.0f KB" % (fp.name, len(data) / 1024))
        ok += 1

    except urllib.error.HTTPError as e:
        print("  ❌ HTTP %d: %s" % (e.code, e.read().decode()[:200]))
        fail += 1
    except Exception as e:
        print("  ❌", repr(e)[:150])
        fail += 1

    print()

print("=" * 74)
print("完成: 成功 %d / 失败 %d" % (ok, fail))
print("=" * 74)
print()
print("输出:", OUT)
for f in sorted(OUT.glob('shot_*.png')):
    print("  %-16s %.0f KB" % (f.name, f.stat().st_size / 1024))
