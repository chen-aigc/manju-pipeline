# -*- coding: utf-8 -*-
"""准备 LoRA 训练集（月白角色）。

数据来源与筛选依据（2026-11-28 实测）：
    用 insightface ArcFace 算了同角色不同图的余弦相似度：
        chars_lib2/月白   8 张  最低 0.58 / 中位 0.71 / 最高 0.82   ← 用这批
        chars_lib/月白    6 张  最低 0.48 / 中位 0.65 / 最高 0.72   ← 偏散，不用
        分镜图 40 张      41 张 最低 -0.05 / 中位 0.32             ← 完全不同的人，绝对不用
    结论：只有 chars_lib2 那 8 张是「同一个人」，可以训；混进分镜图会训成平均脸。

为什么要做增强：
    8 张对 LoRA 偏少（一般 15~30 张起步）。这里用几何+色彩扰动扩到 ~32 张，
    目的不是造新内容，而是让模型多见几个「同一张脸的姿态/裁剪」，
    降低过拟合。增强强度刻意保守（不旋转大角度、不做强对比），
    避免把脸部结构搞歪 —— 训人脸最怕的就是把五官当噪点学走。

输出结构（sd-scripts 要求）：
    D:\\train\\dataset\\10_yuebai\\*.png       图片
    D:\\train\\dataset\\10_yuebai\\*.txt       同名 caption
    「10_」前缀是 sd-scripts 的 repeat 次数约定：10 次/轮
"""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

from PIL import Image, ImageEnhance

SRC = Path(r"D:\deepseek文件区\manju\projects\断剑月白\chapter_001\chars_lib2\月白")
OUT = Path(r"D:\train\dataset\10_yuebai")

TARGET_W, TARGET_H = 512, 768      # 竖构图，和项目出图比例接近
TRIGGER = "ybwoman"

# 角色主特征（来自 memory.json 的 appearance_en，去掉可能串到背景的词）
CHAR_TAGS = ("1girl, brown hair, low ponytail, indigo ribbon, "
             "brown eyes, beige cross-collar hanfu, wide sleeves, "
             "cloth sash, grey-blue skirt")

# 每张原图对应的视角描述（让模型学「同一个人不同视角」，而不是学背景）
VIEW_TAGS = {
    "01_front_half": "upper body, front view, looking at viewer",
    "02_front_full": "full body, front view, standing",
    "03_side": "side view, profile",
    "04_back": "from behind, back view",
    "05_look_down": "looking down, eyes lowered",
    "06_smile": "smiling, gentle expression, close-up",
    "07_closeup": "close-up, face focus",
    "08_wide_room": "full body, indoor, standing",
}


def center_crop_resize(img, w, h):
    """按目标比例居中裁剪再缩放 —— 不改脸的比例（拉伸会把脸拉变）。"""
    sw, sh = img.size
    target_ratio = w / h
    src_ratio = sw / sh
    if src_ratio > target_ratio:
        nw = int(sh * target_ratio)
        box = ((sw - nw) // 2, 0, (sw - nw) // 2 + nw, sh)
    else:
        nh = int(sw / target_ratio)
        top = max(0, int((sh - nh) * 0.35))      # 稍微偏上，保脸
        box = (0, top, sw, top + nh)
    return img.crop(box).resize((w, h), Image.LANCZOS)


def variants(img):
    """一张图 → 4 个变体。强度都控制在「脸不变形」的范围。"""
    out = [("orig", img)]

    # 1) 水平翻转：动漫角色左右对称性高，翻转能白拿一倍样本
    out.append(("flip", img.transpose(Image.FLIP_LEFT_RIGHT)))

    # 2) 轻微放大裁切（90%）：模拟不同景别
    w, h = img.size
    dw, dh = int(w * 0.05), int(h * 0.05)
    out.append(("crop", img.crop((dw, dh, w - dw, h - dh))
                .resize((w, h), Image.LANCZOS)))

    # 3) 亮度和饱和度各 ±8%：防止模型把「某一种打光」写死进角色
    v3 = ImageEnhance.Brightness(img).enhance(1.08)
    v3 = ImageEnhance.Color(v3).enhance(0.92)
    out.append(("bright", v3))

    return out


def main():
    if not SRC.is_dir():
        print("  ❌ 找不到源图目录：%s" % SRC)
        return 1

    files = sorted(f for f in SRC.iterdir()
                   if f.suffix.lower() in (".png", ".jpg", ".jpeg"))
    if not files:
        print("  ❌ 源目录没有图片")
        return 1

    OUT.mkdir(parents=True, exist_ok=True)
    # 清掉上次的残留，避免旧样本混进新训练
    for old in OUT.glob("*"):
        if old.is_file():
            old.unlink()

    total = 0
    for f in files:
        stem = f.stem
        view = VIEW_TAGS.get(stem, "portrait")
        caption = "%s, %s, %s" % (TRIGGER, CHAR_TAGS, view)

        img = Image.open(f).convert("RGB")
        img = center_crop_resize(img, TARGET_W, TARGET_H)

        for tag, v in variants(img):
            name = "%s_%s" % (stem, tag)
            v.save(OUT / ("%s.png" % name), "PNG")
            (OUT / ("%s.txt" % name)).write_text(caption, encoding="utf-8")
            total += 1

    # 写一份元信息，训练脚本和复盘都要看
    meta = {
        "trigger": TRIGGER,
        "base_caption": CHAR_TAGS,
        "source": str(SRC),
        "source_count": len(files),
        "output_count": total,
        "resolution": [TARGET_W, TARGET_H],
        "repeat": 10,
        "note": "只有 chars_lib2 这批（中位相似度 0.71）可训；分镜图（0.32）不能用",
    }
    (Path(r"D:\train\dataset") / "_meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    print("  ✅ 训练集就绪")
    print("     源图 %d 张 → 输出 %d 张（每张 4 个变体）" % (len(files), total))
    print("     分辨率 %dx%d / repeat 10 → 每轮 %d 步" % (TARGET_W, TARGET_H, total * 10))
    print("     触发词: %s" % TRIGGER)
    print("     目录: %s" % OUT)
    print()
    print("     样本清单（前 6 个）:")
    for f in sorted(OUT.glob("*.png"))[:6]:
        cap = (OUT / (f.stem + ".txt")).read_text(encoding="utf-8")
        print("       %-28s %s" % (f.name, cap[:80]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
