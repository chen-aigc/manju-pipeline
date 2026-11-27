# -*- coding: utf-8 -*-
"""IP-Adapter 权重扫描：特写镜到底用多大 weight 才锁得住脸。

上一轮发现：
    中景/远景 → 同一个角色（发型、服装云纹都一致）
    特写      → 脸型、发型明显变了

怀疑 weight=0.55 对特写不够（特写里脸的像素占比大，参考图的权重被稀释）。
扫 0.55 / 0.70 / 0.85 / 1.00，同一 seed、同一提示词、只改 weight。
另外加一组 end_at 1.0 的对照（让 IP-Adapter 全程生效）。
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
CLIPVIS = "CLIP-ViT-bigG-14_clip"  # 占位，下面用真名
CLIPVIS = "CLIP-ViT-bigG-14-laion2B-39B-b160k.safetensors"
REF = "test_ref_character.png"        # 上一轮传到 ComfyUI input 的那张
SEED = 20261127

POS = ("masterpiece, best quality, very aesthetic, absurdres, anime style, "
       "2d anime illustration, clean lineart, soft muted colors, "
       "chinese ink painting style, "
       "close-up portrait of her face, upper body, "
       "holding a paper lantern, warm lantern light on face, "
       "night, snow falling, chinese courtyard")
NEG = ("lowres, bad anatomy, bad hands, extra fingers, deformed face, "
       "watermark, text, signature, logo, photo, photorealistic, "
       "3d render, japanese room, tatami, shoji screen, blurry")


def post(path, payload, timeout=30):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(HOST + path, data=data,
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())


def get(path, timeout=30):
    return json.loads(urllib.request.urlopen(HOST + path, timeout=timeout).read())


def wf(weight, end_at=0.65, prefix="w"):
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
               "inputs": {"weight": weight, "weight_type": "linear",
                          "combine_embeds": "concat",
                          "start_at": 0.0, "end_at": end_at,
                          "embeds_scaling": "V only",
                          "model": ["4", 0], "ipadapter": ["21", 0],
                          "image": ["20", 0], "clip_vision": ["22", 0]}},
        "3": {"class_type": "KSampler",
              "inputs": {"seed": SEED, "steps": 26, "cfg": 6.0,
                         "sampler_name": "dpmpp_2m", "scheduler": "karras",
                         "denoise": 1.0, "model": ["23", 0],
                         "positive": ["6", 0], "negative": ["7", 0],
                         "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode",
              "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": prefix, "images": ["8", 0]}},
    }


def run(label, workflow, prefix):
    workflow["9"]["inputs"]["filename_prefix"] = prefix
    t0 = time.time()
    r = post("/prompt", {"prompt": workflow})
    pid = r.get("prompt_id")
    if not pid:
        print("  [%s] ❌ %s" % (label, str(r)[:150]))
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
    el = time.time() - t0
    if not hist or (hist.get("status") or {}).get("status_str") == "error":
        print("  [%s] ❌ 失败" % label)
        return None
    for o in (hist.get("outputs") or {}).values():
        for im in (o.get("images") or []):
            p = OUT / im.get("filename", "")
            if p.exists():
                print("  [%-22s] ✅ %.0fs %s" % (label, el, p.name))
                return p
    return None


def main():
    cases = [
        ("w0.55 end0.65（当前默认）", 0.55, 0.65),
        ("w0.70 end0.65", 0.70, 0.65),
        ("w0.85 end0.65", 0.85, 0.65),
        ("w1.00 end0.65", 1.00, 0.65),
        ("w0.70 end1.00（全程生效）", 0.70, 1.00),
    ]
    results = []
    for label, w, e in cases:
        results.append((label, run(label, wf(w, e), "ws")))

    # 拼对比：参考图 + 5 个变体
    from PIL import Image, ImageDraw, ImageFont

    ref_path = OUT / "ref_00001_.png"
    items = []
    if ref_path.exists():
        ref = Image.open(ref_path).convert("RGB")
        # 定妆照是全身，脸在上部 12%
        w, h = ref.size
        cx, cy = w // 2, int(h * 0.12)
        items.append(("参考（定妆照）",
                      ref.crop((cx - 190, max(0, cy - 190),
                                cx + 190, max(0, cy - 190) + 380))
                      .resize((380, 380), Image.LANCZOS)))
    for label, p in results:
        if not p:
            continue
        im = Image.open(p).convert("RGB")
        w, h = im.size
        cx, cy = w // 2, int(h * 0.30)
        items.append((label, im.crop((cx - 190, max(0, cy - 190),
                                      cx + 190, max(0, cy - 190) + 380))
                      .resize((380, 380), Image.LANCZOS)))

    if items:
        cols = 3
        cell, pad = 380, 40
        rows = (len(items) + cols - 1) // cols
        canvas = Image.new("RGB", (cols * cell, rows * (cell + pad)),
                           (255, 255, 255))
        d = ImageDraw.Draw(canvas)
        try:
            font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 17)
        except Exception:  # noqa: BLE001
            font = ImageFont.load_default()
        for i, (label, im) in enumerate(items):
            x = (i % cols) * cell
            y = (i // cols) * (cell + pad)
            canvas.paste(im, (x, y))
            d.text((x + 5, y + cell + 8), label, fill=(0, 0, 0), font=font)
        out = OUT / "_对比_IPA权重扫描.jpg"
        canvas.save(out, quality=95)
        print()
        print("  ✅ %s" % out)


if __name__ == "__main__":
    main()
