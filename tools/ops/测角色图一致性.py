# -*- coding: utf-8 -*-
"""测「现有角色图」的脸够不够一致 —— 决定能不能拿来训 LoRA。

为什么要这个脚本：
    想训角色 LoRA，前提是训练集里的脸是**同一个人**。
    如果 8 张参考图之间的余弦相似度只有 0.3~0.5，训出来只会是一张「平均脸」，
    不会真的锁住角色 —— 那就白费几小时。

踩的坑（记一次）：
    cv2.imread() 在 Windows 上读不了**中文路径**，静默返回 None，
    表现就是「检测到 0 张脸」。必须用
        buf = np.fromfile(path, dtype=np.uint8)
        img = cv2.imdecode(buf, cv2.IMREAD_COLOR)
"""
import itertools
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

import cv2
import numpy as np
from insightface.app import FaceAnalysis


def load_img(path):
    """读图（兼容中文路径）。"""
    buf = np.fromfile(str(path), dtype=np.uint8)
    if buf.size == 0:
        return None
    return cv2.imdecode(buf, cv2.IMREAD_COLOR)


def main():
    root = Path(r"D:\deepseek文件区\manju\projects\断剑月白\chapter_001")
    app = FaceAnalysis(name="buffalo_l", providers=["CPUExecutionProvider"])
    app.prepare(ctx_id=-1, det_size=(640, 640))

    targets = []
    for lib in ("chars_lib", "chars_lib2"):
        for who in ("月白", "林越"):
            d = root / lib / who
            if d.is_dir():
                targets.append((f"{lib}/{who}", d))
    # 加上分镜图里能检出脸的
    targets.append(("images(全40镜)", root / "images"))

    for label, d in targets:
        embs = []
        for f in sorted(d.iterdir()):
            if f.suffix.lower() not in (".png", ".jpg", ".jpeg"):
                continue
            img = load_img(f)
            if img is None:
                print("  [读不到] %s" % f.name)
                continue
            faces = app.get(img)
            if faces:
                embs.append((f.name, faces[0].normed_embedding))

        if len(embs) < 2:
            print("  %-18s 只检出 %d 张脸，无法比较" % (label, len(embs)))
            continue

        sims = [float(np.dot(a[1], b[1]))
                for a, b in itertools.combinations(embs, 2)]
        sims.sort()
        print("  %-18s %2d 张有脸  相似度 最低 %.2f / 中位 %.2f / 最高 %.2f"
              % (label, len(embs), sims[0], sims[len(sims) // 2], sims[-1]))

        # 给出「最像的那张」，训练集的基准参考
        if len(embs) >= 3:
            avg = np.mean([e for _, e in embs], axis=0)
            avg /= (np.linalg.norm(avg) + 1e-9)
            scored = sorted(((float(np.dot(e, avg)), n) for n, e in embs),
                            reverse=True)
            top = [n for _, n in scored[:3]]
            floor = [n for s, n in scored if s < 0.45]
            print("  %-18s 最接近平均脸的: %s" % ("", ", ".join(top)))
            if floor:
                print("  %-18s 偏得远（<0.45）的: %s" % ("", ", ".join(floor[:6])))


if __name__ == "__main__":
    main()
