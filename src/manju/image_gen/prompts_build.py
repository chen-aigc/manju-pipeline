# -*- coding: utf-8 -*-
"""提示词拼装的入口（最终拼成一段能直接喂给模型的提示词）。

build_prompts 是最长的函数：它要按「角色 + 场景 + 光线 +
风格 + 材质」的顺序拼，还要处理冲突词 —— 拆开会更难读，
所以保持内聚，只把素材表和零件函数挪出去。"""
import re

from .. import config
from .prompts_data import (CHAR_FACE, CHAR_LOOK_2P, CHAR_SDXL, CINEMA_SUFFIX, COMP_SDXL, LIGHTING, MALE_SET, MATERIALS, NEG_SDXL, STYLE_PREFIX, STYLE_PREFIX_SDXL, STYLE_TAIL_SDXL)
from .prompts_parts import (_clean, _infer_emotion, _light_sdxl, _match, _max_words, _scene_sdxl, _short_light, _strip_conflicting_color, character_look, zh_to_en)


def build_prompts(shot, memory=None):
    """生成 (正向, 负向) 提示词。

    IMAGE_MODEL=sdxl 时走 build_prompts_sdxl()（短句自然语言版）；
    否则走下面的 SD1.5 逻辑（权重堆叠 + 结构化前缀）。
    """
    if getattr(config, "IMAGE_MODEL", "sd15") == "sdxl":
        return build_prompts_sdxl(shot)

    """SD1.5 版：严格控制在 CLIP 77 token 以内。

    CLIP 只读前 77 个 token，超出的会被整段丢弃。
    配额分配（总 62 词，留余量给 BPE 分词误差）：
        style 6 / comp 6 / action 12 / emotion 5 / look 16 / light 5 / prop 4

    ⚠️ 动作和情绪必须排在人物外观之前。
    以前的顺序把 look 放前面，46 词里外观占 18 词，
    动作直接被截掉 —— 这是"画面和剧情不匹配"的主因。
    """
    raw = (shot.get("image_prompt") or shot.get("narration")
           or shot.get("image_prompt_en") or "")
    scene = str(shot.get("scene") or "").strip()

    # 场景锚点：把中文地点翻成具体视觉名词。
    # 不做这一步，模型只会画「人+树」，塔/门/废墟全没有。
    # ⚠️ 顺序至关重要：循环遇到第一个命中的关键词就 break。
    #    所以「破屋屋内」必须排在「破屋」之前，否则室内镜头会拿到外景描述
    #    ——这是 23/40 镜场景崩掉的直接原因（旧版把「破屋屋内」判成了带
    #    broken roof 的室外破房子）。
    SCENE_MAP = (
        # ---- 室内优先（本剧 35/40 镜在屋内，必须最精确）----
        ("破屋屋内", "(ancient chinese room interior:1.3), mud walls, wooden beams, "
                     "paper window, oil lamp"),
        ("屋内灯下", "(inside old chinese room:1.3), paper window, wooden beams, "
                     "oil lamp on table, warm glow"),
        ("屋内", "(ancient chinese room interior:1.3), mud walls, wooden beams, "
                 "paper window, oil lamp"),
        ("室内", "(ancient chinese room interior:1.2), mud walls, wooden beams, paper window"),
        # ---- 院内 / 门外 ----
        ("院门内", "(inside courtyard:1.2), stone paved ground, wooden gate behind, "
                   "mud wall, snow on ground"),
        ("院门外", "(outside courtyard gate:1.3), wooden gate, stone steps, "
                   "snow covered ground, mud wall"),
        ("院门", "(courtyard gate:1.2), wooden gate, stone step, swept ground"),
        ("院", "(courtyard:1.1), stone wall, wooden gate"),
        # ---- 塔 ----
        ("塔顶", "(top of ruined pagoda:1.2), broken roof tiles, open sky"),
        ("塔门", "(stone doorway of ruined pagoda:1.3), dark arch, broken lintel, moss"),
        ("塔下", "(base of ruined stone pagoda:1.3), cracked walls, rubble, dead trees"),
        ("塔内", "(pagoda interior:1.2), wooden beams, dust motes, dim light"),
        ("废塔", "(ruined stone pagoda:1.2), cracked walls, rubble"),
        # ---- 其他 ----
        ("屋外", "(outside wooden house:1.2), dirt yard, stone wall"),
        ("街", "(ancient street:1.2), wooden shops, stone road"),
        ("林", "(dense forest:1.2), tall trees, mist between trunks"),
        ("山", "(mountain ridge:1.2), rocky cliff, distant peaks"),
        # ---- 时间/天气（放最后，只兜底）----
        ("夜", "night scene, moonlight, deep shadows"),
        ("晨", "dawn, mist, pale cold light"),
        ("雨", "rain, wet ground, dripping eaves"),
    )
    scene_anchors = ""
    for kw, en in SCENE_MAP:
        if kw in scene:
            scene_anchors = en
            break
    if not scene_anchors and scene:
        scene_anchors = _clean(zh_to_en(scene, 120), 8)

    # 特效锚点：剧本里的光/震/落石，SD1.5 只有给具体名词才画得出来
    fx_text = " ".join(str(shot.get(k) or "") for k in
                       ("action_en", "narration", "image_prompt", "act"))
    FX_MAP = (
        ("银光", "glowing silver light, radiant beam, magical glow"),
        ("光柱", "vertical beam of light piercing the sky"),
        ("发光", "glowing effect, emissive light"),
        ("光", "glowing light, light rays"),
        ("震", "shaking ground, falling debris, dust cloud"),
        ("砖", "falling bricks, crumbling stones"),
        ("烟", "smoke and dust in the air"),
        ("风", "wind blowing, swirling leaves"),
        ("雨", "rain streaks, wet reflections"),
        ("雪", "(falling snow:1.3), snowflakes, snow covered ground, cold breath"),
        ("火", "fire glow, embers"),
        # 英文键：action_en / image_prompt_en 里写的是英文，
        # 只给中文键的话「雪夜」这类天气永远匹配不到（旧版 #1 没画出雪就是这个原因）
        ("snow", "(falling snow:1.3), snowflakes, snow covered ground, cold breath"),
        ("rain", "rain streaks, wet reflections"),
        ("wind", "wind blowing, swirling leaves"),
        ("fire", "fire glow, embers"),
        ("blood", "blood stains, blood splatter"),
        ("light", "glowing light, light rays"),
    )
    fx = ""
    for kw, en in FX_MAP:
        if kw in fx_text:
            fx = en
            break

    chars = shot.get("characters") or []
    # 死物/空镜在语义上就是「没有人」：即使剧本列了角色也要忽略，
    # 否则会画出一个人物特写而不是道具
    st0 = str(shot.get("shot_type") or "")
    if st0 in ("死物", "空镜"):
        chars = []
    char_count = len(chars)

    # 双人同框：两个人都必须写，且各分 9 词。
    # 旧版只取 chars[:1]，第二个人完全没有描述 →
    # 模型要么只画一个人，要么把两个人画成同一张脸。
    # 双人同框：短句 + 位置绑定（左/右），并显式声明一男一女。
    # 这样 SD1.5 才不会把两段外观混成一个人，也不会被 1girl 带偏性别。
    # 特写/近景：换成头肩外观，避免被画成中景全身
    _is_face_shot = st0 in ("特写", "近景") and char_count == 1
    if _is_face_shot:
        _fn = str(chars[0]).strip()
        look = CHAR_FACE.get(_fn, character_look(chars[:1], limit=10))
    elif char_count >= 2:
        def _c2p(n):
            return CHAR_LOOK_2P.get(str(n).strip(), '')

        a, b = str(chars[0]).strip(), str(chars[1]).strip()
        la, lb = _c2p(a), _c2p(b)
        a_male = a in MALE_SET
        b_male = b in MALE_SET
        if a_male != b_male:
            pair = "one male one female, "
        elif a_male:
            pair = "2boys, "
        else:
            pair = "2girls, "
        seg = [pair.rstrip(', ')]
        if la:
            seg.append(la + " left")
        if lb:
            seg.append(lb + " right")
        look = ", ".join(seg)
    else:
        look = character_look(chars[:1], limit=16)

    st = str(shot.get("shot_type") or "")
    # 室内/室外要分开描述远景：室内写 "vast landscape" 会把屋子画成野外
    is_interior = any(k in scene for k in ("屋内", "室内", "屋", "房", "殿", "厅", "塔内", "家"))
    comp_map = {
        # 远景不写 distant figure：和 no people 冲突时会画出人
        "远景": ("wide shot, full room visible, interior space, environment dominant"
                 if is_interior
                 else "wide establishing shot, environment dominant, vast landscape"),
        "中景": "medium shot, waist up, face clearly visible",
        "近景": "medium close-up, chest up, face prominent",
        "特写": "(headshot:1.4), portrait, face only, cropped at shoulders, detailed eyes",
        "空镜": "empty room, background art, no characters",
        "死物": "object close-up, props only, shallow depth, bare wooden floor",
        "过肩": "over the shoulder shot, blurred foreground shoulder",
    }
    comp = comp_map.get(st, "medium shot, waist up")

    # 双人同框的构图约束：不写的话模型会画成单人，或者两个人叠在一起。
    # 用紧凑版 —— 双人镜头还要留给「动作」足够预算，否则剧情会被裁掉。
    if char_count >= 2:
        # 权重必须给足：(2people:1.4) 实测才能稳定出现两个人，
        # 光写 2people 时 SD1.5 仍只画一个。
        two_comp = {
            "远景": "(2people:1.4), two people, wide shot",
            "中景": "(2people:1.4), two people, medium shot",
            "近景": "(2people:1.4), two people, medium close-up",
            "特写": "(2people:1.4), two people, close-up on faces",
            "过肩": "(2people:1.4), two people, over the shoulder shot",
            "空镜": "(2people:1.4), two people, wide shot",
            "死物": "(2people:1.4), two people, medium shot",
        }
        comp = two_comp.get(st, "2people, medium shot")

    # 特写要分「脸」和「手/道具」：否则手部特写会被画成胸像
    eye_text = " ".join(str(shot.get(k) or "") for k in
                         ("action_en", "image_prompt_en", "narration", "act")).lower()
    HAND_KEYS = ("hand", "finger", "wrist", "palm", "knuckle", "blood",
                 "wound", "cloth", "basin", "needle", "thread",
                 "mend", "sew", "wipe")
    FACE_KEYS = ("looking up", "looking at", "face", "expression", "eyes",
                 "frown", "gaze", "staring", "lips", "tear")
    # 有明确脸部线索时优先画脸，避免"抬头看他"被判成手部特写
    face_hint = any(k in eye_text for k in FACE_KEYS)
    if st == "特写" and any(k in eye_text for k in HAND_KEYS) and not face_hint:
        comp = ("close-up of hands, detailed fingers, skin texture, veins, "
                "shallow depth of field, hands fill the frame")
        hand_shot = True
    else:
        hand_shot = False

    # ---- 机位：把剧本的 camera 字段翻成构图词，打破"永远正面站立" ----
    CAMERA_MAP = {
        "俯视": "high angle, looking down",
        "俯拍": "high angle, looking down",
        "仰视": "low angle, looking up",
        "仰拍": "low angle, looking up",
        "横移": "side view, profile",
        "侧移": "side view, profile",
        "缓推": "eye level, slight depth",
        "推近": "eye level, slight depth",
        "拉远": "wider framing, pulled back",
        "固定": "eye level, locked framing",
        "跟随": "tracking shot, side view",
        "旋转": "dutch angle, tilted frame",
    }
    cam_zh = str(shot.get("camera") or "").strip()
    cam = CAMERA_MAP.get(cam_zh, "")
    if cam_zh and not cam:
        for k, v in CAMERA_MAP.items():
            if k in cam_zh:
                cam = v
                break

    # 构图反向约束：SD1.5 对 close-up 响应弱，必须显式排除全身
    if hand_shot:
        extra_neg = (", full body, wide shot, long shot, two people, "
                     "distant, standing figure, (upper body:1.2)")
    elif st in ("特写", "近景"):
        extra_neg = (", full body, wide shot, long shot, standing figure, "
                     "distant, small face, multiple people, (shoulders:1.3), "
                     "(torso:1.3), hands, (child:1.3), "
                     "back view, from behind, (turned away:1.3), "
                     "tiny figure, distant figure")
    elif st == "中景":
        # 中景要看清脸，排除背影和过小人物
        extra_neg = (", back view, from behind, (turned away:1.2), "
                     "tiny figure, distant figure, full body")
    elif st == "死物":
        extra_neg = ", person, face, hands, full body"
    else:
        extra_neg = ""

    # ---- 动作：优先 LLM 的结构化字段，其次英文描述 ----
    action = ""
    for key in ("action_en", "image_prompt_en"):
        v = str(shot.get(key) or "").strip()
        if v:
            action = _clean(v, 12)
            break
    if not action:
        act = str(shot.get("act") or shot.get("narration") or "")
        action = _clean(zh_to_en(act, 200), 10)

    # 动作里若带服装颜色，会和记忆外观打架 → 去掉颜色词
    action = _strip_conflicting_color(action, chars)

    # ---- 情绪：没有字段就从旁白/动作里推断 ----
    emotion = str(shot.get("emotion_en") or "").strip()
    if not emotion:
        emotion = _infer_emotion(shot)

    _style = (STYLE_PREFIX_SDXL
              if getattr(config, "IMAGE_MODEL", "sd15") == "sdxl"
              else STYLE_PREFIX)
    parts = [_style.strip().rstrip(",")]

    # 物件清单紧跟风格词，保证不被截断（这是画面信息量的核心）
    props = shot.get("props_in_frame") or []
    if isinstance(props, str):
        props = [props]
    if props:
        en_props = []
        for pz in props[:3]:
            pz = str(pz).strip()
            if not pz:
                continue
            t = zh_to_en(pz, 40) if any(ord(c) > 127 for c in pz) else pz
            t = _clean(t, 3)
            if t:
                en_props.append(t)
        if en_props:
            # SDXL 认自然语言，"visible: xxx" 这种冒号前缀会被当成平面图层
            if getattr(config, "IMAGE_MODEL", "sd15") == "sdxl":
                parts.append(", ".join(en_props))
            else:
                parts.append("visible: " + ", ".join(en_props))

    # 无人物镜头：显式禁止画人（二次元模型会自己塞人）
    if not chars:
        # ⚠️ 不能写 "scenery, landscape"：这两个词会把画面推向写实风光照，
        #    实测空镜出来是现代木椅 + 瓷砖地 + 日式庭院。
        parts.insert(0, "empty interior, no people, background art")
        # 古风锚点：不加的话空镜会跑成现代走廊/水泥楼
        parts.append("ancient chinese architecture, stone ruins, "
                     "weathered mud walls, bare plank floor, hanfu era setting")
        if st == "死物":
            parts.append("still life, props on old wooden table, "
                         "detailed fabric texture, no people")
        parts.append("(no humans:1.4), environment only")

    # 成年约束：SD1.5 动漫底模容易把 1boy 画成小孩
    if "1boy" in look or "1man" in look:
        look = look + ", adult"
        extra_neg += ", (child:1.4), (kid:1.4), chibi, loli, (loli:1.4)"

    # 中景/近景/特写：强制人物面向镜头，否则会画成背影
    if chars and char_count < 2 and st in ("中景", "近景", "特写") and not hand_shot:
        parts.append("(face visible:1.2)")
        # 没有坐/跪/躺的动作时，强制站姿，避免模型全画成盘腿坐
        low = (" ".join(str(shot.get(k) or "") for k in
                         ("action_en", "image_prompt_en", "narration", "act"))
               ).lower()
        SEATED = ("sitting", "sit ", "seated", "kneel", "kneeling",
                  "crouch", "lying", "lie ", "kneel down", "stooped")
        if not any(w in low for w in SEATED):
            parts.append("(standing:1.2)")

    if hand_shot:
        # 手部特写：保留人物外观（否则模型不知道手是什么），
        # 但用构图词把镜头压到手部，脸只允许露出一点边缘
        parts.append("close-up of hands, hands fill the frame, fingers in sharp focus")
        if action:
            parts.append(action)
        parts.append("detailed hands, skin texture, (face partially out of frame:1.2)")
        seg_list = []
    else:
        seg_list = [(comp, 6), (cam, 4), (action, 12), (emotion, 5)]
    for seg, budget in seg_list:
        if seg:
            parts.append(seg)

    env_motion = str(shot.get("env_motion") or "").strip()
    _is_sdxl = getattr(config, "IMAGE_MODEL", "sd15") == "sdxl"
    if env_motion and not _is_sdxl:
        # SD1.5 需要 "motion:" 这种结构化提示；SDXL 会把它当图层说明，跳过
        parts.append("motion: " + _clean(env_motion, 6))

    depth = str(shot.get("depth") or "").strip()
    if depth and not _is_sdxl:
        d_en = zh_to_en(depth, 80) if any(ord(c) > 127 for c in depth) else depth
        d_en = _clean(d_en, 8)
        if d_en:
            parts.append("depth layers: " + d_en)

    # 场景锚点 + 特效锚点（放在人物外观之前，权重更高）
    if scene_anchors:
        parts.append(scene_anchors)
    if fx:
        parts.append(fx)


    if look:
        parts.append(look)

    # 武器：强制直剑，避免画成镰刀
    if any(k in raw for k in ("剑", "刀")):
        parts.append("straight broken sword")

    lights = _match(LIGHTING, raw + " " + str(shot.get("act") or ""))
    light = _short_light(lights, raw)
    if light:
        parts.append(light)

    mats = _match(MATERIALS, raw)
    if mats:
        parts.append(_clean(mats[0], 4))

    parts.append(CINEMA_SUFFIX.strip())

    # ============================================================
    # 负面词：CLIP 只读前 77 token，超了整段丢弃。
    # 旧版把所有词直接拼接（NEGATIVE_COMPACT + extra_neg + 无人段），
    # 长度远超 77 token —— 结果 (person:1.9)、bathtub、japanese 这些
    # 真正起作用的词全在被截断的尾巴上，等于没写。
    # 下面改成「按优先级排序 + 限长」，保证关键约束一定排在最前面。
    # ============================================================
    MAX_NEG_WORDS = 58
    _neg_items = []

    # ① 无人镜头：先把人压死（最优先，否则空镜/死物必出人）
    if not chars:
        _neg_items.append((1, "(person:1.9), (human:1.9), (1girl:1.9), (1boy:1.9), "
                              "(girl:1.8), (woman:1.8), (man:1.8), (figure:1.5), "
                              "people, crowd, character, portrait, solo"))

    # ② 有男性角色：压女性化（Counterfeit 默认把 1boy 画成少女）
    if any(str(c).strip() in MALE_SET for c in chars):
        if char_count >= 2:
            # 双人混合时不能写 2girls（会把女生也删掉），只压"女性化特征"
            _neg_items.append((2, "(female:1.3), feminine face, long eyelashes, "
                                  "breasts, makeup, androgynous"))
        else:
            _neg_items.append((2, "(female:1.4), (2girls:1.4), feminine face, "
                                  "long eyelashes, breasts, makeup, androgynous"))

    # ③ 现代/日式元素（内景重灾区）
    _neg_items.append((3, "(bed:1.7), (mattress:1.6), (sofa:1.6), "  
                          "japanese room, tatami, shoji screen, modern room, "
                          "wallpaper, glass window, ceiling lamp, "
                          "pillow, bathtub, sink, washbasin, "
                          "cushion, rug, plush toy, tiled floor, "
                          "modern furniture, western furniture"))

    # ④ 构图反向约束（原来放在 extra_neg，容易被挤掉，挪到这里）
    if char_count < 2:
        _neg_items.append((4, "2girls, multiple people, crowd, two people"))

    # ④.5 SDXL 特别爱多画人，必须显式压
    if getattr(config, "IMAGE_MODEL", "sd15") == "sdxl":
        _neg_items.append((4, "extra person, three people, crowd, "
                              "extra figures in background"))

    # ⑤ 质量与画风
    _neg_items.append((5, "photo, photorealistic, 3d, watermark, text, signature, "
                          "logo, cropped head, out of frame, bad anatomy, "
                          "extra hands, extra fingers, blurry, lowres, "
                          "worst quality, low quality"))

    # ⑥ 镜头类型补充约束
    if st == "死物" or st == "空镜":
        _neg_items.append((4, "sitting, standing figure, person sitting"))
    elif st in ("特写", "近景") and not hand_shot:
        _neg_items.append((4, "full body, wide shot, standing figure, legs, feet"))

    _neg_items.sort(key=lambda x: x[0])
    _neg_acc, _neg_kept = 0, []
    for _p, _txt in _neg_items:
        for _piece in _txt.split(', '):
            _w = len(_piece.split())
            if _neg_acc + _w > MAX_NEG_WORDS:
                break
            _neg_kept.append(_piece)
            _neg_acc += _w
    neg = ", ".join(_neg_kept)

    # ---- 按优先级裁剪到 MAX_WORDS ----
    # 顺序：style > 物件 > 构图 > 场景 > 动作 > 动态 > 外观 > 其他
    # ⚠️ 场景锚点必须排在最前面几位。旧版把它归到 90（最低优先），
    #    预算一满就先把它丢掉 —— 结果 40 镜里几乎没有一镜带场景描述，
    #    模型只能自由发挥，于是"古塔变日式木屋""破屋变室外"。
    try:
        _priority = []
        for _seg in parts:
            _p = 90
            if _seg == parts[0]:
                _p = 1
            elif _seg.startswith("visible: "):
                _p = 2
            elif _seg.startswith(("scenery", "no people")):
                _p = 3
            elif any(k in _seg for k in ("shot", "close-up", "wide")):
                _p = 4
            elif scene_anchors and _seg == scene_anchors:
                _p = 5
            elif look and _seg == look:
                _p = 6          # 外观必须保命：丢了角色就画成路人
            elif action and _seg == action:
                _p = 7
            elif emotion and _seg == emotion:
                _p = 8
            elif _seg.startswith("motion: "):
                _p = 9
            elif _seg.startswith("depth layers: "):
                _p = 11         # 本地说不清景深，最后才保留
            elif "1boy" in _seg or "1girl" in _seg or "1man" in _seg or "1old" in _seg:
                _p = 6
            _priority.append((_p, _seg))
        _priority.sort(key=lambda x: x[0])
        _acc, _kept = 0, []
        for _p, _seg in _priority:
            _w = len(_seg.split())
            if _acc + _w <= _max_words():
                _kept.append(_seg)
                _acc += _w
        parts = _kept
    except Exception:
        pass

    positive = ", ".join(p for p in parts if p)
    positive = re.sub(r",\s*,", ",", positive).strip().rstrip(",")
    positive = re.sub(r"\s{2,}", " ", positive)
    words = positive.split()
    if len(words) > _max_words():
        positive = " ".join(words[:_max_words()]).rstrip(",")

    return positive, neg

