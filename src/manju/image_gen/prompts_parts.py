# -*- coding: utf-8 -*-
"""提示词拼装的小零件：中文映射、清理、场景与光线片段。

这些函数都是纯函数（给定输入必得同样输出），
所以能单独写测试，也方便在别处复用。"""
import re
from pathlib import Path

from .. import config
from .prompts_data import (CHAR_LOOK, CLOTH_WORDS, COLOR_WORDS, EMOTION_KEYS, MAX_WORDS, SCENE_SDXL, STYLE_PHRASE_MAP, ZH_MAP)


def _clean(text, max_words):
    """清掉中文标点残留，压成英文短语。"""
    import re as _re
    t = str(text or "")
    # 去掉中文标点
    t = _re.sub(r"[，。！？；：、…（）【】《》,;:!?()\[\]]", " ", t)
    # 只保留 ASCII 字母数字和已有英文
    t = _re.sub(r"[^A-Za-z0-9\-\s]", " ", t)
    words = [w for w in t.split() if w]
    return " ".join(words[:max_words])

def _infer_emotion(shot):
    """从旁白/动作里推断情绪（没有结构化字段时的兜底）。"""
    text = " ".join(str(shot.get(k) or "") for k in
                     ("narration", "action_en", "image_prompt_en", "act"))
    for kw, en in EMOTION_KEYS.items():
        if kw and kw in text:
            return en
    # 对白里的感叹号/问号给个基础情绪
    if "！" in text or "!" in text:
        return "intense expression"
    return ""

def _light_sdxl(text, outdoor=False):
    """光照描述。

    ⚠️ 雪只在室外写：室内写 snow，SDXL 会画成满屏白羽毛。
    """
    if outdoor and any(k in text for k in ("雪", "snow")):
        return "falling snow, cold blue night air"
    if any(k in text for k in ("夜", "night", "月")):
        return "night, cold moonlight"
    if any(k in text for k in ("灯", "烛", "lamp", "candle")):
        return "warm lamplight, soft glow"
    return "soft warm light"

def _match(table, text):
    out = []
    for keys, val in table:
        if any(k in text for k in keys):
            out.append(val)
    return out

def _max_words():
    """SDXL 有两个文本编码器，可以放宽到 75 词；SD1.5 仍是 62。"""
    if getattr(config, "IMAGE_MODEL", "sd15") == "sdxl":
        return 75
    return MAX_WORDS

def _parse_size(size):
    """把尺寸参数统一成 (宽, 高) 元组。

    为什么需要这个：
        云端插件（豆包等）的 size 是字符串 "1080x1920"，
        本地 ComfyUI 要的是 (1080, 1920) 元组。
        characters.py 生成定妆照时按云端习惯传了 "1080x1920"，
        到本地模式下就会 `W, H = "1080x1920"` → ValueError: too many values to unpack。
        表现是「本地出图时所有角色的定妆照都生成失败」，
        而且错误信息被 CharacterBook 吞掉只留一个 ❌，很难查。

    支持：
        (1080, 1920)      → 原样返回
        "1080x1920"       → (1080, 1920)
        "1080*1920"       → (1080, 1920)
        "1080,1920"       → (1080, 1920)
        None / 空 / 非法  → None（上层退回默认尺寸）
    """
    if size is None:
        return None
    if isinstance(size, (tuple, list)) and len(size) == 2:
        try:
            return (int(size[0]), int(size[1]))
        except (TypeError, ValueError):
            return None
    if isinstance(size, str):
        s = size.strip().lower().replace("*", "x").replace(",", "x")
        parts = s.split("x")
        if len(parts) == 2:
            try:
                w, h = int(parts[0]), int(parts[1])
                if w > 0 and h > 0:
                    return (w, h)
            except ValueError:
                return None
    return None

def _scene_sdxl(scene, wide=False):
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
    return ""

def _short_light(lights, text):
    """挑一条短的光影描述。时间优先于室内——天亮不能被判成昏暗室内。"""
    if any(k in text for k in ("天亮", "清晨", "晨", "黎明", "破晓")):
        return "morning light, soft warm glow, hazy air"
    if any(k in text for k in ("黄昏", "夕阳", "落日", "傍晚")):
        return "golden hour, long shadows, warm rim light"
    if any(k in text for k in ("深夜", "夜", "月")):
        return "night, moonlight, rim light"
    if any(k in text for k in ("油灯", "灯", "烛")):
        return "candlelight, deep shadows"
    if lights:
        return min(lights, key=len)
    return "dramatic side lighting"

