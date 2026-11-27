# -*- coding: utf-8 -*-
"""诊断：为什么图看起来「糊」。

把 1:1 裁切放大看，问题是三件事叠加，不是单纯的「不够清晰」：
    1. 人物占画面太小 —— 提示词说 medium shot / waist up，
       模型却画成远景小人，脸只有 80 像素左右，一放大就糊
    2. 背景是纯色天空 —— 「outside a chinese courtyard gate at night」
       被理解成「空旷」，院子/屋檐/灯笼全没有，画面显得空、洗白
    3. 雪被画成大光斑 —— falling snow 渲染成 bokeh 白点，
       盖在脸上就是「糊」的元凶

四个变体，分别加：背景细节 / 细雪 / 更紧的构图 / 三者叠加。
全部 832x1216 单遍，同 seed，只比提示词。
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

HOST = "http://127.0.0.1:8188"
OUT = Path(r"D:\deepseek文件区\manju\_comfy_out")
SEED = 20261127
CKPT = "animagine-xl-4.0.safetensors"

NEG = ("lowres, bad anatomy, bad hands, extra fingers, deformed face, "
       "watermark, text, signature, logo, photo, photorealistic, "
       "3d render, japanese room, tatami, shoji screen, "
       "empty sky, plain background, blurry, out of focus, "
       "large bokeh, lens flare")

BASE = ("masterpiece, best quality, very aesthetic, absurdres, anime style, "
        "2d anime illustration, consistent art style, detailed shading, "
        "clean colors, faces clearly lit, soft key light, sharp focus, "
        "outside a chinese courtyard gate at night, wooden gate, stone steps, "
        "snow covered ground, a young man with black spiky hair in jade green "
        "hanfu, medium shot, waist up, standing still holding a lantern, "
        "falling snow, cold blue night air")

BG = ("snow covered chinese roof tiles, wooden pillars, hanging red lanterns "
      "glowing, distant courtyard walls, layered depth, detailed background")

FINE_SNOW = "light fine falling snow, small snowflakes"

CLOSE = ("close-up portrait, upper body fills the frame, large face in frame, "
         "clear facial features, eyes in sharp focus")


def post(path, payload, timeout=30):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(HOST + path, data=data,
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())


def get(path, timeout=30):
    return json.loads(urllib.request.urlopen(HOST + path, timeout=timeout).read())


def wf(pos, neg, prefix, w=832, h=1216, steps=30, cfg=6.5):
    return {
        "4": {"class_type": "CheckpointLoaderSimple",
              "inputs": {"ckpt_name": CKPT}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": w, "height": h, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode",
              "inputs": {"text": pos, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode",
              "inputs": {"text": neg, "clip": ["4", 1]}},
        "3": {"class_type": "KSampler",
              "inputs": {"seed": SEED, "steps": steps, "cfg": cfg,
                         "sampler_name": "dpmpp_2m", "scheduler": "karras",
                         "denoise": 1.0, "model": ["4", 0],
                         "positive": ["6", 0], "negative": ["7", 0],
                         "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode",
              "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": prefix, "images": ["8", 0]}},
    }


def run(label, pos, prefix):
    print("  [%s] %d 词" % (label, len(pos.split())))
    r = post("/prompt", {"prompt": wf(pos, NEG, prefix)})
    pid = r.get("prompt_id")
    t0 = time.time()
    hist = None
    while time.time() - t0 < 600:
        time.sleep(2)
        try:
            h = get("/history/%s" % pid)
        except Exception:  # noqa: BLE001
            continue
        if pid in h:
            hist = h[pid]
            break
    el = time.time() - t0
    if not hist or (hist.get("status") or {}).get("status_str") == "error":
        print("    ❌ 失败")
        return None
    for o in (hist.get("outputs") or {}).values():
        for im in (o.get("images") or []):
            p = OUT / im.get("filename", "")
            if p.exists():
                print("    ✅ %.0fs %s" % (el, p.name))
                return p
    return None


def main():
    variants = [
        ("0 当前（基准）", BASE, "v0"),
        ("1 +背景细节", BASE + ", " + BG, "v1"),
        ("2 +细雪", BASE.replace("falling snow", FINE_SNOW), "v2"),
        ("3 +紧构图", BASE.replace("medium shot, waist up", CLOSE), "v3"),
        ("4 三者叠加", BASE.replace("falling snow", FINE_SNOW)
                      .replace("medium shot, waist up", CLOSE) + ", " + BG, "v4"),
    ]

    results = []
    for label, pos, prefix in variants:
        results.append((label, run(label, pos, prefix)))

    # 1:1 裁切脸部做对比（不放大，直接看真实像素）
    from PIL import Image, ImageDraw, ImageFont

    crops = []
    for label, p in results:
        if not p:
            continue
        im = Image.open(p).convert("RGB")
        w, h = im.size
        # 取中上部 360x360 的 1:1 区域
        cx, cy = w // 2, int(h * 0.40)
        box = (max(0, cx - 180), max(0, cy - 180),
               min(w, cx + 180), min(h, cy + 180))
        crops.append((label, im.crop(box)))

    if crops:
        cell = 360
        pad = 34
        canvas = Image.new("RGB", (len(crops) * (cell + 8), cell + pad),
                           (255, 255, 255))
        d = ImageDraw.Draw(canvas)
        try:
            font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 16)
        except Exception:  # noqa: BLE001
            font = ImageFont.load_default()
        for i, (label, im) in enumerate(crops):
            x = i * (cell + 8)
            canvas.paste(im, (x, 0))
            d.text((x + 4, cell + 6), label, fill=(0, 0, 0), font=font)
        out = OUT / "_对比_糊不糊.jpg"
        canvas.save(out, quality=95)
        print()
        print("  1:1 脸部对比: %s" % out)


if __name__ == "__main__":
    main()
