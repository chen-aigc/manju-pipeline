# -*- coding: utf-8 -*-
"""用定妆照做参考图，批量生成前 21 镜。

关键：每个镜头带上对应角色的定妆照做 image 参考，
保证人物一致。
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

CHAR_DIR = Path(
    r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\images_new')

# 定妆照
REF_WANBAI = CHAR_DIR / 'shot_04.png'       # 月白
REF_LINYUE = CHAR_DIR / 'char_linyue.png'   # 林越

# 统一风格
STYLE = ('中国水墨画风格，宣纸质感，水墨笔触明显，写意留白，'
         '低饱和浅灰调，电影感构图，竖版，'
         '不要任何文字，不要水印，不要多余人物')

# 21 镜（前 21 镜 = 雪夜疗伤）
# ref: 'W'=月白 'L'=林越 'B'=两人 'N'=无
SHOTS = [
    # ---- 院门外 ----
    ('01', 'L', '远景。大雪纷飞的夜晚，一座小院木门外，'
                '满身血污的年轻男人独自站在台阶下，'
                '衣衫破旧，肩上落满雪，低着头。'
                '门缝透出暖黄灯光。'),
    ('02', 'L', '特写。年轻男人低垂的眼睛，'
                '睫毛上沾着雪花，脸颊有干涸的血痕，'
                '神情疲惫而犹豫。'),
    ('03', 'N', '特写死物。被扫净的青石台阶上落着几片雪花，'
                '台阶边缘有一滴暗红血迹，旁边是一只沾血的靴尖。'),
    ('04', 'W', '中景。古风破屋的木门半开，'
                '少女站在门内，一手扶着门框，另一手伸向门外。'
                '米白襦裙，屋内油灯暖光照亮侧脸，门外是雪夜。'),

    # ---- 院门内 ----
    ('05', 'B', '过肩。从男人肩后看去，'
                '少女拽住他的手腕往屋里拉，她的背影在油灯下显得单薄。'),
    ('06', 'B', '中景。少女双手按着男人的肩膀让他坐在木凳上，'
                '油灯放在桌上，光线照亮他满是血污的手。'),

    # ---- 破屋屋内 ----
    ('07', 'N', '特写死物。斑驳木桌上放着一个旧铜盆，'
                '盆中温水冒着热气。盆边搭着一块粗布巾，'
                '旁边一盏点着的油灯。'),
    ('08', 'B', '中景。少女坐在男人对面，'
                '把他的右手按进铜盆温水中，低头仔细擦洗。'),
    ('09', 'W', '特写。少女正面脸部特写，抬起眼睛看向画外，'
                '眉头微蹙，嘴唇轻启。油灯暖光从侧面打在脸上。'),
    ('10', 'L', '特写。男人侧脸，视线看向画面左侧不与镜头对视，'
                '下巴绷紧，嘴唇紧抿，手微微发抖。'),
    ('11', 'W', '特写。少女低下头，嘴唇靠近男人的手背轻轻吹气，'
                '眼神带着嗔怪。'),
    ('12', 'B', '中景。少女双手握住男人发抖的手，抬头看着他，'
                '眼里满是心疼。'),
    ('13', 'L', '特写。男人看着少女低垂的头顶，喉结微动，'
                '眼神从隐忍变得柔软。'),
    ('14', 'N', '空镜。破屋的木窗半开着，窗外大雪纷飞，'
                '窗台上积着厚雪。窗棂是旧木格，'
                '窗内一侧被油灯照出暖黄边缘光。'),
    ('15', 'B', '中景。少女半跪在男人面前，右手拿着湿布，'
                '轻轻按在他左手手背上，他手上布满冻疮和刀口。'
                '油灯放在两人之间的矮凳上。'),
    ('16', 'L', '特写。男人脸部，微微别过头，嘴唇紧抿，'
                '眉头轻皱，眼神避开。油灯光从侧面映出干涸血迹。'),
    ('17', 'W', '过肩。从男人肩后看少女，她低着头，'
                '一手托着他的手，另一手拿着湿布，眼神专注而心疼。'),
    ('18', 'B', '中景。少女低下头，嘴唇凑近男人的手背轻轻吹气，'
                '双手捧着他的手。油灯火焰被吹得歪斜。'),
    ('19', 'W', '特写。少女微微抬头，眼睛看着画外，睫毛低垂，'
                '嘴唇微张，脸上带着责备和心疼。油灯光映在瞳孔里。'),
    ('20', 'N', '特写死物。男人的左手放在木盆边沿，手指微颤，'
                '手上冻疮红肿，几道刀口结着暗红的痂。'
                '湿布搭在盆边，水滴正往下落。'),
    ('21', 'B', '中景。男人坐在矮凳上低着头，下巴几乎抵到胸口，'
                '双手放在膝上，肩膀微微塌下。'
                '少女站在他身侧，一手搭在他肩上。'),
]

# 加载参考图
refs = {}
if REF_WANBAI.exists():
    refs['W'] = 'data:image/png;base64,' + base64.b64encode(
        REF_WANBAI.read_bytes()).decode()
    print("✅ 月白参考图:", REF_WANBAI.name)
if REF_LINYUE.exists():
    refs['L'] = 'data:image/png;base64,' + base64.b64encode(
        REF_LINYUE.read_bytes()).decode()
    print("✅ 林越参考图:", REF_LINYUE.name)
print()


def gen(shot_id, prompt, ref_key):
    """生成一张图。ref_key: W/L/B/N"""
    payload = {
        'model': 'doubao-seedream-5-5-261028',
        'prompt': prompt + STYLE,
        'size': '1080x1920',
        'response_format': 'url',
        'watermark': False,
    }

    # 加参考图
    if ref_key == 'W' and 'W' in refs:
        payload['image'] = refs['W']
    elif ref_key == 'L' and 'L' in refs:
        payload['image'] = refs['L']
    elif ref_key == 'B':
        # 双人镜头用月白的图（五官更清晰）或任取一张
        if 'W' in refs:
            payload['image'] = refs['W']

    req = urllib.request.Request(
        BASE + '/images/generations',
        data=json.dumps(payload, ensure_ascii=False).encode(),
        headers={'Authorization': 'Bearer ' + KEY,
                 'Content-Type': 'application/json'},
        method='POST')

    with urllib.request.urlopen(req, timeout=180) as r:
        d = json.loads(r.read().decode())
    url = d['data'][0]['url']

    with urllib.request.urlopen(url, timeout=120) as r:
        return r.read()


print("=" * 74)
print("批量生成 21 镜")
print("=" * 74)
print()

ok = 0
fail = 0
t_all = time.time()

for i, (sid, ref, prompt) in enumerate(SHOTS, 1):
    fp = OUT / ('shot_%s.png' % sid)
    ref_name = {'W': '月白', 'L': '林越', 'B': '双人', 'N': '无'}[ref]

    print("[%2d/21] 镜%s  参考=%s" % (i, sid, ref_name), end='  ')
    sys.stdout.flush()

    t0 = time.time()
    try:
        data = gen(sid, prompt, ref)
        fp.write_bytes(data)
        print("✅ %4.0f KB  %.0f 秒"
              % (len(data) / 1024, time.time() - t0))
        ok += 1
    except urllib.error.HTTPError as e:
        print("❌ HTTP %d: %s"
              % (e.code, e.read().decode()[:100]))
        fail += 1
    except Exception as e:
        print("❌ %s" % repr(e)[:80])
        fail += 1

print()
print("=" * 74)
print("完成: 成功 %d / 失败 %d   总耗时 %.0f 秒"
      % (ok, fail, time.time() - t_all))
print("=" * 74)
print()
print("输出:", OUT)

# 统计
total = sum(f.stat().st_size for f in OUT.glob('*.png'))
print("总大小: %.1f MB" % (total / 1e6))
print()
for f in sorted(OUT.glob('shot_*.png')):
    print("  %-14s %.0f KB" % (f.name, f.stat().st_size / 1024))
