# -*- coding: utf-8 -*-
"""用管线自带的 face_memory 量化 IP-Adapter 角色一致性。

face_memory.py 里已经有：
    faces_in(path)        → 图里所有人脸的特征向量
    cosine(a, b)          → 余弦相似度
    FaceIdentityMemory.check()  → 按阈值判 warn/fail

所以「一致性好不好」不用肉眼看，可以算数：
    拿定妆照的脸当基准，和每张镜头的脸算余弦相似度。
    同一角色一般 0.5 以上，不同角色 0.2~0.3。

同时它还能回答另一个问题：
    那张崩掉的图（没有脸）—— faces_in 会不会返回空？
    如果返回空，说明「无脸检测」根本不需要另写，管线里就有。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"D:\deepseek文件区\manju\src")

OUT = Path(r"D:\deepseek文件区\manju\_comfy_out")

# (标签, 文件名, 是否应该有脸)
SAMPLES = [
    ("参考-定妆照", "ref_00001_.png", True),
    ("特写-1(正常)", "rate_00001_.png", True),
    ("特写-2(崩)", "rate_00002_.png", False),
    ("特写-3(侧脸)", "rate_00003_.png", True),
    ("特写-4(发色变)", "rate_00004_.png", True),
    ("特写-5(发色亮)", "rate_00005_.png", True),
    ("特写-6(粉挑染)", "rate_00006_.png", True),
    ("中景-A", "cmp_00002_.png", True),
    ("中景-B头部参考", "cmp_00004_.png", True),
    ("远景-长街", "ipa_远景_00001_.png", True),
]


def main():
    from manju.core import face_memory

    print("  insightface 可用:", face_memory.available())
    print()

    ref_faces = None
    rows = []
    for label, fn, should in SAMPLES:
        p = OUT / fn
        if not p.exists():
            print("  %-16s 缺文件" % label)
            continue
        try:
            faces = face_memory.faces_in(p)
        except Exception as exc:  # noqa: BLE001
            print("  %-16s ❌ 检测失败: %r" % (label, exc))
            continue
        n = len(faces)
        if label.startswith("参考"):
            ref_faces = faces
        sim = None
        if ref_faces and faces:
            # faces_in 返回 [{"vec": [...], "bbox": ..., "det_score": ...}, ...]
            # 按面积从大到小排，取最大的那张脸
            ref_vec = ref_faces[0]["vec"]
            sim = max(face_memory.cosine(ref_vec, f["vec"]) for f in faces)
        rows.append((label, n, should, sim))

    print("  %-18s %-8s %-8s %s" % ("样本", "人脸数", "应有脸", "与参考相似度"))
    print("  " + "-" * 56)
    for label, n, should, sim in rows:
        flag = ""
        if should and n == 0:
            flag = "  ← 该有脸但没检出"
        if not should and n > 0:
            flag = "  ← 不该有脸但检出"
        sim_s = ("%.3f" % sim) if sim is not None else "—"
        print("  %-18s %-8d %-8s %-10s%s"
              % (label, n, "有" if should else "无", sim_s, flag))

    print()
    sims = [s for lab, _n, sh, s in rows
            if sh and s is not None and not lab.startswith("参考")]
    if sims:
        sims_sorted = sorted(sims, reverse=True)
        print("  与参考的相似度：最高 %.3f  最低 %.3f  中位 %.3f"
              % (sims_sorted[0], sims_sorted[-1],
                 sims_sorted[len(sims_sorted) // 2]))
        # 管线里的判据：warn=0.45, fail=0.32
        ok = [s for s in sims if s >= 0.45]
        warn = [s for s in sims if 0.32 <= s < 0.45]
        bad = [s for s in sims if s < 0.32]
        print("  按管线判据（>=0.45 合格 / 0.32~0.45 警告 / <0.32 不合格）：")
        print("    合格 %d 张 / 警告 %d 张 / 不合格 %d 张（共 %d 张）"
              % (len(ok), len(warn), len(bad), len(sims)))

    missing = [lab for lab, n, sh, _ in rows if sh and n == 0]
    if missing:
        print()
        print("  ⚠️ 该有脸但没检出: %s" % ", ".join(missing))
        print("     说明 face_memory.faces_in 天然就能当「无脸检测」用")
    return 0


if __name__ == "__main__":
    sys.exit(main())
