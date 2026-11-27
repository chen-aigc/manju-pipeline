# -*- coding: utf-8 -*-
"""21 镜全部转成视频。

参数：
    模型: doubao-seedance-2-5-flash-261115
    分辨率: 720p
    时长: 4 秒
    首帧: 对应镜头的静态图（base64）

成本：21 × 4 秒 × ¥1.00 ≈ ¥84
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
IMG_DIR = Path(
    r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\images_v2')
OUT = Path(
    r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\videos_v2')
OUT.mkdir(parents=True, exist_ok=True)

MODEL = 'doubao-seedance-2-5-flash-261115'
DURATION = 4
RESOLUTION = '720p'

# 每镜的运动描述
# 原则：动作要简单，避免复杂肢体（AI 容易动作崩坏）
MOTIONS = {
    '01': '镜头缓慢推进，雪花飘落，男人微微低头',
    '02': '镜头极缓慢推进，雪花落在他睫毛上，他眨了一下眼',
    '03': '镜头缓慢下移，一片雪花落在青石台阶上',
    '04': '她伸出手，镜头轻微推进，油灯火苗微微晃动',
    '05': '她伸手拉住他的手腕往屋内拽，镜头跟随',
    '06': '她双手按住他的肩膀，他缓缓坐下',
    '07': '热水冒出更多蒸汽，油灯火焰轻微跳动',
    '08': '她的手在水中轻轻搓洗他的手背',
    '09': '她缓缓抬起眼睛，镜头轻微推进',
    '10': '他别过头，视线避开，手指轻轻收紧',
    '11': '她低下头靠近他的手背，轻轻吹气',
    '12': '她双手包住他的手，抬头看他，镜头轻微推进',
    '13': '他看着她的头顶，喉结动了一下，眼神渐柔',
    '14': '雪花静静飘落，油灯火焰轻微晃动',
    '15': '她拿着湿布轻轻按压他的手背，动作很慢',
    '16': '他别过头，嘴唇抿紧，睫毛垂下',
    '17': '她低着头专注地擦洗，镜头轻微推进',
    '18': '她低头吹气，油灯火苗被吹得歪斜',
    '19': '她微微抬头看向画外，睫毛颤动',
    '20': '一滴水从布角落下，落进盆里',
    '21': '他肩膀塌下，她的手轻轻搭在他肩上',
}


def submit(shot_id, img_bytes, motion):
    """提交视频任务。"""
    b64 = base64.b64encode(img_bytes).decode()
    data_uri = 'data:image/png;base64,' + b64

    payload = {
        'model': MODEL,
        'content': [
            {'type': 'text', 'text': motion},
            {'type': 'image_url',
             'image_url': {'url': data_uri},
             'role': 'first_frame'},
        ],
        'ratio': 'adaptive',
        'duration': DURATION,
        'resolution': RESOLUTION,
    }

    req = urllib.request.Request(
        BASE + '/contents/generations/tasks',
        data=json.dumps(payload, ensure_ascii=False).encode(),
        headers={'Authorization': 'Bearer ' + KEY,
                 'Content-Type': 'application/json'},
        method='POST')

    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            d = json.loads(r.read().decode())
        return d.get('id'), None
    except urllib.error.HTTPError as e:
        body = e.read().decode()[:250]
        try:
            obj = json.loads(body)
            return None, obj.get('error', {}).get('message', body)
        except Exception:
            return None, body
    except Exception as e:
        return None, repr(e)[:100]


def wait(tid, timeout=300):
    """等待任务完成，返回 (status, video_url, tokens)。"""
    for _ in range(timeout // 5):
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
            url = (d.get('content') or {}).get('video_url', '')
            toks = (d.get('usage') or {}).get('completion_tokens', 0)
            return 'ok', url, toks
        elif st in ('failed', 'cancelled'):
            return 'fail', None, d.get('error', '')

    return 'timeout', None, None


print("=" * 74)
print("21 镜生成视频")
print("=" * 74)
print()
print("模型:", MODEL)
print("参数: %d 秒 / %s / 首帧图生视频" % (DURATION, RESOLUTION))
print("预计成本: 21 × %d 秒 × ¥1.00 = ¥%d"
      % (DURATION, 21 * DURATION))
print()

ok = 0
fail = 0
total_tokens = 0
t_all = time.time()

for i in range(1, 22):
    sid = '%02d' % i
    img_path = IMG_DIR / ('shot_%s.png' % sid)

    if not img_path.exists():
        print("[%2d/21] 镜%s  ❌ 图不存在" % (i, sid))
        fail += 1
        continue

    motion = MOTIONS.get(sid, '镜头缓慢推进')
    print("[%2d/21] 镜%s  提交中..." % (i, sid), end='  ')
    sys.stdout.flush()

    img_bytes = img_path.read_bytes()
    t0 = time.time()

    tid, err = submit(sid, img_bytes, motion)
    if not tid:
        print("❌ %s" % str(err)[:80])
        fail += 1
        continue

    status, url, info = wait(tid)
    elapsed = time.time() - t0

    if status == 'ok':
        with urllib.request.urlopen(url, timeout=180) as r:
            data = r.read()
        fp = OUT / ('shot_%s.mp4' % sid)
        fp.write_bytes(data)
        total_tokens += info
        print("✅ %.1f MB  %d tokens  %.0f 秒"
              % (len(data) / 1e6, info, elapsed))
        ok += 1
    elif status == 'fail':
        print("❌ 失败: %s" % str(info)[:100])
        fail += 1
    else:
        print("⏱️ 超时")
        fail += 1

    sys.stdout.flush()

print()
print("=" * 74)
print("完成: 成功 %d / 失败 %d" % (ok, fail))
print("总耗时: %.0f 秒 (%.1f 分钟)"
      % (time.time() - t_all, (time.time() - t_all) / 60))
print("总 tokens: %d" % total_tokens)
print("成本: %d × 46 / 1e6 = ¥%.2f" % (total_tokens, total_tokens / 1e6 * 46))
print("=" * 74)
print()
print("输出:", OUT)

total_mb = sum(f.stat().st_size for f in OUT.glob('*.mp4')) / 1e6
print("总大小: %.1f MB" % total_mb)
print()
for f in sorted(OUT.glob('shot_*.mp4')):
    print("  %-16s %.1f MB" % (f.name, f.stat().st_size / 1e6))
