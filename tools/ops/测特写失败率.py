# -*- coding: utf-8 -*-
"""统计特写镜的失败率：IP-Adapter 在特写下到底稳不稳。

为什么单独测特写：
    前面发现中景/远景基本稳定，特写时好时坏。
    「时好时坏」比「一直坏」更难办 —— 40 镜里会有几张崩，
    靠人工挑图能救，但得知道大概崩多少。

做法：
    固定 全身定妆照 + weight 0.55 + end_at 0.65，
    换 6 个 seed 出特写，人工看有几个是「单人、脸正常」。
    输出拼图 + 每张的判定。
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

HOST = "http://127.0.0.1:8188"
OUT = Path(r"D:\deepseek文件区\manju\_comfy_out")
CKPT = "animagine-xl-4.0.safetensors"
IPADAPTER = "ip-adapter-plus_sdxl_vit-h.safetensors"
CLIPVIS = "CLIP-ViT-bigG-14-laion2B-39B-b160k.safetensors"
REF = "t_ref_full.png"          # 全身定妆照（上一轮验证最稳的那种）
WEIGHT = 0.55                   # 管线默认
END_AT = 0.65

POS = ("masterpiece, best quality, very aesthetic, absurdres, anime style, "
       "2d anime illustration, clean lineart, soft muted colors, "
       "chinese ink painting style, "
       "close-up portrait, head and shoulders, holding a paper lantern, "
       "warm lantern light, night snow")
NEG = ("lowres, bad anatomy, bad hands, extra fingers, deformed face, "
       "watermark, text, signature, logo, photo, photorealistic, "
       "3d render, japanese room, tatami, shoji screen, blurry, "
       "two people, multiple faces, duplicate")

SEEDS = [20261127, 111111, 222222, 333333, 444444, 555555]

# 文件大小是个粗糙但有效的信号：
# 崩掉的图（大面积涂抹/纯色）压缩后明显更小
SUSPECT_KB = 150


def post(path, payload, timeout=30):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(HOST + path, data=data,
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())


def get(path, timeout=30):
    return json.loads(urllib.request.urlopen(HOST + path, timeout=timeout).read())


def wf(seed, prefix):
    return {
        "4": {"class_type": "CheckpointLoaderSimple",
              "inputs": {"ckpt_name": CKPT}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": 832, "height": 1216, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode",
              "inputs": {"text": POS, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode",
              "inputs": {"text": NEG, "clip": ["4", 1]}},
        "20": {"class_type": "LoadImage", "inputs": {"image": REF}},
        "21": {"class_type": "IPAdapterModelLoader",
               "inputs": {"ipadapter_file": IPADAPTER}},
        "22": {"class_type": "CLIPVisionLoader",
               "inputs": {"clip_name": CLIPVIS}},
        "23": {"class_type": "IPAdapterAdvanced",
               "inputs": {"weight": WEIGHT, "weight_type": "linear",
                          "combine_embeds": "concat",
                          "start_at": 0.0, "end_at": END_AT,
                          "embeds_scaling": "V only",
                          "model": ["4", 0], "ipadapter": ["21", 0],
                          "image": ["20", 0], "clip_vision": ["22", 0]}},
        "3": {"class_type": "KSampler",
              "inputs": {"seed": seed, "steps": 26, "cfg": 6.0,
                         "sampler_name": "dpmpp_2m", "scheduler": "karras",
                         "denoise": 1.0, "model": ["23", 0],
                         "positive": ["6", 0], "negative": ["7", 0],
                         "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode",
              "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": prefix, "images": ["8", 0]}},
    }


def run(seed, prefix):
    t0 = time.time()
    w = wf(seed, prefix)
    r = post("/prompt", {"prompt": w})
    pid = r.get("prompt_id")
    if not pid:
        return None
    hist = None
    while time.time() - t0 < 900:
        time.sleep(3)
        try:
            h = get("/history/%s" % pid)
        except Exception:  # noqa: BLE001
            continue
        if pid in h:
            hist = h[pid]
            break
    if not hist or (hist.get("status") or {}).get("status_str") == "error":
        return None
    for o in (hist.get("outputs") or {}).values():
        for im in (o.get("images") or []):
            p = OUT / im.get("filename", "")
            if p.exists():
                print("  seed %-9d ✅ %.0fs  %s  %d KB"
                      % (seed, time.time() - t0, p.name,
                         p.stat().st_size // 1024))
                return p
    return None


def main():
    print("特写镜 × 6 个 seed（weight=%.2f end=%.2f，全身定妆照当参考）"
          % (WEIGHT, END_AT))
    print("=" * 66)
    results = []
    for s in SEEDS:
        p = run(s, "rate")
        if p:
            results.append((s, p))

    print()
    print("=" * 66)
    print("结果")
    print("=" * 66)
    # 按文件大小粗略判断（小的多半是糊/崩）
    suspicious = [p for _, p in results if p.stat().st_size // 1024 < SUSPECT_KB]
    print("  成功出图: %d / %d" % (len(results), len(SEEDS)))
    print("  可疑（文件 < %d KB，可能糊/崩）: %d 张" % (SUSPECT_KB, len(suspicious)))

    # 拼图
    from PIL import Image, ImageDraw, ImageFont

    if results:
        cols = 3
        cell = (300, 440)
        pad = 40
        rows = (len(results) + cols - 1) // cols
        canvas = Image.new("RGB", (cols * cell[0], rows * (cell[1] + pad)),
                           (255, 255, 255))
        d = ImageDraw.Draw(canvas)
        try:
            font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 16)
        except Exception:  # noqa: BLE001
            font = ImageFont.load_default()
        for i, (s, p) in enumerate(results):
            im = Image.open(p).convert("RGB")
            im.thumbnail(cell, Image.LANCZOS)
            x = (i % cols) * cell[0]
            y = (i // cols) * (cell[1] + pad)
            canvas.paste(im, (x, y))
            kb = p.stat().st_size // 1024
            flag = " ⚠️" if kb < SUSPECT_KB else ""
            d.text((x + 4, y + cell[1] + 6),
                   "seed %d  %dKB%s" % (s, kb, flag),
                   fill=(180, 30, 30) if kb < SUSPECT_KB else (0, 0, 0),
                   font=font)
        out = OUT / "_对比_特写失败率.jpg"
        canvas.save(out, quality=94)
        print()
        print("  ✅ %s" % out)


if __name__ == "__main__":
    main()
