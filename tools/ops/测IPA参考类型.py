# -*- coding: utf-8 -*-
"""对比：定妆照用「全身照」还是「头部裁切」，哪个锁脸更稳。

上一轮发现的问题：
    用全身定妆照（白底角色卡）当 IP-Adapter 参考，
    出特写时画面会出现两个脸 / 比例崩坏。
    原因：参考图里有「整张角色卡」的构图信息，IP-Adapter 不区分
    「这是角色特征」和「这是构图」，权重一高就把构图也搬过来。

这轮对比三种参考：
    A 全身（当前做法）
    B 头部裁切（正方形，只留头+肩）
    C 半身裁切（只留上半身）

每种参考各出 2 镜（特写 + 中景），比对是否同一个人。
"""
import json
import shutil
import sys
import time
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

HOST = "http://127.0.0.1:8188"
OUT = Path(r"D:\deepseek文件区\manju\_comfy_out")
COMFY_INPUT = Path(r"D:\ComfyUI\ComfyUI\input")
CKPT = "animagine-xl-4.0.safetensors"
IPADAPTER = "ip-adapter-plus_sdxl_vit-h.safetensors"
CLIPVIS = "CLIP-ViT-bigG-14-laion2B-39B-b160k.safetensors"
SEED = 20261127
WEIGHT = 0.60

STYLE = "chinese ink painting style, soft muted colors, clean lineart"
NEG = ("lowres, bad anatomy, bad hands, extra fingers, deformed face, "
       "watermark, text, signature, logo photo, photorealistic, "
       "3d render, japanese room, tatami, shoji screen, blurry, "
       "two people, multiple faces, duplicate")

SHOTS = [
    ("特写", "close-up portrait, head and shoulders, holding a paper lantern, "
             "warm lantern light, night snow"),
    ("中景", "medium shot, waist up, standing in snowy courtyard, "
             "cold blue night, chinese architecture"),
]


def post(path, payload, timeout=30):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(HOST + path, data=data,
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())


def get(path, timeout=30):
    return json.loads(urllib.request.urlopen(HOST + path, timeout=timeout).read())


def wf(pos, ref, prefix, w=832, h=1216, weight=WEIGHT, end_at=0.65):
    return {
        "4": {"class_type": "CheckpointLoaderSimple",
              "inputs": {"ckpt_name": CKPT}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": w, "height": h, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode",
              "inputs": {"text": pos, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode",
              "inputs": {"text": NEG, "clip": ["4", 1]}},
        "20": {"class_type": "LoadImage", "inputs": {"image": ref}},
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


def run(label, workflow):
    t0 = time.time()
    r = post("/prompt", {"prompt": workflow})
    pid = r.get("prompt_id")
    if not pid:
        print("    ❌", str(r)[:120])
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
        print("    [%s] ❌" % label)
        return None
    for o in (hist.get("outputs") or {}).values():
        for im in (o.get("images") or []):
            p = OUT / im.get("filename", "")
            if p.exists():
                print("    [%-16s] ✅ %.0fs %s" % (label, el, p.name))
                return p
    return None


def main():
    from PIL import Image

    ref_full = OUT / "ref_00001_.png"
    if not ref_full.exists():
        print("  ❌ 找不到定妆照 ref_00001_.png")
        return 1

    im = Image.open(ref_full).convert("RGB")
    w, h = im.size
    print("  定妆照原始尺寸: %dx%d" % (w, h))

    # 全身照里人物大致占据中间，头在上部。
    # 头部裁切：以 w/2 为中心，取宽度 w*0.42 的正方形，左上角在 h*0.03
    head_side = int(w * 0.42)
    head_box = (w // 2 - head_side // 2, int(h * 0.03),
                w // 2 + head_side // 2, int(h * 0.03) + head_side)
    head = im.crop(head_box).resize((768, 768), Image.LANCZOS)
    head_path = OUT / "_ref_head.png"
    head.save(head_path)
    print("  头部裁切: %dx%d -> 768x768" % (head_box[2] - head_box[0],
                                            head_box[3] - head_box[1]))

    # 半身裁切：取上部 55% 高度，宽高比 2:3
    bust_box = (int(w * 0.18), int(h * 0.02), int(w * 0.82), int(h * 0.55))
    bust = im.crop(bust_box).resize((768, 1024), Image.LANCZOS)
    bust_path = OUT / "_ref_bust.png"
    bust.save(bust_path)
    print("  半身裁切: %dx%d -> 768x1024" % (bust_box[2] - bust_box[0],
                                            bust_box[3] - bust_box[1]))

    def upload(src, name):
        COMFY_INPUT.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, COMFY_INPUT / name)
        return name

    refs = [
        ("A 全身（当前）", upload(ref_full, "t_ref_full.png")),
        ("B 头部裁切", upload(head_path, "t_ref_head.png")),
        ("C 半身裁切", upload(bust_path, "t_ref_bust.png")),
    ]

    print()
    print("=" * 72)
    print("用三种参考各出 2 镜（特写 + 中景），weight=%s" % WEIGHT)
    print("=" * 72)
    results = []
    for ref_label, ref_name in refs:
        for shot_label, shot_prompt in SHOTS:
            pos = shot_prompt + ", " + STYLE
            p = run("%s / %s" % (ref_label.split()[0], shot_label),
                    wf(pos, ref_name, "cmp"))
            results.append((ref_label, shot_label, p))

    # 拼对比：3 行（参考）× 2 列（景别）
    from PIL import ImageDraw, ImageFont

    cell = (380, 500)
    pad = 42
    canvas = Image.new("RGB", (2 * cell[0] + 190, 3 * (cell[1] + pad)),
                       (255, 255, 255))
    d = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 18)
    except Exception:  # noqa: BLE001
        font = ImageFont.load_default()

    # 左列放参考图（缩小）
    ref_previews = [("A", ref_full), ("B", head_path), ("C", bust_path)]
    for i, (tag, p) in enumerate(ref_previews):
        if not p.exists():
            continue
        r = Image.open(p).convert("RGB")
        r.thumbnail((170, cell[1]))
        canvas.paste(r, (6, i * (cell[1] + pad) + 6))

    for idx, (ref_label, shot_label, p) in enumerate(results):
        if not p:
            continue
        row = idx // 2
        col = idx % 2
        img = Image.open(p).convert("RGB")
        w, h = img.size
        # 取中上部作为脸部区域
        cy = int(h * (0.22 if shot_label == "特写" else 0.30))
        box = (max(0, w // 2 - 190), max(0, cy - 190),
               min(w, w // 2 + 190), min(h, cy - 190 + 380))
        img = img.crop(box).resize(cell, Image.LANCZOS)
        x = 190 + col * cell[0]
        y = row * (cell[1] + pad)
        canvas.paste(img, (x, y))
        d.text((x + 6, y + cell[1] + 8),
               "%s / %s" % (ref_label, shot_label), fill=(0, 0, 0), font=font)

    out = OUT / "_对比_参考图类型.jpg"
    canvas.save(out, quality=95)
    print()
    print("  ✅ %s" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
