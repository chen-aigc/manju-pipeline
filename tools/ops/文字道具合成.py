# -*- coding: utf-8 -*-
"""文字道具合成 v2：把任意中文「像手写一样」贴到图片的纸上。

第一版的问题（肉眼可见）：字太规整、边缘太干净，像贴上去的印刷字。
v2 针对「像贴上去」这条做了五处改进：

    ① 字体      优先用开源手写体（马善政毛笔楷书 / 霞鹜文楷），不是印刷楷体
    ② 字形      逐字随机旋转/缩放/基线浮动/字距抖动，模拟手写节奏
    ③ 墨色      从原图墨迹采样真实颜色（而不是固定蓝），逐字微调
    ④ 纸面融合  墨迹 alpha 乘以纸面高频纹理（墨跟着纸纤维走）
    ⑤ 光学      轻微模糊 + 随纸张褶皱的平滑形变，匹配镜头景深

用法：
    # 换台词（最常用）：擦掉旧字，在同样位置写新字
    python tools\\ops\\文字道具合成.py --bg 写实_03_纸条.png --text 明天老地方见 --from-ocr --out out.png

    # 手动指定纸面四点
    python tools\\ops\\文字道具合成.py --bg x.png --text 你好 --quad "x1,y1; x2,y2; x3,y3; x4,y4" --out out.png
"""
import argparse
import json
import random
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]

# 手写体优先；找不到再退印刷楷体
FONT_CANDIDATES = [
    # 志莽行书：随性连笔，最接近「随手拿笔写」的观感
    ROOT / "_tools" / "fonts" / "ZhiMangXing.ttf",
    # 龙藏：细笔行楷，适合毛笔/钢笔风
    ROOT / "_tools" / "fonts" / "LongCang.ttf",
    # 马善政：毛笔楷书，适合书写感更强的场景
    ROOT / "_tools" / "fonts" / "MaShanZheng.ttf",
    ROOT / "_tools" / "fonts" / "LXGW-ghfast.ttf",
    Path(r"C:\Windows\Fonts\simkai.ttf"),
]


def imread_unicode(path):
    """读图：cv2.imread 不支持中文路径，用 fromfile + imdecode 绕开。"""
    data = np.fromfile(str(path), dtype=np.uint8)
    if data.size == 0:
        return None
    return cv2.imdecode(data, cv2.IMREAD_COLOR)


def imwrite_unicode(path, img_bgr):
    """写图：同上，中文路径走 imencode + tofile。"""
    ok, buf = cv2.imencode(Path(path).suffix, img_bgr)
    if not ok:
        raise SystemExit("写图失败：" + str(path))
    buf.tofile(str(path))


def order_points(pts):
    """把四个点排成 左上、右上、右下、左下（透视变换要求固定顺序）。"""
    pts = np.array(pts, dtype="float32")
    s = pts.sum(axis=1)
    d = np.diff(pts, axis=1).ravel()
    return np.array([pts[np.argmin(s)], pts[np.argmin(d)],
                     pts[np.argmax(s)], pts[np.argmax(d)]], dtype="float32")


def auto_quad(bg_bgr):
    """自动找纸面：明亮区域里最大的四边形（亮背景上容易失败，失败请用 --quad）。"""
    gray = cv2.cvtColor(bg_bgr, cv2.COLOR_BGR2GRAY)
    thr = int(np.percentile(gray, 80))
    mask = (gray > thr).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    h, w = gray.shape
    for c in sorted(contours, key=cv2.contourArea, reverse=True)[:8]:
        if cv2.contourArea(c) < 0.03 * w * h:
            continue
        peri = cv2.arcLength(c, True)
        for eps in (0.02, 0.04, 0.06):
            approx = cv2.approxPolyDP(c, eps * peri, True)
            if len(approx) == 4:
                return order_points([p[0] for p in approx])
    return None


def parse_quad(text):
    pts = []
    for chunk in str(text).replace("；", ";").split(";"):
        chunk = chunk.strip()
        if not chunk:
            continue
        x, y = chunk.replace("，", ",").split(",")
        pts.append((float(x), float(y)))
    if len(pts) != 4:
        raise SystemExit("--quad 需要 4 个点，如 \"x1,y1; x2,y2; x3,y3; x4,y4\"")
    return order_points(pts)


