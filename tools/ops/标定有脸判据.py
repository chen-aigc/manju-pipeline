# -*- coding: utf-8 -*-
"""标定「有没有脸」的纯 PIL 判据（不依赖 cv2）。

背景：
    IP-Adapter 实测 6 张特写里，有 1 张完全崩成「没有脸」的头发/衣服糊块。
    现有检测抓不到：
        check_image  → True（方差够）
        head_is_cut  → False（没切头）
    结果这张废图能一路进视频。

为什么不直接用 cv2：
    环境里装了 opencv-python 5.1 和 opencv-python-headless 4.10 两个版本，
    cv2 模块来自 5.1，没有 CascadeClassifier，yunet onnx 也读不了。
    给别人用的包不该依赖这种脆弱环境 → 用 PIL 纯像素统计。

判据设计（动漫图，皮肤色范围比真人宽）：
    1. 只看中间 60% 宽、上部 55% 高（脸几乎不会长在别处）
    2. 皮肤像素：r>185 且 r>=g>=b 且 r-b 在 12..80 之间（排除纯白、排除灰色）
    3. 皮肤占比 > 阈值才算有脸

这个脚本把 8 张已知图的实际占比打出来，用来定阈值。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

OUT = Path(r"D:\deepseek文件区\manju\_comfy_out")

# 已知答案的样本（人工看过）
CASES = [
    ("正常（有脸）", "rate_00001_.png", True),
    ("崩掉（无脸）", "rate_00002_.png", False),
    ("侧脸（有脸）", "rate_00003_.png", True),
    ("发色变（有脸）", "rate_00004_.png", True),
    ("发色亮（有脸）", "rate_00005_.png", True),
    ("粉挑染（有脸）", "rate_00006_.png", True),
    ("定妆照全身（有脸）", "ref_00001_.png", True),
    ("中景（有脸）", "cmp_00002_.png", True),
    ("远景（脸很小）", "ipa_远景_00001_.png", True),
]


def skin_ratio(path, x_from=0.20, x_to=0.80, y_from=0.05, y_to=0.60):
    """返回 (皮肤占比, 图宽, 图高)。

    区域取中间 60% 宽、上部 55% 高 —— 动漫构图里人脸基本都在这一带。
    """
    from PIL import Image

    im = Image.open(path).convert("RGB")
    w, h = im.size
    box = (int(w * x_from), int(h * y_from), int(w * x_to), int(h * y_to))
    crop = im.crop(box)
    # 缩到最多 240 宽，省时间
    if crop.size[0] > 240:
        crop = crop.resize((240, int(crop.size[1] * 240 / crop.size[0])))
    px = list(crop.getdata())
    n = len(px) or 1
    skin = 0
    for r, g, b in px:
        # 动漫皮肤：亮、偏暖、r>=g>=b
        if r < 185:
            continue
        if not (r >= g >= b):
            continue
        d = r - b
        if 12 <= d <= 90:
            skin += 1
    return skin / n, w, h


def main():
    print("  皮肤占比标定（区域：中间 60% 宽 × 上部 55% 高）")
    print("  " + "-" * 58)
    print("  %-22s %-8s %-8s %s" % ("样本", "占比", "应有脸", "判定"))
    print("  " + "-" * 58)
    rows = []
    for label, fn, should_have in CASES:
        p = OUT / fn
        if not p.exists():
            print("  %-22s 缺文件" % label)
            continue
        ratio, w, h = skin_ratio(p)
        rows.append((ratio, label, should_have))
        print("  %-22s %-8.4f %-8s" % (label, ratio,
                                       "有" if should_have else "无"))

    print()
    if rows:
        with_face = [r for r, _, s in rows if s]
        without = [r for r, _, s in rows if not s]
        print("  有脸的样本占比范围: %.4f ~ %.4f" %
              (min(with_face), max(with_face)))
        if without:
            print("  无脸的样本占比:     %.4f" % max(without))
            lo, hi = max(without), min(with_face)
            if hi > lo:
                mid = (lo + hi) / 2
                print()
                print("  ✅ 可分：阈值取两者中点 %.4f" % mid)
            else:
                print()
                print("  ❌ 不可分：无脸样本的占比反而更高，判据要重设计")
    return 0


if __name__ == "__main__":
    sys.exit(main())
