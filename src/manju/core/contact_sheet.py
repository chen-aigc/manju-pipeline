# -*- coding: utf-8 -*-
"""角色镜头九宫格：把同一角色的所有镜头拼成缩略图，交给人眼快筛。

为什么需要这个（在 CLIP 已经能做批内聚类的情况下）：

    实测 CLIP 对风格化角色的判别力很差：
        同一人 0.92 / 不同人 0.79，差距只有 0.13
        生成图对两个角色的分数几乎一样，阈值定在哪里都是错的

    但人眼不存在这个问题——一眼就能看出「这不是月白」。
    人的视觉系统在「识别脸」这件事上比 CLIP 强得多，
    而 CLIP 学的是图文语义对齐，本来就不是身份识别模型。

    所以最实用的方案不是继续调阈值，而是：
        把自动检测做不到的那部分，换成人的视觉系统最擅长的形式。

    一张九宫格，10 秒扫完，比等 50 秒跑 CLIP 再解释阈值有用。

和批内聚类的关系：
    聚类找出「相对最不像」的那几镜（粗筛，可能漏）
    九宫格交给人确认（精筛，可能累）
    两个一起用：先让聚类把可疑的排前面，再让人扫一遍
"""
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # pragma: no cover
    Image = None


# 每张图的缩略尺寸（宽, 高）
_THUMB = (240, 426)     # 9:16 竖屏的比例

# 网格默认 3×3
_GRID = 3

# 标注条高度
_LABEL_H = 26

_BG = (255, 255, 255)
_LABEL_BG = (30, 30, 30)
_LABEL_FG = (255, 255, 255)