def load_font(path, size):
    cands = ([Path(path)] if path else []) + FONT_CANDIDATES
    for cand in cands:
        if cand and Path(cand).exists():
            try:
                return ImageFont.truetype(str(cand), size)
            except Exception:  # noqa: BLE001
                continue
    raise SystemExit("找不到可用字体，用 --font 指定 ttf/ttc")


def quads_from_ocr(bg_bgr):
    """OCR 原始结果（返回 (整体包围四边形, 文本框列表, 识别文字)）。"""
    from rapidocr_onnxruntime import RapidOCR

    tmp = Path("logs") / "_ocr_tmp.png"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    imwrite_unicode(str(tmp), bg_bgr)
    res, _ = RapidOCR()(str(tmp))
    if not res:
        return None, [], ""
    boxes, texts = [], []
    for box, text, _score in res:
        boxes.append(np.array(box, dtype="float32"))
        texts.append(text)
    # 面积最大的框当作主台词
    best = max(boxes, key=lambda b: abs(cv2.contourArea(b)))
    return order_points(best), boxes, "".join(texts)


def erase_text(bg_bgr, boxes):
    """擦掉原有文字：OCR 框做 mask，inpaint 用周围纸纹填补。"""
    if not boxes:
        return bg_bgr
    mask = np.zeros(bg_bgr.shape[:2], dtype=np.uint8)
    for b in boxes:
        cv2.fillPoly(mask, [b.astype(np.int32)], 255)
    mask = cv2.dilate(mask, np.ones((9, 9), np.uint8), iterations=1)
    return cv2.inpaint(bg_bgr, mask, 7, cv2.INPAINT_TELEA)


def sample_ink_color(bg_bgr, box):
    """从原图墨迹里采样真实墨色：取框内最暗的一批像素的中位数。"""
    x0 = int(max(0, box[:, 0].min()))
    x1 = int(min(bg_bgr.shape[1], box[:, 0].max()))
    y0 = int(max(0, box[:, 1].min()))
    y1 = int(min(bg_bgr.shape[0], box[:, 1].max()))
    crop = bg_bgr[y0:y1, x0:x1]
    if crop.size == 0:
        return (110, 60, 45)             # 兜底：蓝紫墨
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    paper = float(np.median(gray[gray > np.percentile(gray, 60)]))
    # 比纸面暗 30 以上的才算墨（避免采到阴影/边缘）
    sel_mask = gray < (paper - 30)
    if sel_mask.sum() < 40:
        sel_mask = gray <= np.percentile(gray, 5)
    sel = crop[sel_mask]
    if len(sel) == 0:
        return (110, 60, 45)
    b, g, r = (float(v) for v in np.median(sel, axis=0))
    # 灰黑色墨在暗光下会采样成近黑；保留原笔迹的冷调（蓝紫），避免看起来像打印黑字
    if max(b, g, r) - min(b, g, r) < 20:
        # 采样成近黑（暗光/压缩）：往蓝紫方向拉，接近原笔迹的观感
        b = min(255, b * 0.55 + 120)
        g = min(255, g * 0.55 + 45)
        r = min(255, r * 0.55 + 55)
    return (int(min(255, b)), int(min(255, g)), int(min(255, r)))


