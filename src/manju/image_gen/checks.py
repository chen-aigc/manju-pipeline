# -*- coding: utf-8 -*-
"""出图后的质检：切头检测、图片有效性。

为什么要单独一层：模型经常给出「头被裁掉」的画面，
这类问题不检测就会一路带进成片。检测逻辑和生成逻辑分开，
也方便以后换模型时单独调阈值。"""
from pathlib import Path

from .. import config


def check_image(path, min_var=None):
    """返回 (ok, reason)。"""
    path = Path(path)
    if not path.exists() or path.stat().st_size < 1024:
        return False, "文件不存在或过小"

    try:
        from PIL import Image
        import numpy as np  # 可能没装，退化为手算
    except Exception:  # noqa: BLE001
        try:
            from PIL import Image
            img = Image.open(path).convert("L")
            img.thumbnail((128, 128))
            px = list(img.getdata())
            n = len(px)
            mean = sum(px) / max(1, n)
            var = sum((p - mean) ** 2 for p in px) / max(1, n)
            thr = min_var if min_var is not None else config.IMAGE_QUALITY_MIN_VAR
            if var < thr:
                return False, f"画面过于平坦（方差 {var:.0f} < {thr:.0f}）"
            return True, ""
        except Exception as exc:  # noqa: BLE001
            return False, f"无法读取图片：{exc!r}"

    try:
        from PIL import Image
        import numpy as np
        img = Image.open(path).convert("L")
        arr = np.asarray(img, dtype="float32")
        var = float(arr.var())
        mean = float(arr.mean())
        if mean < 10:
            return False, f"整体过暗（均值 {mean:.0f}）"
        if mean > 248:
            return False, f"整体过亮（均值 {mean:.0f}）"
        thr = min_var if min_var is not None else config.IMAGE_QUALITY_MIN_VAR
        if var < thr:
            return False, f"画面过于平坦（方差 {var:.0f} < {thr:.0f}）"
        return True, ""
    except Exception as exc:  # noqa: BLE001
        return False, f"质检失败：{exc!r}"

# --------------------------------------------------------------------------
# 质检
# --------------------------------------------------------------------------
def head_is_cut(path, band=0.06, skin_thr=0.18, dark_thr=0.45):
    """检测图片顶部是否被切头（改进版，降低误判）。

    旧版只看顶部 6% 横条，把「深色树枝/废墟」误当成头发，
    导致大量正常图被判切头 → 无谓重试 → 换 seed → 换脸。

    新版三条同时成立才算切头：
        1. 只看中间 50% 宽度（人头一般在中间）
        2. 顶部两段都偏深（头发有连续性，树枝通常不连续）
        3. 或顶部中间出现明显肤色（脸顶被切）

    返回 (cut, 说明)
    """
    try:
        from PIL import Image
    except Exception:  # noqa: BLE001
        return False, ""

    try:
        im = Image.open(path).convert("RGB")
        w, h = im.size

        # 中间 50% 宽度
        x0, x1 = int(w * 0.25), int(w * 0.75)
        b1_h = max(2, int(h * band))          # 顶部 0~6%
        b2_h = max(2, int(h * band * 2))      # 第二段 6%~18%

        def ratios(y0, y1):
            crop = im.crop((x0, y0, x1, y1))
            px = list(crop.getdata())
            n = len(px) or 1
            skin = dark = 0
            for (r, g, b) in px:
                if r > 150 and 95 < g < 205 and 80 < b < 190 and r > g > b:
                    skin += 1
                if r < 70 and g < 70 and b < 80:
                    dark += 1
            return skin / n, dark / n

        skin1, dark1 = ratios(0, b1_h)
        skin2, dark2 = ratios(b1_h, b1_h + b2_h)

        # 顶部中间明显肤色 → 脸被切
        if skin1 >= 0.30:
            return True, f"顶部中间肤色 {skin1 * 100:.0f}%"

        # 两段都深色 → 头发占满顶部
        if dark1 >= 0.62 and dark2 >= 0.45:
            return True, f"顶部连续深色（{dark1 * 100:.0f}%/{dark2 * 100:.0f}%）"

        return False, ""
    except Exception:  # noqa: BLE001
        return False, ""