def build_prompts_model(shot, model):
    """按指定模型构造提示词（不改全局 IMAGE_MODEL，便于混合出图）。"""
    if model == "sdxl":
        return build_prompts_sdxl(shot)
    old = getattr(config, "IMAGE_MODEL", "sd15")
    try:
        config.IMAGE_MODEL = "sd15"
        return build_prompts(shot)
    finally:
        config.IMAGE_MODEL = old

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

    # ① 场景（远景要额外收紧室内空间）
    sc = _scene_sdxl(scene, wide=(st == "远景"))
    if sc:
        body.append(sc)

    # ② 人物
    if len(chars) == 1:
        body.append(CHAR_SDXL[chars[0]])
    elif len(chars) >= 2:
        body.append(f"{CHAR_SDXL[chars[0]]} on the left, {CHAR_SDXL[chars[1]]} on the right, both adults, same height")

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
        # 近景/中景里道具容易挡脸，加位置限定
        if st in ("近景", "特写"):
            body.append(", ".join(ps) + " in the background, not covering the face")
        else:
            body.append(", ".join(ps))

    # ⑤ 动作（短）
    act = str(shot.get("action_en") or "").strip()
    if act:
        body.append(_clean(act, 8))

    # ⑥ 光影
    raw = " ".join(str(shot.get(k) or "") for k in
                   ("image_prompt", "narration", "action_en", "scene"))
    outdoor = any(x in scene for x in ("院门", "街", "林", "山", "外"))
    body.append(_light_sdxl(raw, outdoor=outdoor))

    # 风格尾缀必须放前面：68 词上限会砍掉末尾，放最后等于没写
    positive = ("masterpiece, best quality, very aesthetic, absurdres, anime style, "
                + STYLE_TAIL_SDXL + ", "
                + ", ".join(b for b in body if b))
    w = positive.split()
    if len(w) > 68:
        positive = " ".join(w[:68])
    positive = re.sub(r"\s{2,}", " ", positive).strip().rstrip(",")
    return positive, NEG_SDXL
