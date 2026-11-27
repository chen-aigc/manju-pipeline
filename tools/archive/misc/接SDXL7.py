# -*- coding: utf-8 -*-
"""SDXL 提示词 4 项修正：
   ① 雪只在室外出现（室内不写 snow，避免被画成白羽毛）
   ② 室内远景加 small humble room / low ceiling（避免变成大厅）
   ③ 道具加位置限定（避免油灯挡脸）
   ④ 双人加 both adults, same height（避免一大一小）
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\image_gen.py'
t = io.open(P, encoding='utf-8').read()
o = t
log = []


def rep(old, new, tag):
    global t
    if old not in t:
        log.append('SKIP  %s' % tag)
        return
    t = t.replace(old, new, 1)
    log.append('OK    %s' % tag)


# ---------- ① 光照函数：雪只在室外 ----------
rep('''def _light_sdxl(text):
    if any(k in text for k in ("雪", "snow")):
        return "falling snow, cold night air"
    if any(k in text for k in ("夜", "night", "月")):
        return "night, cold moonlight"
    if any(k in text for k in ("灯", "烛", "lamp", "candle")):
        return "warm lamplight, soft glow"
    return "soft warm light"''',
'''def _light_sdxl(text, outdoor=False):
    """光照描述。

    ⚠️ 雪只在室外写：室内写 snow，SDXL 会画成满屏白羽毛。
    """
    if outdoor and any(k in text for k in ("雪", "snow")):
        return "falling snow, cold blue night air"
    if any(k in text for k in ("夜", "night", "月")):
        return "night, cold moonlight"
    if any(k in text for k in ("灯", "烛", "lamp", "candle")):
        return "warm lamplight, soft glow"
    return "soft warm light"''',
    '① _light_sdxl 加 outdoor 参数')

# ---------- ② 场景：室内远景加"小房间/低顶" ----------
rep('''def _scene_sdxl(scene):
    for k, v in SCENE_SDXL:
        if k in scene:
            return v
    return ""''',
'''def _scene_sdxl(scene, wide=False):
    """场景锚点。

    ⚠️ 室内 + wide shot 很容易被画成欧式高大厅堂，
       所以室内远景要显式写 small humble room / low ceiling。
    """
    for k, v in SCENE_SDXL:
        if k in scene:
            indoor = not any(x in scene for x in ("院", "街", "林", "山", "外"))
            if wide and indoor:
                return v + ", small humble room, low ceiling, cramped space"
            return v
    return ""''',
    '② _scene_sdxl 加 wide 参数')

# ---------- ③ 道具位置 + ④ 双人体型 ----------
rep('''    # ② 人物
    if len(chars) == 1:
        body.append(CHAR_SDXL[chars[0]])
    elif len(chars) >= 2:
        body.append("%s on the left, %s on the right"
                    % (CHAR_SDXL[chars[0]], CHAR_SDXL[chars[1]]))''',
'''    # ② 人物
    if len(chars) == 1:
        body.append(CHAR_SDXL[chars[0]])
    elif len(chars) >= 2:
        body.append("%s on the left, %s on the right, both adults, same height"
                    % (CHAR_SDXL[chars[0]], CHAR_SDXL[chars[1]]))''',
    '④ 双人加 both adults / same height')

rep('''    if ps:
        body.append(", ".join(ps))''',
'''    if ps:
        # 近景/中景里道具容易挡脸，加位置限定
        if st in ("近景", "特写"):
            body.append(", ".join(ps) + " in the background, not covering the face")
        else:
            body.append(", ".join(ps))''',
    '③ 近景道具限定到背景')

# ---------- 调用处传入参数 ----------
rep('''    # ① 场景
    sc = _scene_sdxl(scene)''',
'''    # ① 场景（远景要额外收紧室内空间）
    sc = _scene_sdxl(scene, wide=(st == "远景"))''',
    '② 调用处传 wide')

rep('''    raw = " ".join(str(shot.get(k) or "") for k in
                   ("image_prompt", "narration", "action_en", "scene"))
    body.append(_light_sdxl(raw))''',
'''    raw = " ".join(str(shot.get(k) or "") for k in
                   ("image_prompt", "narration", "action_en", "scene"))
    outdoor = any(x in scene for x in ("院门", "街", "林", "山", "外"))
    body.append(_light_sdxl(raw, outdoor=outdoor))''',
    '① 调用处传 outdoor')

if t != o:
    io.open(P, 'w', encoding='utf-8').write(t)
    print('已写入 %d -> %d' % (len(o), len(t)))
print()
for l in log:
    print(' ', l)

# 验证
sys.path.insert(0, r'D:\deepseek文件区\manju\src')
for m in ('manju.config', 'manju.image_gen'):
    sys.modules.pop(m, None)
import json
import manju.config as c
import manju.image_gen as ig

j = json.load(open(r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\script_优化版2.json', encoding='utf-8'))
shots = {s['index']: s for s in j['shots']}
print()
print('IMAGE_MODEL =', c.IMAGE_MODEL)
for i in (6, 40, 35, 14):
    s = shots[i]
    pos, _ = ig.build_prompts(s)
    print()
    print('#%d %s %s (%d 词)' % (i, s['scene'], s['shot_type'], len(pos.split())))
    print('  ', pos)
