# -*- coding: utf-8 -*-
"""两个风格 + 两个剧情，各 10 秒。

写实风：深夜便利店，纸条
国漫风：山巅剑气，少年

每个 3 镜 × 4 秒 = 12 秒素材，后期剪成 10 秒。
成本：6 图 ¥1.2 + 6 视频 ¥24 = ¥25.2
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
OUT = Path(r'D:\deepseek文件区\manju\风格剧情测试')
OUT.mkdir(parents=True, exist_ok=True)

# ================================================================
# 写实风：深夜便利店
# ================================================================
REAL_STYLE = (
    '电影级写实摄影，浅景深，35mm 胶片质感，'
    '自然光与人工光源混合，真实皮肤纹理，'
    '低饱和但有细节，竖版构图，不要任何文字，不要水印'
)

REAL_SHOTS = [
    ('01_柜台',
     '深夜的便利店。一个二十出头的女孩站在收银台后，'
     '低着头整理货架上的烟盒。店里灯光惨白，'
     '玻璃窗外是一片漆黑的街道，只有路灯孤零零地亮着。'
     '墙面有轻微的脏污，地板反着灯光。',
     '镜头固定，她低着头慢慢整理，偶尔抬头看一眼门口'),
    ('02_男人进门',
     '同一个便利店。一个穿深色外套的男人推门进来，'
     '低着头走向冰柜，手里拿着手机。'
     '他的脸大部分被阴影遮住，只能看到侧脸轮廓和下巴。'
     '女孩在收银台后抬头看了他一眼。',
     '镜头从收银台视角缓慢平移，男人走向冰柜'),
    ('03_纸条',
     '特写。便利店收银台上，一张便利店小票背面，'
     '用圆珠笔写着一行字：「你笑起来很好看」。'
     '旁边放着一瓶矿泉水，水珠还没干。'
     '灯光从上方打下来，纸的边缘有点卷。',
     '镜头极缓慢推进，焦点落在字迹上'),
]

# ================================================================
# 国漫风：山巅剑气
# ================================================================
GUOMAN_STYLE = (
    '中国动画电影风格，厚涂笔触，CG 渲染质感，'
    '浓郁的东方色彩，强烈光影对比，'
    '电影级构图，写意与写实结合，'
    '竖版构图，不要任何文字，不要水印'
)

GUOMAN_SHOTS = [
    ('01_山巅',
     '黎明前的山巅。一个青年剑客站在悬崖边，'
     '背对镜头，风吹动长发和衣袍。'
     '脚下是翻涌的云海，远处是连绵的山峰。'
     '冷蓝色调，天边一线微光。',
     '镜头缓慢向前推进，衣袍和头发被风持续吹动，云海缓慢流动'),
    ('02_拔剑',
     '同一个山巅。剑客拔出长剑的瞬间，'
     '剑身反射出晨光，一道凌厉的光弧。'
     '他的侧脸轮廓清晰，眼神极冷。'
     '背景是云海和远山。',
     '镜头轻微抖动后固定，剑身的光随角度变化'),
    ('03_收剑',
     '山巅。剑客已经背对镜头走远，'
     '只剩剑尖还残留一点光，落叶被风卷起。'
     '地上有刚被剑气斩断的枯枝，断口整齐。'
     '冷蓝色调，画面留白很多。',
     '镜头固定不���，风卷落叶，远处人影很小'),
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


def run_group(name, style, shots):
    """跑一组。"""
    print("=" * 74)
    print("【%s】%s" % (name, '深夜便利店 — 纸条' if name == '写实'
                       else '山巅 — 剑气'))
    print("=" * 74)
    print()

    for shot_id, desc, motion in shots:
        print("  镜 %s" % shot_id)

        print("    [1/2] 出图...", end='  ')
        sys.stdout.flush()
        t0 = time.time()
        try:
            img = gen_image(desc + style)
            ip = OUT / ('%s_%s.png' % (name, shot_id))
            ip.write_bytes(img)
            print("OK %.0f KB  %.0f 秒"
                  % (len(img) / 1024, time.time() - t0))
        except Exception as e:
            print("FAIL %s" % str(e)[:120])
            continue

        print("    [2/2] 出视频...", end='  ')
        sys.stdout.flush()
        try:
            vid = gen_video(img, motion)
            vp = OUT / ('%s_%s.mp4' % (name, shot_id))
            vp.write_bytes(vid)
            print("OK %.1f MB" % (len(vid) / 1e6))
        except urllib.error.HTTPError as e:
            body = e.read().decode()[:150]
            print("FAIL HTTP %d: %s" % (e.code, body))
        except Exception as e:
            print("FAIL %s" % str(e)[:120])
        print()


print("=" * 74)
print("写实风 + 国漫风 各 10 秒，剧情不同")
print("=" * 74)
print()
print("写实: 深夜便利店，男人留下一张纸条")
print("国漫: 山巅，少年剑客拔剑、收剑")
print("预计成本: 6 图 ¥1.2 + 6 视频 ¥24 = ¥25.2")
print()

run_group('写实', REAL_STYLE, REAL_SHOTS)
run_group('国漫', GUOMAN_STYLE, GUOMAN_SHOTS)

print("=" * 74)
print("完成")
print("=" * 74)
for f in sorted(OUT.glob('*.*')):
    print("  %-26s %6.1f MB" % (f.name, f.stat().st_size / 1e6))
