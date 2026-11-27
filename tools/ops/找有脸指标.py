# -*- coding: utf-8 -*-
"""找「有没有脸」的可分指标。

上一版用皮肤占比 → 不可分：崩掉那张（衣服是米白）占比 0.076，
比好几张正常图的 0.012 还高。

这轮同时算 5 个候选指标，看哪个能把「有脸/无脸」分开：
    1. skin      皮肤占比（上一版，已知失败）
    2. lstd      上部区域亮度标准差（脸有五官 → 局部反差大）
    3. dark      上部区域深色占比（眼睛/眉毛/头发轮廓）
    4. edge      Sobel 边缘密度（五官轮廓）
    5. skindark  皮肤像素周围（膨胀 5px）的深色占比
                 —— 脸 = 一大片皮肤 + 里面嵌着深色的眼睛

判据要能过「崩掉那张」这一关：它必须被判成无脸。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

OUT = Path(r"D:\deepseek文件区\manju\_comfy_out")

CASES = [
    ("正常", "rate_00001_.png", True),
    ("崩掉", "rate_00002_.png", False),
    ("侧脸", "rate_00003_.png", True),
    ("发色变", "rate_00004_.png", True),
    ("发色亮", "rate_00005_.png", True),
    ("粉挑染", "rate_00006_.png", True),
    ("定妆照全身", "ref_00001_.png", True),
    ("中景", "cmp_00002_.png", True),
    ("远景", "ipa_远景_00001_.png", True),
]


def is_skin(r, g, b):
    if r < 185:
        return False
    if not (r >= g >= b):
        return False
    return 12 <= (r - b) <= 90


def is_dark(r, g, b):
    return r < 90 and g < 90 and b < 100


def metrics(path, x_from=0.15, x_to=0.85, y_from=0.03, y_to=0.62):
    from PIL import Image

    im = Image.open(path).convert("RGB")
    w, h = im.size
    crop = im.crop((int(w * x_from), int(h * y_from),
                    int(w * x_to), int(h * y_to)))
    # 统一到宽 200，控制耗时
    if crop.size[0] > 200:
        crop = crop.resize((200, int(crop.size[1] * 200 / crop.size[0])))

    cw, ch = crop.size
    px = crop.load()
    n = cw * ch
    skin = dark = 0
    lums = []
    skin_mask = [[False] * cw for _ in range(ch)]
    for y in range(ch):
        for x in range(cw):
            r, g, b = px[x, y]
            lums.append(0.299 * r + 0.587 * g + 0.114 * b)
            if is_skin(r, g, b):
                skin += 1
                skin_mask[y][x] = True
            if is_dark(r, g, b):
                dark += 1

    mean = sum(lums) / n
    lstd = (sum((v - mean) ** 2 for v in lums) / n) ** 0.5

    # Sobel 边缘密度
    def L(x, y):
        x = min(max(x, 0), cw - 1)
        y = min(max(y, 0), ch - 1)
        r, g, b = px[x, y]
        return 0.299 * r + 0.587 * g + 0.114 * b

    edges = 0
    step = 2
    area = 0
    for y in range(1, ch - 1, step):
        for x in range(1, cw - 1, step):
            gx = (L(x + 1, y - 1) + 2 * L(x + 1, y) + L(x + 1, y + 1)
                  - L(x - 1, y - 1) - 2 * L(x - 1, y) - L(x - 1, y + 1))
            gy = (L(x - 1, y + 1) + 2 * L(x, y + 1) + L(x + 1, y + 1)
                  - L(x - 1, y - 1) - 2 * L(x, y - 1) - L(x + 1, y - 1))
            if (gx * gx + gy * gy) ** 0.5 > 60:
                edges += 1
            area += 1

    # 皮肤附近 5px 内的深色占比（眼睛嵌在脸里）
    near_skin_dark = 0
    skin_near = 0
    rad = 5
    for y in range(ch):
        for x in range(cw):
            if not skin_mask[y][x]:
                continue
            skin_near += 1
            found = False
            for dy in range(-rad, rad + 1):
                yy = y + dy
                if yy < 0 or yy >= ch:
                    continue
                for dx in range(-rad, rad + 1):
                    xx = x + dx
                    if xx < 0 or xx >= cw:
                        continue
                    if not skin_mask[yy][xx]:
                        r, g, b = px[xx, yy]
                        if is_dark(r, g, b):
                            found = True
                            break
                if found:
                    break
            if found:
                near_skin_dark += 1

    return {
        "skin": skin / n,
        "lstd": lstd,
        "dark": dark / n,
        "edge": edges / max(1, area),
        "skindark": near_skin_dark / max(1, skin_near),
    }


def main():
    keys = ["skin", "lstd", "dark", "edge", "skindark"]
    rows = []
    print("  %-12s %-7s %s" % ("样本", "有脸",
                               "  ".join("%9s" % k for k in keys)))
    print("  " + "-" * 76)
    for label, fn, should in CASES:
        p = OUT / fn
        if not p.exists():
            continue
        m = metrics(p)
        rows.append((label, should, m))
        print("  %-12s %-7s %s" % (label, "有" if should else "无",
                                   "  ".join("%9.4f" % m[k] for k in keys)))

    print()
    print("  " + "=" * 76)
    print("  各指标可分性（有脸最小值 vs 无脸值，需要 有脸min > 无脸max）")
    print("  " + "=" * 76)
    for k in keys:
        with_v = [m[k] for _, s, m in rows if s]
        without = [m[k] for _, s, m in rows if not s]
        if not without:
            continue
        lo = min(with_v)
        hi = max(without)
        ok = lo > hi
        print("  %-10s 有脸最小 %.4f   无脸最大 %.4f   %s"
              % (k, lo, hi, "✅ 可分" if ok else "❌ 不可分"))
        if ok:
            print("             → 阈值取 %.4f" % ((lo + hi) / 2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