def _font(size=16):
    """尽量找一个能显示中文的字体，找不到就退回默认。"""
    if ImageFont is None:
        return None
    for name in ("msyh.ttc", "simhei.ttf", "simsun.ttc", "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:  # noqa: BLE001
            continue
    try:
        return ImageFont.load_default()
    except Exception:  # noqa: BLE001
        return None


def _pick_subject(shot, chars):
    """判断这一镜的「画面主体」是谁。

    过肩镜头里两个人都在 characters 里，但只有一张脸是主体。
    判据优先级：
        1. 单角色镜头 → 就是他
        2. 过肩 → 取 action_en / image_prompt 里第一个出现的角色名
        3. 特写 → 同上
        4. 其它多角色镜头 → 不归任何人的组（宁缺勿错）

    Returns:
        角色名 或 None
    """
    if not chars:
        return None
    if len(chars) == 1:
        return chars[0]

    shot_type = str(shot.get("shot_type") or "")
    if shot_type in ("过肩", "特写", "近景"):
        text = " ".join([
            str(shot.get("action_en") or ""),
            str(shot.get("image_prompt") or ""),
        ])
        # 谁先出现，谁就是主体
        best = None
        best_pos = len(text) + 1
        for name in chars:
            pos = text.find(name)
            if pos >= 0 and pos < best_pos:
                best_pos = pos
                best = name
        if best:
            return best
        # 提示里找不到名字（action_en 是英文，用的是 he/she），
        # 就退回第一个角色——过肩镜头通常是「拍第二个人」
        return chars[0] if shot_type != "过肩" else (
            chars[1] if len(chars) > 1 else chars[0])

    # 双人/全景等多角色镜头：不归个人组
    return None


def build_grid(items, out_path, cols=_GRID, rows=_GRID, title=""):
    """把若干张图拼成网格。

    Args:
        items:    [{"path": Path, "label": "镜05"}, ...]
        out_path: 输出文件
        cols:     每行几张
        rows:     最多几行（超出会被截断）
        title:    顶部标题（可空）

    Returns:
        Path 或 None
    """
    if Image is None:
        return None

    items = [it for it in (items or []) if it.get("path")
             and Path(it["path"]).exists()]
    if not items:
        return None

    max_n = int(cols) * int(rows)
    items = items[:max_n]

    tw, th = _THUMB
    cell_h = th + _LABEL_H
    pad = 8
    title_h = 44 if title else 0

    grid_w = cols * tw + (cols + 1) * pad
    grid_h = title_h + rows * cell_h + (rows + 1) * pad

    canvas = Image.new("RGB", (grid_w, grid_h), _BG)
    draw = ImageDraw.Draw(canvas)
    font = _font(16)
    title_font = _font(22)

    if title and title_font is not None:
        try:
            draw.text((pad, 12), title, fill=(20, 20, 20), font=title_font)
        except Exception:  # noqa: BLE001
            pass

    for i, it in enumerate(items):
        r, c = divmod(i, cols)
        x = pad + c * (tw + pad)
        y = title_h + pad + r * (cell_h + pad)

        # 图片
        try:
            im = Image.open(it["path"]).convert("RGB")
            # 按比例缩放到填满目标框（居中裁剪）
            scale = max(tw / im.width, th / im.height)
            nw, nh = int(im.width * scale), int(im.height * scale)
            im = im.resize((nw, nh), Image.LANCZOS)
            left = (nw - tw) // 2
            top = (nh - th) // 2
            im = im.crop((left, top, left + tw, top + th))
            canvas.paste(im, (x, y))
        except Exception:  # noqa: BLE001
            draw.rectangle([x, y, x + tw, y + th], fill=(230, 230, 230))

        # 标签条
        draw.rectangle([x, y + th, x + tw, y + th + _LABEL_H],
                       fill=_LABEL_BG)
        if font is not None:
            try:
                draw.text((x + 8, y + th + 4), str(it.get("label", "")),
                          fill=_LABEL_FG, font=font)
            except Exception:  # noqa: BLE001
                pass

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        canvas.save(out, quality=90)
    except Exception:  # noqa: BLE001
        return None
    return out


def build_character_sheets(chapter_dir, script, per_sheet=9, out_dir=None):
    """按角色给一集的所有镜头做九宫格。

    Args:
        chapter_dir: 集目录
        script:      剧本 dict（要有 shots，每镜带 characters 和 index）
        per_sheet:   每张拼几镜（默认 9 = 3×3）
        out_dir:     输出目录，默认 chapter_dir/巡检

    Returns:
        {"月白": [Path, Path], "林越": [Path]}   每个角色可能多张（镜头超 9）
    """
    chapter_dir = Path(chapter_dir)
    out_dir = Path(out_dir) if out_dir else (chapter_dir / "巡检")
    out_dir.mkdir(parents=True, exist_ok=True)

    img_dirs = [chapter_dir / "images_v2", chapter_dir / "images"]

    groups = {}
    for s in (script.get("shots") or []):
        idx = int(s.get("index") or 0)
        if not idx:
            continue
        # 找图
        found = None
        for d in img_dirs:
            for cand in (d / (f"shot_{idx:02d}.png"),
                         d / (f"shot_{idx:03d}.png")):
                if cand.exists():
                    found = cand
                    break
            if found:
                break
        if not found:
            continue

        chars = s.get("characters") or []
        if isinstance(chars, str):
            chars = [c.strip() for c in chars.split(",") if c.strip()]

        # 按「画面主体」分组，而不是按 characters。
        # 过肩/双人镜头里两个角色都在 characters 里，
        # 但画面主体只有一个——全按 characters 分会让
        # 「月白组」里混进一堆林越的大脸，看起来像标注错了。
        subject = _pick_subject(s, chars)
        if subject:
            groups.setdefault(subject, []).append({
                "path": found,
                "label": f"镜{idx:02d}",
            })

    result = {}
    cols = rows = int(round(per_sheet ** 0.5))
    for name, items in groups.items():
        if len(items) < 2:
            continue
        pages = []
        for p in range(0, len(items), per_sheet):
            chunk = items[p:p + per_sheet]
            part = "" if len(items) <= per_sheet else (
                f"_{p // per_sheet + 1}")
            out = out_dir / (f"{name}_巡检{part}.png")
            made = build_grid(
                chunk, out, cols=cols, rows=rows,
                title=f"{name} · {len(items)} 镜（第 {p // per_sheet + 1} 张）"
                if len(items) > per_sheet else f"{name} · {len(items)} 镜")
            if made:
                pages.append(made)
        if pages:
            result[name] = pages

    return result
