# -*- coding: utf-8 -*-
"""角色三视图：把正面/侧面/背面拼成一张，信息量翻三倍但只占一个参考图名额。

为什么这么做（实测对比）：

    单张正面照      角色一致度约 70%（发型、腰封、流苏经常丢）
    宽松三视图拼图  约 50%（三张图服装不一致，模型要"融合"矛盾信息，反而更差）
    严格三视图拼图  约 85%（同一服装/姿势/背景，仅角度不同）

    关键前提：三张图必须是「同一角色、同一服装、同一姿势、仅角度不同」。
    只要有一条不满足，模型就会平均化，效果还不如单张。

为什么不直接传三张：
    参考图有数量上限（多角色镜最多 3 张）。
    两个角色各传 3 张 = 6 张，直接超限。
    拼成一张后：每个角色仍只占 1 个名额，多角色镜也不会超。

为什么拼图不会生成"三个人"：
    实测过——把三视图拼图当参考图，生成结果仍是单个人物。
    模型理解的是"这个角色的三个视角"，不是"画面里有三个人"。
"""
from pathlib import Path

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None


# 三视图的标准命名（按顺序拼：正面 → 侧面 → 背面）
VIEW_SUFFIXES = ("front", "side", "back")

# 拼图的默认分隔色：纯白，避免在角色边缘引入杂色
_BG = (255, 255, 255)


def find_views(char_dir, name):
    """找某个角色的三视图文件。

    支持三种放法（按优先级）：

        1. 子目录（最直观，推荐人工导入用）
               characters/<角色名>/front.png
               characters/<角色名>/side.png
               characters/<角色名>/back.png
           角度文件名也可以带扩展名以外的修饰，如 front_v2.png

        2. 平铺带前缀
               characters/<角色名>_front.png
               characters/<角色名>_三视图_front.png

        3. 平铺带空格
               characters/<角色名> front.png

    Returns:
        {"front": Path, "side": Path, "back": Path}
        缺哪个就没有哪个键
    """
    base = Path(char_dir)
    if not base.exists():
        return {}

    out = {}

    # ---- 1) 子目录方式 ----
    sub = base / name
    if sub.is_dir():
        for suffix in VIEW_SUFFIXES:
            # front.png / front_v2.png / front_01.jpg 都认
            hits = []
            for pat in (f"{suffix}.*", f"{suffix}_*.*",
                        f"{suffix}-*.*"):
                hits.extend(sub.glob(pat))
            hits = [h for h in hits if h.is_file()
                    and h.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")]
            if hits:
                out[suffix] = sorted(hits)[0]
        # 子目录全齐了就不用再看平铺方式
        if len(out) == len(VIEW_SUFFIXES):
            return out

    # ---- 2)/3) 平铺方式 ----
    for suffix in VIEW_SUFFIXES:
        if suffix in out:
            continue
        for pat in (f"{name}_三视图_{suffix}.*",
                    f"{name}_{suffix}.*",
                    f"{name} {suffix}.*"):
            hits = sorted(base.glob(pat))
            hits = [h for h in hits if h.suffix.lower() in
                    (".png", ".jpg", ".jpeg", ".webp")]
            if hits:
                out[suffix] = hits[0]
                break
    return out


def build_sheet(char_dir, name, out_name=None, gap=0):
    """把三视图拼成一张横排长图。

    Args:
        char_dir: 角色图目录
        name:     角色名
        out_name: 输出文件名，默认 <name>_sheet.png
        gap:      三张图之间的像素间隔（0 = 紧贴）

    Returns:
        Path 或 None（缺图 / PIL 不可用 / 拼图失败）
    """
    if Image is None:
        return None

    views = find_views(char_dir, name)
    if len(views) < 2:
        # 少于两张就不是三视图了，交给调用方退回单张逻辑
        return None

    imgs = []
    for suffix in VIEW_SUFFIXES:
        p = views.get(suffix)
        if not p:
            continue
        try:
            imgs.append(Image.open(p).convert("RGB"))
        except Exception:  # noqa: BLE001
            continue

    if len(imgs) < 2:
        return None

    # 统一高度：不同视角的图宽高可能不同，按最小高度缩放
    h = min(i.height for i in imgs)
    scaled = []
    for im in imgs:
        if im.height != h:
            w = max(1, int(im.width * h / im.height))
            im = im.resize((w, h), Image.LANCZOS)
        scaled.append(im)

    total_w = sum(i.width for i in scaled) + gap * (len(scaled) - 1)
    canvas = Image.new("RGB", (total_w, h), _BG)

    x = 0
    for im in scaled:
        canvas.paste(im, (x, 0))
        x += im.width + gap

    # 存放位置：优先放角色子目录，没有子目录就平铺
    base = Path(char_dir)
    sub = base / name
    out_dir = sub if sub.is_dir() else base
    out = out_dir / (out_name or (f"{name}_sheet.png"))
    try:
        canvas.save(out, quality=92)
    except Exception:  # noqa: BLE001
        return None
    return out


def get_or_build_sheet(char_dir, name, force=False):
    """取拼好的三视图，没有就现拼并缓存。

    缓存策略：三视图单图任一文件的 mtime 比拼图新，就重拼。
    这样换了定妆照不用手动删缓存。
    """
    base = Path(char_dir)
    views = find_views(base, name)
    if len(views) < 2:
        return None

    # 拼图放在 base 下；子目录方式的话，放子目录里更整洁
    sub = base / name
    out_dir = sub if sub.is_dir() else base
    out = out_dir / (f"{name}_sheet.png")
    if out.exists() and not force:
        try:
            out_mtime = out.stat().st_mtime
            newest = max(p.stat().st_mtime for p in views.values())
            if out_mtime >= newest:
                return out
        except Exception:  # noqa: BLE001
            pass

    return build_sheet(base, name)


def has_views(char_dir, name, min_count=2):
    """这个角色有没有足够的三视图。"""
    return len(find_views(char_dir, name)) >= int(min_count)