def _char_canvas(ch, font, size):
    """单字渲染成小 canvas（白字黑底），返回 (canvas, 内容包围框)。"""
    box = int(size * 2.2)
    img = Image.new("L", (box, box), 0)
    d = ImageDraw.Draw(img)
    d.text((box // 2, box // 2), ch, font=font, fill=255, anchor="mm")
    arr = np.array(img)
    ys, xs = np.where(arr > 8)
    if len(xs) == 0:
        return arr, None
    return arr, (xs.min(), ys.min(), xs.max(), ys.max())


def handwrite_mask(text, quad, font_path, seed=0, line_hint=None, jitter=1.0):
    """把文字渲染成「贴合四边形的 alpha 蒙版」（带手写节奏）。

    line_hint: (宽, 高, 原文字数) —— 用原台词的字数推算手写字距，
               让新字的节奏和原手写一致，而不是均匀铺满。
    """
    rnd = random.Random(seed)
    tl, tr, br, bl = quad
    w = int(max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl)))
    h = int(max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr)))
    w, h = max(w, 24), max(h, 24)

    chars = [c for c in str(text) if c.strip()]
    if not chars:
        return np.zeros((h, w), dtype=np.float32), (w, h)

    # 字高按行高 78% 估计；字宽再按原手写节奏（原字数多则字小）
    font_size = int(h * 0.78)
    if line_hint:
        hw, hh, old_n = line_hint
        if old_n > 0:
            slot = hw / old_n
            # 字宽略大于字距，看起来才是连着的字而不是零散的点
            font_size = int(min(slot * 1.15, hh * 0.92))
    font_size = max(10, font_size)

    canvas = np.zeros((h, w), dtype=np.uint8)
    total = len(chars)
    # 原手写是「中间一小条」，不是铺满整张纸：按字距算出总宽再居中
    pitch = font_size * 1.12
    block_w = pitch * (total - 1) + font_size
    start_x = (w - block_w) / 2
    slots = [start_x + i * pitch + font_size / 2 for i in range(total)]
    base_y = h / 2

    for ch, cx in zip(chars, slots):
        size = int(font_size * (1.0 + rnd.uniform(-0.10, 0.08) * jitter))
        font = load_font(font_path, max(10, size))
        arr, bbox = _char_canvas(ch, font, max(10, size))
        if bbox is None:
            continue
        x0, y0, x1, y1 = bbox
        glyph = arr[y0:y1 + 1, x0:x1 + 1]
        ch_h, ch_w = glyph.shape
        # 逐字：轻微旋转、上下浮动、左右偏移
        pil = Image.fromarray(glyph)
        pil = pil.rotate(rnd.uniform(-4, 4) * jitter, resample=Image.BICUBIC, expand=True)
        glyph = np.array(pil)
        ch_h, ch_w = glyph.shape
        cx_i = int(cx + rnd.uniform(-0.03, 0.03) * w * jitter)
        cy_i = int(base_y + rnd.uniform(-0.08, 0.08) * h * jitter)
        px, py = cx_i - ch_w // 2, cy_i - ch_h // 2
        # 越界裁剪后贴入
        sx0, sy0 = max(0, -px), max(0, -py)
        dx0, dy0 = max(0, px), max(0, py)
        cw = min(ch_w - sx0, w - dx0)
        chh = min(ch_h - sy0, h - dy0)
        if cw <= 0 or chh <= 0:
            continue
        patch = glyph[sy0:sy0 + chh, sx0:sx0 + cw].astype(np.float32)
        alpha = 0.86 + rnd.uniform(-0.10, 0.10)      # 每字墨色浓淡不同
        canvas[dy0:dy0 + chh, dx0:dx0 + cw] = np.maximum(
            canvas[dy0:dy0 + chh, dx0:dx0 + cw],
            np.clip(patch * alpha, 0, 255).astype(np.uint8))

    mask = canvas.astype(np.float32) / 255.0
    return mask, (w, h)


def paper_texture(region_gray):
    """取纸面「高频纹理」（褶皱/纤维），返回值域 0~1。"""
    low = cv2.GaussianBlur(region_gray, (0, 0), 6)
    high = region_gray.astype(np.float32) - low.astype(np.float32)
    high = cv2.GaussianBlur(high, (3, 3), 0)
    # 归一到 0.75~1.15：让墨迹跟着纸的起伏变浓变淡
    return 0.95 + np.clip(high, -20, 20) / 80.0


