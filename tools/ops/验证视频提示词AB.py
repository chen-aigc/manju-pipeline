# -*- coding: utf-8 -*-
"""视频提示词 A/B 实测：旧提示词 vs 新提示词，看运动量差多少。

要回答的问题（花 ¥2 之前先说清楚）：
    「视频提示词接上之后，成片到底有没有动起来？」
    之前视频阶段只传一句静态画面描述（image_prompt_en），
    成片是「静帧 + 轻微晃动」；新逻辑拼「动作 + 运镜 + 环境动态 + 表情」。

设计（尽量公平）：
    · 同一张首帧图（真实分镜图 shot_18.png）
    · 同一个模型（seedance-2-0-mini，0.26 元/秒 —— 省钱且够看差别）
    · 同样 4 秒、同样尺寸
    · 只改提示词：A=旧（image_prompt_en） B=新（build_video_prompt）
    · 每条跑一次：4 秒 × 0.26 = ¥1.04，两条 ¥2.08

怎么量化「动起来」：
    · 帧间差均值（mean abs diff）：整个画面的运动量
    · 中心区域帧间差：人物主体动没动（边缘变化多是背景）
    · 首帧与输入图的相似度：确认没有画面漂移（这是新提示词要防的副作用）
    · 运动帧占比：有多少帧的差异超过阈值（判断是不是只在某几帧动一下）

为什么不用「肉眼看」当唯一标准：
    肉眼看视频容易受「镜头在动」误导。帧间差能把「整体位移」和
    「人物自身动作」分开量，这才是可复现的证据。
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, r"D:\deepseek文件区\manju\src")

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from manju import config  # noqa: E402
from manju.image_gen import zh_to_en  # noqa: E402
from manju.core.video_prompt import build_video_prompt  # noqa: E402

CH = Path(r"D:\deepseek文件区\manju\projects\断剑月白\chapter_001")
OUT = Path(r"D:\deepseek文件区\manju\_分析\视频提示词AB")
COMFY_FFMPEG = Path(r"D:\deepseek文件区\manju\.venv\Lib\site-packages"
                    r"\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v9.0.2.exe")
MODEL = "doubao-seedance-2-0-mini-260615"     # 0.26 元/秒
SECONDS = 4
SHOT_INDEX = 18                                # 动作最丰富的镜头之一


def load_img(p):
    b = np.fromfile(str(p), dtype=np.uint8)
    return cv2.imdecode(b, cv2.IMREAD_COLOR) if b.size else None


def video_frames(path, max_frames=60):
    """用 ffmpeg 把视频抽成帧（避免依赖 imageio 版本差异）。"""
    tmp = OUT / ("_frames_" + Path(path).stem)
    tmp.mkdir(parents=True, exist_ok=True)
    for old in tmp.glob("*.png"):
        old.unlink()
    cmd = [str(COMFY_FFMPEG), "-i", str(path),
           "-frames:v", str(max_frames), "-q:v", "2",
           str(tmp / "f%03d.png"), "-hide_banner", "-loglevel", "error", "-y"]
    subprocess.run(cmd, capture_output=True)
    return sorted(tmp.glob("f*.png"))


def motion_stats(video, first_frame_img):
    frames = video_frames(video)
    if len(frames) < 3:
        return None
    arrs = []
    for f in frames:
        im = load_img(f)
        if im is None:
            continue
        arrs.append(cv2.resize(im, (256, 456)).astype(np.float32))
    if len(arrs) < 3:
        return None

    diffs_all, diffs_center, first_diffs = [], [], []
    h, w = arrs[0].shape[:2]
    cy0, cy1 = int(h * 0.25), int(h * 0.75)
    cx0, cx1 = int(w * 0.25), int(w * 0.75)

    for i in range(1, len(arrs)):
        d = np.abs(arrs[i] - arrs[i - 1]).mean()
        diffs_all.append(d)
        dc = np.abs(arrs[i][cy0:cy1, cx0:cx1]
                    - arrs[i - 1][cy0:cy1, cx0:cx1]).mean()
        diffs_center.append(dc)
        first_diffs.append(np.abs(arrs[i] - arrs[0]).mean())

    # 首帧 vs 输入图：确认没把画面重画（新提示词的已知风险）
    ref = cv2.resize(first_frame_img, (256, 456)).astype(np.float32)
    drift = np.abs(arrs[0] - ref).mean()

    # 运动帧占比：帧间差超过 1.0 的帧数占比（阈值来自实际观测）
    moving = sum(1 for d in diffs_all if d > 1.0)

    return {
        "frames": len(arrs),
        "diff_all_mean": round(float(np.mean(diffs_all)), 3),
        "diff_all_max": round(float(np.max(diffs_all)), 3),
        "diff_center_mean": round(float(np.mean(diffs_center)), 3),
        "diff_center_max": round(float(np.max(diffs_center)), 3),
        "first_frame_drift": round(float(drift), 2),
        "moving_ratio": round(moving / max(1, len(diffs_all)), 2),
    }


def main():
    OUT.mkdir(parents=True, exist_ok=True)

    script = json.loads((CH / "script.json").read_text(encoding="utf-8"))
    shots = script.get("shots") or []
    shot = next((s for s in shots if int(s.get("index") or 0) == SHOT_INDEX), None)
    if shot is None:
        print("  ❌ 找不到 shot %d" % SHOT_INDEX)
        return 1

    img_path = CH / "images" / ("shot_%02d.png" % SHOT_INDEX)
    if not img_path.exists():
        cand = sorted((CH / "images").glob("shot_%02d.*" % SHOT_INDEX))
        if not cand:
            print("  ❌ 找不到首帧图 shot_%02d" % SHOT_INDEX)
            return 1
        img_path = cand[0]
    first = load_img(img_path)
    if first is None:
        print("  ❌ 首帧图读不出来")
        return 1

    old_prompt = str(shot.get("image_prompt_en") or "")
    new_prompt = build_video_prompt(shot, zh_to_en)

    print("=" * 70)
    print("  视频提示词 A/B 实测（真花钱，¥2 左右）")
    print("=" * 70)
    print("  镜头   : shot_%02d（%s / %s）"
          % (SHOT_INDEX, shot.get("shot_type"), shot.get("camera")))
    print("  首帧图 : %s" % img_path.name)
    print("  模型   : %s（%.2f 元/秒）" % (MODEL, 0.26))
    print("  时长   : %d 秒 × 2 条 = ¥%.2f" % (SECONDS, 0.26 * SECONDS * 2))
    print()
    print("  [A] 旧提示词（只有静态画面描述）:")
    print("      %s" % old_prompt[:200])
    print()
    print("  [B] 新提示词（动作+运镜+环境+表情）:")
    print("      %s" % new_prompt[:260])
    print()

    # 切到 mini 模型（省钱），其余保持配置
    config.JIMENG_MODEL = MODEL
    config.JIMENG_DURATION = SECONDS

    from manju.plugins.video.jimeng import JimengVideo

    vp = JimengVideo()
    ok, why = vp.check()
    print("  引擎检查: %s  %s" % (ok, str(why)[:110]))
    if not ok:
        return 1

    results = {}
    prompts = [("A_old", old_prompt), ("B_new", new_prompt)]
    for tag, prompt in prompts:
        out = OUT / ("%s.mp4" % tag)
        if out.exists():
            out.unlink()
        vp.config.update({"out_path": out, "shot_index": SHOT_INDEX})
        print()
        print("  生成 %s …（预计 60~120 秒）" % tag)
        t0 = time.time()
        try:
            vr = vp.generate(img_path, prompt, duration=SECONDS)
        except Exception as exc:  # noqa: BLE001
            print("     ❌ 失败: %r" % exc)
            continue
        dt = time.time() - t0
        real = getattr(vr, "duration", 0)
        print("     ✅ 完成 %.1f 秒，实际时长 %.1f 秒，花费 ¥%.2f"
              % (dt, real or 0, (vr.cost.yuan if vr.cost else 0)))
        if vr.path and Path(vr.path).exists():
            if Path(vr.path) != out:
                Path(vr.path).replace(out)
            st = motion_stats(out, first)
            results[tag] = {"elapsed": round(dt, 1), "video": str(out),
                            "stats": st}
            if st:
                print("     帧间差 全画面 %.2f / 中心区 %.2f / 运动帧占比 %.0f%%"
                      % (st["diff_all_mean"], st["diff_center_mean"],
                         st["moving_ratio"] * 100))

    # ---- 对比 ----
    print()
    print("=" * 70)
    print("  结果对比")
    print("=" * 70)
    if len(results) == 2:
        a = results["A_old"]["stats"]
        b = results["B_new"]["stats"]
        if a and b:
            rows = [
                ("全画面帧间差（均值）", a["diff_all_mean"], b["diff_all_mean"]),
                ("全画面帧间差（峰值）", a["diff_all_max"], b["diff_all_max"]),
                ("中心区帧间差（均值）", a["diff_center_mean"],
                 b["diff_center_mean"]),
                ("运动帧占比", a["moving_ratio"], b["moving_ratio"]),
                ("首帧漂移（越小越稳）", a["first_frame_drift"],
                 b["first_frame_drift"]),
            ]
            print("  %-22s %10s %10s %8s" % ("指标", "A 旧", "B 新", "变化"))
            for name, va, vb in rows:
                if name.startswith("首帧"):
                    mark = "（小更好）"
                    chg = "%+.2f" % (vb - va)
                else:
                    mark = ""
                    chg = "%+.2f" % (vb - va) if isinstance(va, float) else ""
                print("  %-22s %10s %10s %8s %s"
                      % (name, va, vb, chg, mark))
    else:
        print("  只跑成功 %d 条，无法对比" % len(results))

    (OUT / "result.json").write_text(json.dumps(results, ensure_ascii=False,
                                                indent=2), encoding="utf-8")
    print()
    print("  产物: %s" % OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
