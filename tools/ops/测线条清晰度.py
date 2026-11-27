# -*- coding: utf-8 -*-
"""量测「线条糊不糊」：用拉普拉斯方差 + 1:1 裁切对比。

背景：
    高清修复（hires fix）本质是「放大 latent 再低 denoise 重采样」。
    denoise 越低越保守 —— 原图保住了，但线条也补不回来，看起来就是软。
    用户反馈 face_00005（d=0.30）「线条有点糊」是对的。

怎么量化：
    拉普拉斯方差（variance of Laplacian）是标准的清晰度指标：
    线条边缘越多、越锐，方差越大。同一张图的不同处理可以直接比数值。

变体：
    A 单遍 832x1216        —— 基准，理论上线条最锐（没有任何重采样）
    B 单遍 1152x1664       —— 直接大图，不放大
    C hires d0.30          —— 用户觉得糊的那档
    D hires d0.45          —— 当前默认
    E hires d0.55          —— 更激进，让第二遍重新画线
    F 单遍 + unsharp 后处理 —— 单遍 + PIL 锐化
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

HOST = "http://127.0.0.1:8188"
# ComfyUI 启动时指定了 --output-directory _comfy_out，图片只会落在那里
OUT = Path(r"D:\deepseek文件区\manju\_comfy_out")
OUT.mkdir(parents=True, exist_ok=True)
SEED = 20261127
CKPT = "animagine-xl-4.0.safetensors"

POS = ("masterpiece, best quality, very aesthetic, absurdres, anime style, "
       "2d anime illustration, clean lineart, crisp outlines, sharp lines, "
       "1girl, close-up portrait, face focus, chinese ink painting style, "
       "hanfu, long black hair, delicate features, soft lighting, xianxia")
NEG = ("lowres, bad anatomy, bad hands, text, watermark, blurry, "
       "out of focus, soft focus, 3d render, plastic, doll, "
       "photorealistic, glossy skin, cgi, waxy, jpeg artifacts")


def post(path, payload, timeout=30):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(HOST + path, data=data,
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())


def get(path, timeout=30):
    return json.loads(urllib.request.urlopen(HOST + path, timeout=timeout).read())


def build(w, h, hires=None, prefix="sh"):
    wf = {
        "4": {"class_type": "CheckpointLoaderSimple",
              "inputs": {"ckpt_name": CKPT}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": w, "height": h, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode",
              "inputs": {"text": POS, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode",
              "inputs": {"text": NEG, "clip": ["4", 1]}},
        "3": {"class_type": "KSampler",
              "inputs": {"seed": SEED, "steps": 30, "cfg": 6.5,
                         "sampler_name": "dpmpp_2m", "scheduler": "karras",
                         "denoise": 1.0, "model": ["4", 0],
                         "positive": ["6", 0], "negative": ["7", 0],
                         "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode",
              "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": prefix, "images": ["8", 0]}},
    }
    if hires:
        method, denoise = hires
        wf["10"] = {"class_type": "LatentUpscaleBy",
                    "inputs": {"samples": ["3", 0], "scale_by": 1.5,
                               "upscale_method": method}}
        wf["11"] = {"class_type": "KSampler",
                    "inputs": {"seed": SEED, "steps": 24, "cfg": 6.5,
                               "sampler_name": "dpmpp_2m",
                               "scheduler": "karras", "denoise": denoise,
                               "model": ["4", 0],
                               "positive": ["6", 0], "negative": ["7", 0],
                               "latent_image": ["10", 0]}}
        wf["8"]["inputs"]["samples"] = ["11", 0]
    return wf


def run(label, wf):
    r = post("/prompt", {"prompt": wf})
    pid = r.get("prompt_id")
    t0 = time.time()
    hist = None
    while time.time() - t0 < 900:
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
        print("  [%s] ❌ 失败" % label)
        return None
    for o in (hist.get("outputs") or {}).values():
        for im in (o.get("images") or []):
            p = OUT / im.get("filename", "")
            if p.exists():
                print("  [%s] ✅ %.0fs %s" % (label, el, p.name))
                return p
    print("  [%s] ❌ 无输出" % label)
    return None


def sharpness(path):
    """拉普拉斯方差：越大越锐。"""
    from PIL import Image
    import numpy as np

    im = Image.open(path).convert("L")
    arr = np.asarray(im, dtype=np.float64)
    # 3x3 拉普拉斯卷积
    lap = (-4 * arr[1:-1, 1:-1]
           + arr[:-2, 1:-1] + arr[2:, 1:-1]
           + arr[1:-1, :-2] + arr[1:-1, 2:])
    return float(lap.var())


def main():
    specs = [
        ("A 单遍 832x1216", build(832, 1216, None, "shA")),
        ("B 单遍 1152x1664", build(1152, 1664, None, "shB")),
        ("C hires d0.30", build(832, 1216, ("bicubic", 0.30), "shC")),
        ("D hires d0.45", build(832, 1216, ("bicubic", 0.45), "shD")),
        ("E hires d0.55", build(832, 1216, ("bicubic", 0.55), "shE")),
    ]

    results = []
    for label, wf in specs:
        results.append((label, run(label, wf)))

    # F: 单遍 + 后处理锐化
    a = dict(results).get("A 单遍 832x1216")
    if a:
        from PIL import Image, ImageFilter
        im = Image.open(a).convert("RGB")
        # 放大到和 hires 同尺寸，再做 unsharp，才可比
        im = im.resize((im.size[0] * 3 // 2, im.size[1] * 3 // 2),
                       Image.LANCZOS)
        im = im.filter(ImageFilter.UnsharpMask(radius=1.6, percent=140,
                                               threshold=2))
        fp = OUT / "shF_lanczos_unsharp.png"
        im.save(fp)
        results.append(("F 单遍+锐化", fp))
        print("  [F 单遍+锐化] ✅ %s" % fp.name)

    print()
    print("=" * 70)
    print("清晰度（拉普拉斯方差，越大越锐）")
    print("=" * 70)
    rows = []
    for label, p in results:
        if not p:
            continue
        v = sharpness(p)
        from PIL import Image
        sz = Image.open(p).size
        rows.append((v, label, sz, p))
    for v, label, sz, _ in sorted(rows, reverse=True):
        print("  %-22s %8.1f   %dx%d" % (label, v, sz[0], sz[1]))

    # 1:1 脸部裁切对比
    from PIL import Image, ImageDraw, ImageFont

    crops = []
    for label, p in results:
        if not p:
            continue
        im = Image.open(p).convert("RGB")
        w, h = im.size
        cx, cy = w // 2, int(h * 0.36)
        half = 200
        box = (max(0, cx - half), max(0, cy - half),
               min(w, cx + half), min(h, cy + half))
        crops.append((label, im.crop(box).resize((400, 400), Image.LANCZOS)))

    if crops:
        cols = 3
        cell, pad = 400, 36
        rr = (len(crops) + cols - 1) // cols
        canvas = Image.new("RGB", (cols * cell, rr * (cell + pad)),
                           (255, 255, 255))
        d = ImageDraw.Draw(canvas)
        try:
            font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 17)
        except Exception:  # noqa: BLE001
            font = ImageFont.load_default()
        for i, (label, im) in enumerate(crops):
            x = (i % cols) * cell
            y = (i // cols) * (cell + pad)
            canvas.paste(im, (x, y))
            d.text((x + 4, y + cell + 6), label, fill=(0, 0, 0), font=font)
        out = OUT / "_对比_线条清晰度.jpg"
        canvas.save(out, quality=95)
        print()
        print("  对比图: %s" % out)


if __name__ == "__main__":
    main()
