# -*- coding: utf-8 -*-
"""视频阶段专用提示词拼装。

为什么单独做这一块（2026-11-28）
--------------------------------
改之前，编排层给视频模型传的是**一句静态画面描述**：

    orchestrator.py:1222
    vr = vp.generate(img, shot.get("image_prompt_en") or "", ...)

而分镜数据里明明有 6 个更有用的字段（40 镜 100% 覆盖）：

    action_en    "man standing still, blood on armor, snow on shoulders"   动作
    env_motion   "snow falling heavily"                                   环境动态
    camera       "缓推"                                                   运镜
    depth        "foreground 积雪台阶, midground 男人, background 木门灯光"  景深
    emotion_en   "hesitant expression, lowered eyes"                      表情
    shot_type    "远景"                                                   景别

图片阶段（image_gen.py）把这些字段拼得很足，视频阶段只读了 1 个 ——
所以出来的视频是「静帧 + 轻微晃动」，没有动作设计。

为什么不能直接复用图片提示词的写法
----------------------------------
视频是**图生视频**：首帧图已经把「长相、服装、构图、光线」定死了。
如果再往提示词里塞一遍静态描述，模型会以为要重新画一遍，
结果就是画面漂移（脸变、衣服变、构图变）。

所以视频提示词的原则正好相反：**只描述"怎么动"，不重复"长什么样"。**

这也就是为什么本模块的输出结构是：

    动作 + 运镜 + 环境动态 + 表情变化 + 稳定性锚点

而不是图片那套「风格 + 外观 + 构图 + 光线」。

安全性说明
----------
火山方舟的 Seedance 对着中文提示词也能跑，但混中英容易让模型理解跑偏。
这里统一输出英文：中文字段先过 image_gen.zh_to_en 翻译。
（和 SDXL 那条铁律一致：提示词里不要出现中文。）

字段缺失时怎么办
----------------
「固定」机位 + 没人动 = 纯静态镜头。这种情况故意不生成多余的运镜词，
只保留环境动态（雪落、烛火），让画面有别的东西在动 —— 否则成片会像 PPT。
"""
from __future__ import annotations

# ---------------------------------------------------------------------------
# 运镜映射表
#
# 取值来源：把仓库里 29 个 script.json 的 camera 全统计了一遍，实际只有 8 种：
#     固定 280 / 缓推 112 / 横移 29 / 仰视 24 / 拉远 24 / 俯视 24 / 过肩 5 / 特写 2
#
# 注意「仰视 / 俯视 / 过肩 / 特写」严格说是机位或景别，不是运动，
# 但剧本字段把它们都塞进了 camera。这里按「能不能动」分开处理：
#   仰视/俯视 → 不写运镜，只写机位（写"仰拍"反而会破坏首帧构图）
#   过肩/特写  → 同上，构图已定
# 这样处理的好处：不会让模型为了"执行运镜"而重新构图。
# ---------------------------------------------------------------------------
CAMERA_MOTION = {
    # 真有运动的
    "缓推": "camera slowly pushes in",
    "推近": "camera slowly pushes in",
    "拉远": "camera slowly pulls back",
    "横移": "camera pans slowly sideways",
    "跟随": "camera follows the subject",
    "跟拍": "camera follows the subject",
    "环绕": "camera slowly orbits around the subject",
    "摇": "camera pans slowly",
    # 没运动 / 只有机位（不写运镜词，避免模型重新构图）
    "固定": "",
    "静止": "",
    "仰视": "",
    "俯视": "",
    "过肩": "",
    "特写": "",
}

# 景别 → 稳定锚点用（只在运镜为空时补一句"保持构图"，防止画面自己乱晃）
STATIC_ANCHORS = {
    "特写": "keep the framing tight, only subtle facial movement",
    "死物": "only the object's small motion changes, framing stays locked",
    "空镜": "only ambient motion, camera stays locked",
}

# 结尾的稳定性锚点：图生视频最常见的崩法是「脸慢慢变形 / 衣服换掉 / 构图漂」
# 这几句成本为零，但能明显减少漂移。
STABILITY = "consistent face and clothing, stable composition, natural motion"

# 明令禁止的几种失败（Seedance 对 negative 支持有限，所以只在末句用肯定句约束）
QUALITY_TAIL = "cinematic realistic footage, smooth motion, no morphing"

# 单条提示词上限。Seedance 接口本身能吃 2500 字符，
# 但提示词越长模型越容易「挑前几句执行」，实测 300 左右最稳。
MAX_CHARS = 320


def _is_ascii(text: str) -> bool:
    return all(ord(c) < 128 for c in text)


def _clean(text) -> str:
    """去掉多余空白和句末标点，避免拼出 "。。" 或双空格。"""
    s = str(text or "").strip()
    for ch in ("。", "；", ";", "，", ",", "."):
        s = s.strip().rstrip(ch).strip()
    return " ".join(s.split())


def _en(text, translate=None, max_len=120) -> str:
    """转成英文。中文字段走 translate（通常是 image_gen.zh_to_en）。"""
    s = _clean(text)
    if not s:
        return ""
    if _is_ascii(s):
        return s[:max_len]
    if translate is not None:
        try:
            out = _clean(translate(s, max_len))
            if out and _is_ascii(out):
                return out[:max_len]
        except Exception:  # noqa: BLE001
            pass
    # 翻不了就整段丢掉 —— 宁可少一句，也不要把中文塞进视频提示词
    return ""


