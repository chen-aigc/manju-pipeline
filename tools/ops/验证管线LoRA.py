# -*- coding: utf-8 -*-
"""端到端验证：管线里开/关 LoRA，出图效果差别有多大。

为什么要走真实链路（image_gen.generate_one）而不是直接调 ComfyUI：
    要证明的是「开关接进管线了」，不是「ComfyUI 能挂 LoRA」。
    所以这里模拟管线的调用方式：set config → generate_one → 量相似度。

顺带验证「关」的那条路真的能跑通（旁路逻辑没让工作流崩）。
"""
import json
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, r"D:\deepseek文件区\manju\src")

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from manju import config, image_gen  # noqa: E402

OUT = Path(r"D:\train\verify_pipeline")
REF_DIR = Path(r"D:\deepseek文件区\manju\projects\断剑月白\chapter_001\chars_lib2\月白")

PROMPT = ("1girl, brown hair, low ponytail, indigo ribbon, "
          "beige cross-collar hanfu, wide sleeves, close-up, face focus, "
          "bamboo forest, soft light, best quality")
NEG = "lowres, bad anatomy, extra fingers, watermark, text, multiple views"


def load_img(path):
    buf = np.fromfile(str(path), dtype=np.uint8)
    return cv2.imdecode(buf, cv2.IMREAD_COLOR) if buf.size else None


def main():
    OUT.mkdir(parents=True, exist_ok=True)

    if not image_gen.is_alive():
        print("  ❌ ComfyUI 没启动（8188 不通）")
        return 1

    from insightface.app import FaceAnalysis

    app = FaceAnalysis(name="buffalo_l", providers=["CPUExecutionProvider"])
    app.prepare(ctx_id=-1, det_size=(640, 640))

    refs = []
    for f in sorted(REF_DIR.iterdir()):
        if f.suffix.lower() not in (".png", ".jpg", ".jpeg"):
            continue
        img = load_img(f)
        faces = app.get(img) if img is not None else []
        if faces:
            refs.append(faces[0].normed_embedding)
    if not refs:
        print("  ❌ 参考图没检出脸")
        return 1
    ref_mat = np.stack(refs)
    print("  参考图 %d 张" % len(refs))

    def run(tag, lora, strength=0.8, n=2):
        config.COMFY_LORA = lora
        config.COMFY_LORA_STRENGTH = strength
        label = lora or "关闭"
        print()
        print("  [%s] COMFY_LORA=%r 强度=%s" % (tag, label, strength))
        vals = []
        for i in range(n):
            seed = 7000 + i
            out = OUT / ("%s_%d.png" % (tag, i))
            t0 = time.time()
            try:
                path, used_seed, tries = image_gen.generate_one(
                    PROMPT, negative_prompt=NEG, seed=seed,
                    size=(512, 768), out_path=out, max_retry=2,
                    use_ref=False, require_head=True,
                )
            except Exception as exc:  # noqa: BLE001
                print("     ❌ 出图失败: %r" % exc)
                continue
            dt = time.time() - t0
            img = load_img(path)
            faces = app.get(img) if img is not None else []
            if not faces:
                print("     %-18s 没检出脸（%.1f 秒）" % (Path(path).name, dt))
                continue
            sim = float((ref_mat @ faces[0].normed_embedding).max())
            vals.append(sim)
            print("     %-18s 相似度 %.3f  （%.1f 秒, %d 次尝试）"
                  % (Path(path).name, sim, dt, tries))
        return vals

    off_vals = run("pipeline_off", "", 0.8)
    on_vals = run("pipeline_on", "yuebai_v1.safetensors", 0.85)

    def stat(v):
        if not v:
            return "（无数据）"
        a = np.array(v)
        return "平均 %.3f（%d 张）" % (a.mean(), len(v))

    print()
    print("=" * 62)
    print("  管线里的对比（ArcFace vs 角色参考图，越大越像）")
    print("=" * 62)
    print("  LoRA 关闭: %s" % stat(off_vals))
    print("  LoRA 开启: %s" % stat(on_vals))
    if off_vals and on_vals:
        print("  提升     : %+.3f" % (float(np.mean(on_vals))
                                      - float(np.mean(off_vals))))
    print()
    print("  参考：分镜图之间 0.32 ｜ 同角色参考图之间 0.71")

    # 恢复默认（不改用户配置）
    config.COMFY_LORA = ""
    config.COMFY_LORA_STRENGTH = 0.8
    (OUT / "result.json").write_text(json.dumps(
        {"off": off_vals, "on": on_vals}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