def compose(bg_rgb, quad, mask_small, ink_rgb, strength=1.0, warp=1.0, seed=0):
    """把文字蒙版 warp 到纸面、按纸面光照/纹理混合，做出「长在纸上」的效果。"""
    h, w = bg_rgb.shape[:2]
    sw, sh = mask_small.shape[1], mask_small.shape[0]
    src = np.array([[0, 0], [sw, 0], [sw, sh], [0, sh]], dtype="float32")
    M = cv2.getPerspectiveTransform(src, quad.astype("float32"))
    alpha = cv2.warpPerspective(mask_small, M, (w, h), flags=cv2.INTER_LINEAR)

    # ① 随纸张褶皱做平滑形变（纸不是完全平的）
    if warp > 0:
        rnd = np.random.RandomState(seed)
        grid = rnd.randn(8, 8).astype(np.float32)
        dx = cv2.resize(grid, (w, h), interpolation=cv2.INTER_CUBIC) * warp * 1.5
        dy = cv2.resize(rnd.randn(8, 8).astype(np.float32), (w, h),
                        interpolation=cv2.INTER_CUBIC) * warp * 1.5
        xx, yy = np.meshgrid(np.arange(w), np.arange(h))
        alpha = cv2.remap(alpha, (xx + dx).astype(np.float32),
                          (yy + dy).astype(np.float32),
                          interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

    # ② 纸面光照 + 高频纹理：墨色跟着纸走
    gray = cv2.cvtColor(bg_rgb, cv2.COLOR_RGB2GRAY)
    lum = cv2.GaussianBlur(gray, (0, 0), 2).astype(np.float32) / 255.0
    tex = paper_texture(gray)
    alpha = np.clip(alpha * np.clip(lum, 0.05, 1.0) ** 0.25 * tex * strength, 0, 1)[..., None]

    ink = np.array(ink_rgb, dtype=np.float32) / 255.0
    base = bg_rgb.astype(np.float32) / 255.0
    # 用「墨/纸」比值做乘算：纸上亮处留下清晰笔迹，暗处自然变淡
    ratio = np.clip(ink[None, None, :] / np.clip(lum, 0.08, 1.0)[..., None], 0, 1)
    inked = base * ratio * 0.92
    out = base * (1 - alpha) + inked * alpha

    # ③ 镜头景深：轻微柔化，避免「像素级锐利」的贴图感
    out8 = np.clip(out * 255, 0, 255).astype(np.uint8)
    out8 = cv2.GaussianBlur(out8, (3, 3), 0.5)
    return out8


def draw_debug(img_rgb, quad):
    dbg = cv2.cvtColor(img_rgb.copy(), cv2.COLOR_RGB2BGR)
    cv2.polylines(dbg, [quad.astype(int)], True, (0, 0, 255), 3)
    return dbg


def main(argv=None):
    ap = argparse.ArgumentParser(description="文字道具合成（手写风）")
    ap.add_argument("--bg", required=True, help="背景图")
    ap.add_argument("--text", required=True, help="要写的文字")
    ap.add_argument("--out", required=True)
    ap.add_argument("--quad", default="", help="纸面四点；不给则自动/OCR 推断")
    ap.add_argument("--from-ocr", action="store_true", help="换台词：擦旧字 + 沿原字位置写")
    ap.add_argument("--scale", type=float, default=1.15, help="纸面比原文字框放大倍数")
    ap.add_argument("--font", default="", help="字体文件（默认手写体）")
    ap.add_argument("--ink", default="", help="墨色 #rrggbb；留空=从原图采样")
    ap.add_argument("--jitter", type=float, default=1.0)
    ap.add_argument("--warp", type=float, default=1.0, help="纸张褶皱形变强度（0=关）")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--debug", action="store_true")
    args = ap.parse_args(argv)

    bg = imread_unicode(args.bg)
    if bg is None:
        raise SystemExit("读不到背景图：" + args.bg)

    line_hint = None
    ink_bgr = None
    if args.quad:
        quad = parse_quad(args.quad)
    elif args.from_ocr:
        box, boxes, old_text = quads_from_ocr(bg)
        if box is None:
            raise SystemExit("OCR 没找到原文字，请用 --quad 手动指定")
        ink_bgr = sample_ink_color(bg, box)
        bg = erase_text(bg, boxes)
        center = box.mean(axis=0)
        quad = order_points([(center + (p - center) * args.scale) for p in box])
        line_hint = (int(np.linalg.norm(box[1] - box[0])),
                     int(np.linalg.norm(box[3] - box[0])), len(old_text))
    else:
        quad = auto_quad(bg)
        if quad is None:
            raise SystemExit("自动检测纸面失败，请用 --quad 或 --from-ocr")

    if args.ink:
        v = args.ink.lstrip("#")
        ink_bgr = (int(v[4:6], 16), int(v[2:4], 16), int(v[0:2], 16))
    elif ink_bgr is None:
        ink_bgr = (110, 60, 45)      # 兜底：蓝紫墨

    mask, size = handwrite_mask(args.text, quad, args.font, args.seed,
                                line_hint=line_hint, jitter=args.jitter)
    out_rgb = compose(cv2.cvtColor(bg, cv2.COLOR_BGR2RGB), quad, mask,
                      (ink_bgr[2], ink_bgr[1], ink_bgr[0]),
                      warp=args.warp, seed=args.seed)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(out_rgb).save(out_path)
    print("  ✅ 已合成：%s（文字 %r，区域 %dx%d，墨色 BGR=%s）"
          % (out_path, args.text, size[0], size[1], ink_bgr))
    print("     纸面四点：%s" % json.dumps(quad.astype(int).tolist()))
    if args.debug:
        dbg = out_path.with_name(out_path.stem + "_debug.png")
        imwrite_unicode(str(dbg), draw_debug(out_rgb, quad))
        print("     调试图：%s" % dbg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
