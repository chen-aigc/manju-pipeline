# -*- coding: utf-8 -*-
"""LoRA 强度扫描：0.5 / 0.7 / 0.85 / 1.0 / 1.2，看一致性怎么变。

要回答的问题：**调参到底难不难？**
    如果强度从 0.5 到 1.2 相似度几乎不变，说明「调参不重要，选对方法才重要」；
    如果中间有个明显峰值再掉下来，说明「调参有难度，但有明确规律」。

成本：¥0（本地 ComfyUI，6 GB 卡，每张约 10 秒）
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

import cv2
import numpy as np

COMFY = "http://127.0.0.1:8188"
OUT = Path(r"D:\deepseek文件区\manju\_comfy_out")
REF = Path(r"D:\deepseek文件区\manju\projects\断剑月白\chapter_001\chars_lib2\月白")
CKPT = "Counterfeit-V2.5_fp16.safetensors"
LORA = "yuebai_v1.safetensors"

PROMPT = ("ybwoman, 1girl, close-up, face focus, brown hair, low ponytail, "
          "indigo ribbon, beige cross-collar hanfu, upper body, "
          "soft light, best quality")
NEG = "lowres, bad anatomy, extra fingers, watermark, text, multiple views"

STRENGTHS = [0.5, 0.7, 0.85, 1.0, 1.2]


def api(path, payload=None):
    if payload is None:
        with urllib.request.urlopen(COMFY + path, timeout=30) as r:
            return json.loads(r.read())
    req = urllib.request.Request(
        COMFY + path, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


def workflow(strength, seed, prefix):
    return {
        "1": {"class_type": "CheckpointLoaderSimple",
              "inputs": {"ckpt_name": CKPT}},
        "4": {"class_type": "LoraLoader",
              "inputs": {"model": ["1", 0], "clip": ["1", 1],
                         "lora_name": LORA,
                         "strength_model": strength, "strength_clip": strength}},
        "2": {"class_type": "CLIPTextEncode",
              "inputs": {"text": PROMPT, "clip": ["4", 1]}},
        "3": {"class_type": "CLIPTextEncode",
              "inputs": {"text": NEG, "clip": ["4", 1]}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": 512, "height": 768, "batch_size": 1}},
        "6": {"class_type": "KSampler",
              "inputs": {"model": ["4", 0], "positive": ["2", 0],
                         "negative": ["3", 0], "latent_image": ["5", 0],
                         "seed": seed, "steps": 24, "cfg": 7.0,
                         "sampler_name": "euler", "scheduler": "normal",
                         "denoise": 1.0}},
        "7": {"class_type": "VAEDecode",
              "inputs": {"samples": ["6", 0], "vae": ["1", 2]}},
        "8": {"class_type": "SaveImage",
              "inputs": {"images": ["7", 0], "filename_prefix": prefix}},
    }


def run(strength, seed=9001):
    prefix = "sweep_s%03d" % int(strength * 100)
    resp = api("/prompt", {"prompt": workflow(strength, seed, prefix)})
    pid = resp.get("prompt_id")
    t0 = time.time()
    while time.time() - t0 < 120:
        time.sleep(0.8)
        hist = api("/history/%s" % pid)
        if pid in hist:
            files = []
            for node in (hist[pid].get("outputs") or {}).values():
                for im in node.get("images") or []:
                    files.append(OUT / im.get("subfolder", "") / im["filename"])
            return files
    return []


def load(p):
    b = np.fromfile(str(p), dtype=np.uint8)
    return cv2.imdecode(b, cv2.IMREAD_COLOR) if b.size else None


def main():
    from insightface.app import FaceAnalysis

    app = FaceAnalysis(name="buffalo_l", providers=["CPUExecutionProvider"])
    app.prepare(ctx_id=-1, det_size=(640, 640))

    refs = []
    for f in sorted(REF.iterdir()):
        if f.suffix.lower() not in (".png", ".jpg", ".jpeg"):
            continue
        im = load(f)
        fs = app.get(im) if im is not None else []
        if fs:
            refs.append(fs[0].normed_embedding)
    M = np.stack(refs)
    print("  参考图 %d 张" % len(refs))
    print()
    print("  %-8s %-10s %-10s" % ("强度", "相似度", "耗时"))
    rows = []
    for st in STRENGTHS:
        t0 = time.time()
        files = run(st)
        dt = time.time() - t0
        if not files:
            print("  %-8.2f 出图失败" % st)
            continue
        im = load(files[0])
        fs = app.get(im) if im is not None else []
        if not fs:
            print("  %-8.2f 没检出脸（%.1f 秒）" % (st, dt))
            continue
        sim = float((M @ fs[0].normed_embedding).max())
        rows.append((st, sim, dt))
        print("  %-8.2f %-10.3f %.1f 秒" % (st, sim, dt))

    print()
    if rows:
        best = max(rows, key=lambda r: r[1])
        worst = min(rows, key=lambda r: r[1])
        spread = best[1] - worst[1]
        print("  最佳强度 %.2f（相似度 %.3f）" % (best[0], best[1]))
        print("  波动幅度 %.3f（从 %.3f 到 %.3f）" % (spread, worst[1], best[1]))
        print()
        if spread < 0.05:
            print("  → 结论：强度影响很小，选 0.7~0.9 都行，不值得精调")
        else:
            print("  → 结论：强度有明确影响，需要用指标扫一遍定值")
    (OUT / "lora_strength_sweep.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
