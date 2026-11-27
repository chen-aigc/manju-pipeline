# -*- coding: utf-8 -*-
"""
给 image_gen.py 加 build_prompts_sdxl()：SDXL 专用精简模板

为什么不复用 SD1.5 的 build_prompts：
  · SD1.5 靠 (xxx:1.3) 权重堆叠 + 结构化前缀（visible:/motion:/depth layers:）
  · SDXL 是自然语言模型，权重堆叠反而干扰，结构前缀会被理解成"平面图层"
  · 实测：复用 → 人数失控、画成鸟居、色彩跑偏；手写简洁 prompt → 质量很好
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\image_gen.py'
t = io.open(P, encoding='utf-8').read()
o = t

FUNC = '''
# ============================================================================
# SDXL 专用提示词构造
# ----------------------------------------------------------------------------
# SDXL（Animagine 系）是自然语言模型：
#   · 不要 (xxx:1.3) 这种权重堆叠——会干扰，且不同实现支持度不一致
#   · 不要 "visible:" / "motion:" / "depth layers:" 这类结构化前缀
#   · 45~55 词最稳，超过 70 词开始互相干扰
# 场景/人物/构图全部写成短句自然语言。
# ============================================================================

SCENE_SDXL = (
    ("破屋屋内", "inside an old chinese room, mud walls, wooden beams, paper window, low wooden table"),
    ("屋内", "inside an old chinese room, mud walls, wooden beams, paper window"),
    ("院门内", "inside a chinese courtyard, stone paved ground, wooden gate behind, snow on the ground"),
    ("院门外", "outside a chinese courtyard gate at night, wooden gate, stone steps, snow covered ground"),
    ("院", "a chinese courtyard, stone wall, wooden gate"),
    ("塔内", "inside a ruined stone pagoda, wooden beams, dust in the air"),
    ("塔", "a ruined stone pagoda, cracked walls, rubble"),
    ("街", "an ancient chinese street, wooden shops, stone road"),
    ("林", "a dense forest, tall trees, mist"),
    ("山", "mountain ridge, rocky cliff, distant peaks"),
)

CHAR_SDXL = {
    "林越": "a young man with black spiky hair in a jade green hanfu",
    "月白": "a young woman with a brown low ponytail in a beige hanfu",
    "老者": "an old man with white hair and a long beard in a black robe",
    "林越妻子": "a woman with long black hair in a red ornate dress",
    "家丁甲": "a man in brown servant clothes",
}

COMP_SDXL = {
    "远景": "wide shot",
    "中景": "medium shot, waist up",
    "近景": "medium close-up, chest up",
    "特写": "close-up portrait, face fills the frame",
    "过肩": "over the shoulder shot",
    "空镜": "empty scene, no people",
    "死物": "close-up of objects, no people",
}

NEG_SDXL = (
    "lowres, bad anatomy, bad hands, extra fingers, deformed face, "
    "watermark, text, signature, logo, "
    "photo, photorealistic, 3d render, "
    "japanese room, tatami, shoji screen, torii, japanese shrine gate, "
    "modern room, modern furniture, bed, mattress, sofa, tiled floor, glass window, "
    "extra person, three people, crowd, multiple views"
)


def _scene_sdxl(scene):
    for k, v in SCENE_SDXL:
        if k in scene:
            return v
    return ""


def _light_sdxl(text):
    if any(k in text for k in ("雪", "snow")):
        return "falling snow, cold night air"
    if any(k in text for k in ("夜", "night", "月")):
        return "night, cold moonlight"
    if any(k in text for k in ("灯", "烛", "lamp", "candle")):
        return "warm lamplight, soft glow"
    return "soft warm light"


def build_prompts_sdxl(shot):
    """SDXL 版提示词：短句、自然语言、不堆权重。"""
    scene = str(shot.get("scene") or "")
    st = str(shot.get("shot_type") or "")
    chars, seen = [], set()
    for c in (shot.get("characters") or []):
        c = str(c).strip()
        if c and c not in seen and c in CHAR_SDXL:
            seen.add(c)
            chars.append(c)
    if st in ("空镜", "死物"):
        chars = []

    body = []

    # ① 场景
    sc = _scene_sdxl(scene)
    if sc:
        body.append(sc)

    # ② 人物
    if len(chars) == 1:
        body.append(CHAR_SDXL[chars[0]])
    elif len(chars) >= 2:
        body.append("%s on the left, %s on the right"
                    % (CHAR_SDXL[chars[0]], CHAR_SDXL[chars[1]]))
        body.append("two people")

    # ③ 构图
    comp = COMP_SDXL.get(st, "medium shot")
    if len(chars) >= 2 and st not in ("空镜", "死物"):
        comp = "two people, " + comp
    body.append(comp)

    # ④ 道具（最多 3 个）
    props = shot.get("props_in_frame") or []
    if isinstance(props, str):
        props = [props]
    ps = []
    for p in list(props)[:3]:
        p = str(p).strip()
        if not p:
            continue
        e = zh_to_en(p, 30) if any(ord(c) > 127 for c in p) else p
        e = _clean(e, 3)
        if e:
            ps.append(e)
    if ps:
        body.append(", ".join(ps))

    # ⑤ 动作（短）
    act = str(shot.get("action_en") or "").strip()
    if act:
        body.append(_clean(act, 8))

    # ⑥ 光影
    raw = " ".join(str(shot.get(k) or "") for k in
                   ("image_prompt", "narration", "action_en", "scene"))
    body.append(_light_sdxl(raw))

    positive = ("masterpiece, best quality, very aesthetic, absurdres, anime style, "
                + ", ".join(b for b in body if b))
    w = positive.split()
    if len(w) > 60:
        positive = " ".join(w[:60])
    positive = re.sub(r"\\s{2,}", " ", positive).strip().rstrip(",")
    return positive, NEG_SDXL


'''

if 'def build_prompts_sdxl' in t:
    print('已存在 build_prompts_sdxl，跳过插入')
else:
    anchor = 'def build_prompts(shot, memory=None):'
    if anchor in t:
        t = t.replace(anchor, FUNC.lstrip('\n') + anchor, 1)
        print('OK   已插入 build_prompts_sdxl')
    else:
        print('找不到 build_prompts 锚点')

# 在 build_prompts 开头挂分流
old_head = '''def build_prompts(shot, memory=None):
    """生成 (正向, 负向) 提示词，严格控制在 CLIP 77 token 以内。'''
new_head = '''def build_prompts(shot, memory=None):
    """生成 (正向, 负向) 提示词。

    IMAGE_MODEL=sdxl 时走 build_prompts_sdxl()（短句自然语言版）；
    否则走下面的 SD1.5 逻辑（权重堆叠 + 结构化前缀）。
    """
    if getattr(config, "IMAGE_MODEL", "sd15") == "sdxl":
        return build_prompts_sdxl(shot)

    """SD1.5 版：严格控制在 CLIP 77 token 以内。'''
if old_head in t:
    t = t.replace(old_head, new_head, 1)
    print('OK   build_prompts 分流到 SDXL 版')
else:
    print('SKIP build_prompts 头部锚点未命中')

if t != o:
    io.open(P, 'w', encoding='utf-8').write(t)
    print('已写入 %d -> %d' % (len(o), len(t)))
else:
    print('无改动')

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
for i in (6, 32, 14, 40, 35):
    s = shots[i]
    pos, neg = ig.build_prompts(s)
    print()
    print('#%d %s %s  (%d 词)' % (i, s['scene'], s['shot_type'], len(pos.split())))
    print('  ', pos)