def camera_phrase(camera, translate=None) -> str:
    """把剧本的 camera 字段翻成英文运镜词。未知值返回空串。"""
    raw = _clean(camera)
    if not raw:
        return ""
    if raw in CAMERA_MOTION:
        return CAMERA_MOTION[raw]
    # 兼容"缓推/推近"这种带斜杠或空格的写法
    for key, val in CAMERA_MOTION.items():
        if key in raw:
            return val
    # 英文直接给（用户手写剧本时可能是 "dolly in"）
    if _is_ascii(raw):
        return raw[:60]
    return _en(raw, translate, 60)


def build_video_prompt(shot, translate=None, max_chars=MAX_CHARS):
    """根据一镜分镜数据，拼出「只驱动运动」的视频提示词。

    Args:
        shot: 分镜字典（script.json 里的一项）
        translate: 中文转英文函数，通常是 image_gen.zh_to_en
        max_chars: 长度上限

    Returns:
        英文提示词字符串。极端情况下（没有任何动作/环境字段）返回空串，
        由调用方决定要不要退回静态图 —— 空串比塞一堆废话更诚实。
    """
    shot = shot or {}
    parts = []

    # 1) 动作：最核心。action_en 优先，其次中文 action
    action = _en(shot.get("action_en"), translate, 140)
    if not action:
        action = _en(shot.get("action"), translate, 140)
    if action:
        parts.append(action)

    # 2) 运镜
    cam = camera_phrase(shot.get("camera"), translate)
    if cam:
        parts.append(cam)

    # 3) 环境动态：让画面里始终有东西在动（雪、烛火、尘埃、雨、烟）
    env = _en(shot.get("env_motion"), translate, 80)
    if env:
        parts.append(env)

    # 4) 表情变化：只给特写/中景加，远景加这个模型也做不出来，白占字数
    st = _clean(shot.get("shot_type"))
    if st in ("特写", "中景"):
        emo = _en(shot.get("emotion_en") or shot.get("emotion"), translate, 60)
        if emo:
            parts.append("expression: " + emo)

    # 5) 完全没动作也没环境 → 补一句构图锚点，避免整段空掉
    if not any(parts):
        anchor = STATIC_ANCHORS.get(st, "")
        if anchor:
            parts.append(anchor)
        else:
            return ""

    # 6) 稳定性 + 质感收尾
    parts.append(STABILITY)
    parts.append(QUALITY_TAIL)

    text = ", ".join(p for p in parts if p)
    # 超长就从中间截断，但保住最后的稳定性锚点
    if len(text) > max_chars:
        head = text[:max_chars - len(STABILITY) - len(QUALITY_TAIL) - 4]
        head = head.rsplit(",", 1)[0]
        text = head + ", " + STABILITY + ", " + QUALITY_TAIL
    return text


def explain(shot, translate=None):
    """调试用：逐字段说明「用了什么、为什么」。给 CLI / 测试看。"""
    shot = shot or {}
    rows = []
    rows.append(("action_en", _en(shot.get("action_en"), translate, 140),
                 "动作（核心）"))
    rows.append(("camera", camera_phrase(shot.get("camera"), translate),
                 "运镜（仰视/俯视/固定不写，避免破坏首帧构图）"))
    rows.append(("env_motion", _en(shot.get("env_motion"), translate, 80),
                 "环境动态（保证画面里总有东西在动）"))
    st = _clean(shot.get("shot_type"))
    emo = ""
    if st in ("特写", "中景"):
        emo = _en(shot.get("emotion_en") or shot.get("emotion"), translate, 60)
    rows.append(("emotion_en", emo,
                 "表情（只给特写/中景，远景不加）" if emo else "表情（本镜不加）"))
    return rows


def clamp_duration(want, max_sec=None):
    """算这一镜视频该生成多少秒。

    改造前 orchestrator.py:1223 是这一句：

        duration=min(5.0, max(2.0, dur))

    上限写死 5 秒 —— 而引擎（Seedance）本身支持 12/15/30 秒。
    也就是说「出不了 15 秒长镜头」是管线自己锁的，不是模型不行。

    现在的规则：
        · 下限仍是 2 秒（有些环节 2 秒就够，比如空镜）
        · 上限取 config.VIDEO_MAX_SECONDS（默认 8，可在 .env 调）
        · 默认 8 而不是 15：¥1.51/秒（720p）时 15 秒 = ¥22.65，
          默认放太宽容易一集跑出一笔意外的钱。要拍打斗戏再调高。

    Args:
        want: 这一镜想要的秒数（script 里的 _duration，可能为 None）
        max_sec: 覆盖配置里的上限（测试用）

    Returns:
        (秒数: float, 说明: str)
    """
    from .. import config

    if max_sec is None:
        try:
            max_sec = float(getattr(config, "VIDEO_MAX_SECONDS", 8) or 8)
        except (TypeError, ValueError):
            max_sec = 8.0
    try:
        want_f = float(want) if want not in (None, "") else 4.0
    except (TypeError, ValueError):
        want_f = 4.0

    cap = max(2.0, max_sec)
    d = min(cap, max(2.0, want_f))
    if want_f > cap:
        why = "想要 %.1f 秒，但上限 %.1f 秒（VIDEO_MAX_SECONDS）" % (want_f, cap)
    elif want_f < 2.0:
        why = "想要 %.1f 秒，按最短 2 秒走" % want_f
    else:
        why = "按剧本 %.1f 秒" % d
    return round(d, 2), why
