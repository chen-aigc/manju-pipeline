# -*- coding: utf-8 -*-
"""国漫风 10 秒，用新管线验证一致性。

关键验证点：
    1. 三镜里的剑客服装完全一致（上次是三套不同衣服）
    2. 场景色调统一（上次 02 突然暖金）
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

from manju import config                   # noqa: E402
from manju.core.characters import CharacterBook  # noqa: E402
from manju.core.scene_style import build_scene_clause  # noqa: E402
from manju.plugins.image.doubao import DoubaoImage     # noqa: E402

KEY = getattr(config, 'ARK_API_KEY', '')
BASE = 'https://ark.cn-beijing.volces.com/api/v3'
OUT = Path(r'D:\deepseek文件区\manju\国漫_新管线')
OUT.mkdir(parents=True, exist_ok=True)

# 国漫风格
GUOMAN_STYLE = (
    '中国动画电影风格，厚涂笔触，CG 渲染质感，'
    '浓郁的东方色彩，强烈光影对比，电影级构图，'
    '书意与写实结合，竖版构图，不要任何文字，不要水印'
)

# 场景色调统一：整段都是黎明冷蓝
SCENE = {
    'palette': '冷蓝调，天边一线暖金光',
    'light': '黎明逆光，人物边缘有轮廓光',
    'weather': '云海翻涌，山风强劲',
    'mood': '孤傲、决绝',
}

# 角色定妆
ROLE = {
    'name': '青年剑客',
    'age': '十八到二十岁',
    'hair': '黑色长发高高束起，几缕碎发被风吹散',
    'face': '剑眉，狭长眼睛，眼神冷峻，无胡须，脸型清瘦',
    'outfit': '深红大披风，内着白色交领长衫，深色腰带，黑色长裤',
    'outfit_color': '深红 + 白 + 黑',
    'build': '身形挺拔修长',
    'weapon': '一柄窄身长剑',
}

# 剧本结构（带场景色调）
SCRIPT = {
    'scenes': {'山巅': SCENE},
    'character_profiles': {'青年剑客': ROLE},
    'shots': [
        {
            'index': 1,
            'scene': '山巅',
            'shot_type': '远景',
            'characters': ['青年剑客'],
            'image_prompt': (
                '黎明前的山巅悬崖边。青年剑客背对镜头站定，'
                '深红披风被强劲山风高高扬起，长发飞舞。'
                '脚下是翻涌的云海，远处连绵山峰隐在雾中,'
                '天边有一线暖金光正在升起。'),
            'motion': '镜头缓慢向前推进，披风和长发持续被风吹动，云海缓慢流动',
        },
        {
            'index': 2,
            'scene': '山巅',
            'shot_type': '中景',
            'characters': ['青年剑客'],
            'image_prompt': (
                '同一个山巅。青年剑客侧身，右手握住剑柄即将拔出，'
                '深红披风在身后飞扬。剑身反射黎明微光。'
                '他的侧脸轮廓清晰，眼神极冷。背景是云海与远山。'),
            'motion': '镜头轻微推进，剑身反光随角度变化，披风持续飘动',
        },
        {
            'index': 3,
            'scene': '山巅',
            'shot_type': '远景',
            'characters': ['青年剑客'],
            'image_prompt': (
                '同一个山巅。青年剑客已收剑转身走远，'
                '只留一个背影和扬起的深红披风。'
                '地上有被剑气斩断的枯枝，断口整齐。'
                '落叶被风卷起。画面大片留白。'),
            'motion': '镜头固定不动，风卷落叶飘过，远处背影很小',
        },
    ],
}


def gen_video(img_bytes, motion):
    """图生视频。"""
    data_uri = 'data:image/png;base64,' + base64.b64encode(img_bytes).decode()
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
    raise TimeoutError('视频生成超时')


print("=" * 72)
print("国漫风 10 秒 · 新管线验证")
print("=" * 72)
print()
print("验证目标：三镜服装一致 + 场景色调统一")
print("预计成本：3 图 ¥0.6 + 3 视频 ¥12 = ¥12.6")
print()

# ================================================================
# 1. 定妆照
# ================================================================
ip = DoubaoImage()
ip.config.update({'size': '1080x1920', 'max_retry': 1, 'shot_index': 0})

chars_dir = OUT / 'characters'
chars_dir.mkdir(exist_ok=True)

book = CharacterBook(OUT, ip, GUOMAN_STYLE)

print("[1] 定妆照")
print()
ip.config['out_path'] = str(chars_dir / '青年剑客.png')
t0 = time.time()
p = book.ensure('青年剑客',
                CharacterBook._desc_of(ROLE) if hasattr(CharacterBook, '_desc_of')
                else '，'.join(str(v) for v in ROLE.values()))
if p:
    print("  ✅ %.0f KB  %.0f 秒" % (p.stat().st_size / 1024, time.time() - t0))
else:
    print("  ❌ %s" % book.failed.get('青年剑客', '?'))
    sys.exit(1)
print()

# ================================================================
# 2. 出图
# ================================================================
print("[2] 出图（每镜带定妆照 + 场景色调）")
print()

for shot in SCRIPT['shots']:
    idx = shot['index']

    pos = shot['image_prompt']
    if GUOMAN_STYLE not in pos:
        pos = "%s，%s" % (pos.rstrip("，,。. "), GUOMAN_STYLE)

    clause = build_scene_clause(SCRIPT, shot)
    if clause:
        pos = "%s，%s" % (pos.rstrip("，,。. "), clause)

    refs = []
    for rname in shot['characters']:
        rp = book.get(rname)
        if rp:
            refs.append(rp)

    out_p = OUT / ('shot_%02d.png' % idx)
    ip.config.update({'out_path': str(out_p), 'shot_index': idx,
                      'use_ref': bool(refs)})

    print("  镜 %02d %s" % (idx, shot['shot_type']))
    print("    参考图: %d 张" % len(refs))
    print("    色调: %s" % (clause or '-'))

    t0 = time.time()
    try:
        ip.generate(pos, '', -1, '1080x1920',
                    ref_image=(refs if refs else None))
        print("    ✅ %.0f KB  %.0f 秒" % (out_p.stat().st_size / 1024,
                                          time.time() - t0))
    except Exception as exc:  # noqa: BLE001
        print("    ❌ %s" % str(exc)[:150])
    print()

# ================================================================
# 3. 出视频
# ================================================================
print("[3] 出视频")
print()

for shot in SCRIPT['shots']:
    idx = shot['index']
    img_p = OUT / ('shot_%02d.png' % idx)
    if not img_p.exists():
        print("  镜 %02d 无图，跳过" % idx)
        continue

    print("  镜 %02d ..." % idx, end='  ')
    sys.stdout.flush()
    t0 = time.time()
    try:
        vid = gen_video(img_p.read_bytes(), shot['motion'])
        vp = OUT / ('shot_%02d.mp4' % idx)
        vp.write_bytes(vid)
        print("✅ %.1f MB  %.0f 秒" % (len(vid) / 1e6, time.time() - t0))
    except Exception as exc:  # noqa: BLE001
        print("❌ %s" % str(exc)[:120])

print()
print("=" * 72)
print("完成")
print("=" * 72)
total = 0
for f in sorted(OUT.rglob('*.*')):
    if f.suffix in ('.png', '.mp4'):
        print("  %-30s %6.1f MB" % (str(f.relative_to(OUT)),
                                    f.stat().st_size / 1e6))
        total += f.stat().st_size
print()
print("总计 %.1f MB" % (total / 1e6))
