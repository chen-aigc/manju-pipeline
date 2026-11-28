# -*- coding: utf-8 -*-
"""验证 LoRA 效果：训前 vs 训后，脸到底像不像（量化）。

为什么这么验证而不是「肉眼看像」：
    这个项目的痛点就是「跨镜换脸」。既然之前用 ArcFace 余弦距离量出来
    「分镜图 vs 角色参考图 中位 0.32」，那就用同一个指标量「LoRA 出图
    vs 角色参考图」—— 同一把尺子，可比。

做法：
    1. 用 diffusers 从本地 Counterfeit-V2.5 载入 SD1.5（不联网）
    2. 同样的 prompt / 同 seed 出两组图：
          A. 不加 LoRA（基线）
          B. 加载 yuebai_v1.safetensors（训后）
    3. 两组图都取第一张脸，和 8 张 chars_lib2/月白 参考图算最大余弦相似度
    4. 输出平均/中位，对比基线提升多少

为什么用 diffusers 而不是走 ComfyUI：
    ComfyUI 的 API 要走 workflow json，还得先起服务；这里只要验证
    LoRA 有没有学到脸，diffusers 直连更短、更可控。
"""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

import cv2
import numpy as np
import torch

BASE = Path(r"D:\ComfyUI\ComfyUI\models\checkpoints\Counterfeit-V2.5_fp16.safetensors")
LORA = Path(r"D:\train\output\yuebai_v1.safetensors")
REF_DIR = Path(r"D:\deepseek文件区\manju\projects\断剑月白\chapter_001\chars_lib2\月白")
OUT = Path(r"D:\train\verify")

TRIGGER_POSITIVE = ("ybwoman, 1girl, brown hair, low ponytail, indigo ribbon, "
                    "beige cross-collar hanfu, wide sleeves, upper body, "
                    "bamboo forest, soft light, best quality")
# 不带触发词的基线：只描述「一个古风少女」，看基础模型自己会出什么脸
BASELINE_POSITIVE = ("1girl, brown hair, low ponytail, indigo ribbon, "
                     "beige cross-collar hanfu, wide sleeves, upper body, "
                     "bamboo forest, soft light, best quality")
NEGATIVE = ("lowres, bad anatomy, extra fingers, watermark, text, "
            "multiple views, deformed face")


def load_img(path):
    buf = np.fromfile(str(path), dtype=np.uint8)
    return cv2.imdecode(buf, cv2.IMREAD_COLOR) if buf.size else None


def main():
    OUT.mkdir(parents=True, exist_ok=True)

    if not BASE.exists():
        print("  ❌ 找不到底模")
        return 1
    print("  ✅ 底模: %s" % BASE.name)
    print("  LoRA  : %s" % (LORA.name if LORA.exists() else "❌ 没有（只跑基线）"))

    # ---- 1. 载入 diffusers 管线（从单文件 safetensors）----
    from diffusers import StableDiffusionPipeline

    print("  载入 SD1.5 管线…（约 20~40 秒）")
    pipe = StableDiffusionPipeline.from_single_file(
        str(BASE),
        torch_dtype=torch.float16,
        safety_checker=None,
        requires_safety_checker=False,
    )
    pipe.to("cuda")
    pipe.set_progress_bar_config(disable=True)
    # 6 GB 卡：切分注意力，省显存
    try:
        pipe.enable_attention_slicing()
    except Exception:  # noqa: BLE001
        pass

    def gen(prompt, tag, n=3):
        imgs = []
        for i in range(n):
            g = torch.Generator(device="cuda").manual_seed(1000 + i)
            im = pipe(prompt=prompt, negative_prompt=NEGATIVE,
                      width=512, height=768, num_inference_steps=24,
                      guidance_scale=7.0, generator=g).images[0]
            p = OUT / ("%s_%d.png" % (tag, i))
            im.save(p)
            imgs.append(p)
            print("    出图 %s" % p.name)
        return imgs

    # ---- 2. 基线（不加 LoRA）----
    print()
    print("  [A] 基线（不加 LoRA）")
    base_imgs = gen(BASELINE_POSITIVE, "baseline")

    # ---- 3. 加 LoRA ----
    lora_imgs = []
    if LORA.exists():
        print()
        print("  [B] 加载 LoRA 后")
        pipe.load_lora_weights(str(LORA), adapter_name="yuebai")
        print("     LoRA 已加载")
        lora_imgs = gen(TRIGGER_POSITIVE, "lora")
        pipe.unload_lora_weights()
    else:
        print("  ⚠️ 没有 LoRA 文件，跳过 B 组")

    # ---- 4. 用 ArcFace 算与参考图的相似度 ----
    from insightface.app import FaceAnalysis

    app = FaceAnalysis(name="buffalo_l", providers=["CPUExecutionProvider"])
    app.prepare(ctx_id=-1, det_size=(640, 640))

    refs = []
    for f in sorted(REF_DIR.iterdir()):
        if f.suffix.lower() not in (".png", ".jpg", ".jpeg"):
            continue
        img = load_img(f)
        if img is None:
            continue
        faces = app.get(img)
        if faces:
            refs.append(faces[0].normed_embedding)
    print()
    print("  参考图 %d 张（chars_lib2/月白）" % len(refs))
    if not refs:
        print("  ❌ 参考图里没检出脸，无法比较")
        return 1

    ref_mat = np.stack(refs)

    def score(paths):
        vals = []
        for p in paths:
            img = load_img(p)
            faces = app.get(img) if img is not None else []
            if not faces:
                print("     %s: 没检出脸" % p.name)
                continue
            e = faces[0].normed_embedding
            sims = ref_mat @ e
            vals.append(float(sims.max()))
            print("     %-16s 最像参考图 %.3f" % (p.name, float(sims.max())))
        return vals

    print()
    print("  [A] 基线相似度:")
    a_vals = score(base_imgs)
    b_vals = score(lora_imgs) if lora_imgs else []

    def stat(vals):
        if not vals:
            return "（无数据）"
        arr = np.array(vals)
        return "平均 %.3f / 中位 %.3f / 最高 %.3f" % (
            arr.mean(), np.median(arr), arr.max())

    print()
    print("=" * 64)
    print("  结果（ArcFace 余弦，越大越像）")
    print("=" * 64)
    print("  基线（不加 LoRA）: %s" % stat(a_vals))
    if b_vals:
        print("  训后（加 LoRA）  : %s" % stat(b_vals))
        if a_vals:
            gain = float(np.mean(b_vals)) - float(np.mean(a_vals))
            print("  提升            : %+.3f" % gain)
    print()
    print("  参考口径：之前实测「分镜图 vs 角色参考图」中位 0.32")
    print("            「同角色不同参考图之间」中位 0.71")

    Path(OUT / "result.json").write_text(json.dumps({
        "baseline": a_vals, "lora": b_vals,
        "ref_count": len(refs),
        "baseline_stat": stat(a_vals),
        "lora_stat": stat(b_vals),
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