def _strip_conflicting_color(text, chars):
    """有记忆外观时，把动作描述里的服装颜色词去掉，避免双重描述。

    例：记忆是「青绿汉服」，LLM 却写 "young man in blue robe"
    → 去掉 blue 后变成 "young man in robe"，外观由记忆统一控制。
    """
    if not chars or not text:
        return text
    words = text.split()
    lower = [w.lower().strip(",.") for w in words]
    if not any(c in CLOTH_WORDS for c in lower):
        return text            # 没提衣服，不用管
    keep, dropped = [], 0
    for w in words:
        if w.lower().strip(",.") in COLOR_WORDS:
            dropped += 1
            continue
        keep.append(w)
    if not dropped:
        return text
    out = " ".join(keep)
    return re.sub(r"\s{2,}", " ", out).strip(" ,")

def character_look(names, limit=None):
    """把角色名映射成固定英文外貌串（可按词数压缩）。"""
    out = []
    for n in names or []:
        v = CHAR_LOOK.get(str(n).strip())
        if v:
            out.append(v)
    s = ", ".join(out)
    if limit:
        ws = s.split()
        if len(ws) > limit:
            s = " ".join(ws[:limit])
    return s

def list_char_refs():
    """扫描 CHARS_DIR，返回 {角色名: 文件路径} 与双人参考图路径。"""
    d = Path(getattr(config, "CHARS_DIR", ""))
    out, pair = {}, None
    if not d.exists():
        return out, pair
    for p in sorted(d.glob("*.png")):
        stem = p.stem
        if stem.startswith("_"):
            continue
        # 双人参考图：文件名以 双人 开头即为双人图（不看后缀数字）
        pair_name = getattr(config, "PAIR_REF_NAME", "双人_月白林越")
        if stem == pair_name or stem.startswith("双人"):
            pair = p
            continue
        # <角色名>_<序号> ：取序号最大的一张
        if "_" in stem:
            name, _, num = stem.rpartition("_")
            if num.isdigit():
                if name not in out or int(num) > int(out[name][1]):
                    out[name] = (p, num)
    return {k: v[0] for k, v in out.items()}, pair

def model_for_shot(shot):
    """混合出图：无人物镜头走 SDXL，其余走 SD1.5。"""
    st = str(shot.get("shot_type") or "")
    types = getattr(config, "SDXL_SHOT_TYPES", set())
    if st in types:
        return "sdxl"
    return "sd15"

def ref_image_for_shot(shot):
    """按镜头角色自动挑 IP-Adapter 参考图。

    返回 None（不挂）/ 图片文件名（已上传到 ComfyUI input 的名字）。
    调用前需保证文件已在 ComfyUI 的 input 目录（由 ensure_refs_uploaded 负责）。
    """
    chars = [str(x).strip() for x in (shot.get("characters") or []) if str(x).strip()]
    st = str(shot.get("shot_type") or "")
    if st in ("空镜", "死物") or not chars:
        return None
    if len(chars) >= 2:
        return "__PAIR__"
    return "__CHAR__" + chars[0]

def translate_style(style):
    """把画风后缀翻成英文（整句优先，逐词兜底）。

    返回可能是空串 —— 调用方要判断空值再决定拼不拼。
    """
    style = str(style or '').strip()
    if not style:
        return ''
    # 纯英文 / 纯 ASCII 直接过
    if not any(ord(c) > 127 for c in style):
        return style
    # 1) 整句命中
    key = style.replace(' ', '')
    for zh, en in STYLE_PHRASE_MAP.items():
        if zh.replace(' ', '') == key:
            return en
    # 2) 包含关系（用户可能在原句上多写几个字）
    for zh, en in STYLE_PHRASE_MAP.items():
        if zh in style:
            return en
    # 3) 逐词翻译
    return zh_to_en(style).strip()

def zh_to_en(text, max_len=350):
    """把中文提示词里的关键词替换成英文，其余保留。

    SD1.5 对中文几乎无响应，不做转换等于白写提示词。
    """
    out = str(text or "")
    for zh, en in ZH_MAP.items():
        out = out.replace(zh, " " + en + " ")
    # 清掉残留的中文字符（模型不认，留着只会浪费 token）
    import re as _re
    out = _re.sub(r"[\u4e00-\u9fff]+", " ", out)
    # 全角标点也要换成半角：CLIP 会把「，」当未知字符，
    # 虽然只占一个 token，但和前后词粘在一起时会影响分词
    for zh_p, en_p in (("，", ","), ("、", ","), ("。", "."),
                       ("！", "!"), ("？", "?"), ("；", ";"),
                       ("：", ":"), ("（", "("), ("）", ")")):
        out = out.replace(zh_p, en_p)
    out = _re.sub(r"\s+", " ", out)
    out = _re.sub(r"\s*,\s*", ", ", out)      # 逗号前后空格统一
    out = _re.sub(r",\s*,", ",", out)          # 连续逗号去重
    out = out.strip(" ,.")
    return out[:max_len]
