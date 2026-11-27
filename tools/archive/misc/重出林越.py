# -*- coding: utf-8 -*-
"""重出林越定妆照：更年轻。

问题：之前的看起来像 30 岁。
修正：明确年龄、脸型、皮肤状态。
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
OUT = Path(r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\images_v2')
OUT.mkdir(parents=True, exist_ok=True)

# 参考图：用原稿 shot_01（远景里那个少年）
REF = OUT / 'shot_01.png'
raw = REF.read_bytes()
data_uri = 'data:image/png;base64,' + base64.b64encode(raw).decode()

STYLE = ('中国水墨画风格，宣纸质感，水墨笔触明显，写意留白，'
         '低饱和浅灰调，竖版，不要任何文字，不要水印')

# 方案 1：强调少年感
PROMPT_1 = (
    '同一个年轻男子，半身像，正面略侧，站在雪夜里。'
    '【年龄】十八岁，少年感，脸庞清秀稚气未脱。'
    '【五官】剑眉，眼睛黑亮，鼻子挺直，嘴唇偏薄，'
    '脸型偏瘦但线条柔和，下巴没有胡茬，皮肤紧致光滑没有皱纹。'
    '【头发】黑色长发半束在脑后，几缕碎发垂在脸侧。'
    '【状态】脸上有一道血痕在左脸颊，神情疲惫低落，'
    '但依然年轻。'
    '【服饰】深色破旧布质长衫，衣襟有暗色血迹，肩头落雪。'
    '【背景】模糊的雪夜。' + STYLE)

# 方案 2：更明确否定"老"
PROMPT_2 = (
    '十八岁少年，半身像，站在雪夜门外。'
    '年轻，少年，脸颊线条没长开，眼神清澈，'
    '没有任何胡须，没有皱纹，没有沧桑感。'
    '左脸颊有一道浅浅的血痕。'
    '黑色长发半束，深色破旧长衫，肩上有雪。'
    '古风武侠，中国水墨画，宣纸质感，浅灰调，' + STYLE)


def gen(prompt, name):
    payload = {
        'model': 'doubao-seedream-5-5-261028',
        'prompt': prompt,
        'image': data_uri,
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

    t0 = time.time()
    with urllib.request.urlopen(req, timeout=180) as r:
        d = json.loads(r.read().decode())
    with urllib.request.urlopen(d['data'][0]['url'], timeout=120) as r:
        data = r.read()

    fp = OUT / name
    fp.write_bytes(data)
    print("  ✅ %s  %.0f KB  %.0f 秒"
          % (fp.name, len(data) / 1024, time.time() - t0))
    return fp


print("=" * 70)
print("重出林越定妆照（更年轻）")
print("=" * 70)
print()

print("方案 1：详细描述年龄和五官")
gen(PROMPT_1, 'char_linyue_v2.png')
print()

print("方案 2：简化 + 否定沧桑感")
gen(PROMPT_2, 'char_linyue_v3.png')
print()

print("两个版本都出了，对比看看哪个更年轻。")
