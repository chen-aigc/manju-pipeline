# -*- coding: utf-8 -*-
"""实测：本地 SDXL + IP-Adapter 跨镜角色一致性。

要回答的问题：
    同一个定妆照当参考图，换景别（特写/中景/远景）、换场景，
    出来的人还是不是同一个人？

做法：
    1. 用 SDXL 生成一张干净的定妆照（正面、全身、纯背景）
    2. 把它传进 ComfyUI 的 input 目录
    3. 用同一张参考图 + 不同提示词出 3 张（特写/中景/远景）
    4. 裁脸部做 1:1 对比 + 算相似度（余弦距离，用 bge/CLIP 不合适，
       这里直接肉眼看 + 保存对比图）

参数说明：
    SDXL_IPADAPTER_WEIGHT  = 0.55   单人镜
    SDXL_IPADAPTER_END_AT  = 0.65   提前收手，让提示词的场景/构图接管
    （这两个值是 .env 里的默认，实测过高会把定妆照的构图搬进画面）
"""
import json
import shutil
import sys
import time
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"D:\deepseek文件区\manju\src")

HOST = "http://127.0.0.1:8188"
OUT = Path(r"D:\deepseek文件区\manju\_comfy_out")
COMFY_INPUT = Path(r"D:\ComfyUI\ComfyUI\input")
CKPT = "animagine-xl-4.0.safetensors"
IPADAPTER = "ip-adapter-plus_sdxl_vit-h.safetensors"
CLIPVIS = "CLIP-ViT-bigG-14-laion2B-39B-b160k.safetensors"
SEED = 20261127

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


def run(label, wf, prefix):
    wf["9"]["inputs"]["filename_prefix"] = prefix
    print("  [%s]" % label)
    t0 = time.time()
    r = post("/prompt", {"prompt": wf})
    pid = r.get("prompt_id")
    if not pid:
        print("    ❌ 提交失败:", str(r)[:200])
        return None
    while time.time() - t0 < 900:
        time.sleep(3)
        try:
            h = get("/history/%s" % pid)
        except Exception:  # noqa: BLE001
            continue
        if pid in h:
            hist = h[pid]
            break
    else:
        print("    ❌ 超时")
        return None
    el = time.time() - t0
    st = (hist.get("status") or {})
    if st.get("status_str") == "error":
        print("    ❌ 执行失败（%.1fs）" % el)
        for m in (st.get("messages") or [])[-3:]:
            print("      ", json.dumps(m, ensure_ascii=False)[:280])
        return None
    for o in (hist.get("outputs") or {}).values():
        for im in (o.get("images") or []):
            p = OUT / im.get("filename", "")
            if p.exists():
                from PIL import Image
                print("    ✅ %.1fs %dx%d %s" % (el, *Image.open(p).size, p.name))
                return p
    print("    ❌ 无输出（%.1fs）" % el)
    return None


def wf_plain(pos, w=832, h=1216, steps=26, cfg=6.0):
    """不带 IP-Adapter 的纯出图（用来做定妆照）。"""
    return {
        "4": {"class_type": "CheckpointLoaderSimple",
              "inputs": {"ckpt_name": CKPT}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": w, "height": h, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode",
              "inputs": {"text": pos, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode",
              "inputs": {"text": NEG, "clip": ["4", 1]}},
        "3": {"class_type": "KSampler",
              "inputs": {"seed": SEED, "steps": steps, "cfg": cfg,
                         "sampler_name": "dpmpp_2m", "scheduler": "karras",
                         "denoise": 1.0, "model": ["4", 0],
                         "positive": ["6", 0], "negative": ["7", 0],
                         "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode",
              "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": "t", "images": ["8", 0]}},
    }


def wf_ipadapter(pos, ref_name, w=832, h=1216, steps=26, cfg=6.0,
                 weight=0.55, end_at=0.65):
    """带 IP-Adapter 的出图（SDXL 单人）。"""
    return {
        "4": {"class_type": "CheckpointLoaderSimple",
              "inputs": {"ckpt_name": CKPT}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": w, "height": h, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode",
              "inputs": {"text": pos, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode",
              "inputs": {"text": NEG, "clip": ["4", 1]}},
        # ---- IP-Adapter ----
        "20": {"class_type": "LoadImage",
               "inputs": {"image": ref_name}},
        "21": {"class_type": "IPAdapterModelLoader",
               "inputs": {"ipadapter_file": IPADAPTER}},
        "22": {"class_type": "CLIPVisionLoader",
               "inputs": {"clip_name": CLIPVIS}},
        "23": {"class_type": "IPAdapterAdvanced",
               "inputs": {"weight": weight,
                          "weight_type": "linear",
                          "combine_embeds": "concat",
                          "start_at": 0.0,
                          "end_at": end_at,
                          "embeds_scaling": "V only",
                          "model": ["4", 0],
                          "ipadapter": ["21", 0],
                          "image": ["20", 0],
                          "clip_vision": ["22", 0]}},
        "3": {"class_type": "KSampler",
              "inputs": {"seed": SEED, "steps": steps, "cfg": cfg,
                         "sampler_name": "dpmpp_2m", "scheduler": "karras",
                         "denoise": 1.0, "model": ["23", 0],
                         "positive": ["6", 0], "negative": ["7", 0],
                         "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode",
              "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": "t", "images": ["8", 0]}},
    }


# 定妆照：正面、全身、纯色背景（越干净越好，IP-Adapter 提取特征更准）
REF_PROMPT = ("masterpiece, best quality, very aesthetic, absurdres, "
              "anime style, 2d anime illustration, clean lineart, "
              "character reference sheet, full body, standing straight, "
              "front view, facing viewer, 1girl, long black hair, "
              "jade green hanfu robe, calm expression, "
              "plain white background, simple background")

# 三张不同景别 + 不同场景（都带同一个角色）
SHOTS = [
    ("特写-灯下", "close-up portrait of her face, upper body, "
                  "holding a paper lantern, warm lantern light on face, "
                  "night, snow falling, chinese courtyard"),
    ("中景-雪地", "medium shot, waist up, standing in snowy courtyard, "
                  "snow covered ground, cold blue night, "
                  "chinese architecture behind"),
    ("远景-长街", "full body far shot, walking on a long snow covered street, "
                  "distant lanterns, wide empty street, night"),
]

STYLE = "chinese ink painting style, soft muted colors, clean lineart"


def main():
    print("=" * 70)
    print("1) 生成定妆照")
    print("=" * 70)
    ref = run("定妆照（纯出图，无参考）",
              wf_plain(REF_PROMPT + ", " + STYLE), "ref")
    if not ref:
        print("  ❌ 定妆照失败，中止")
        return 1

    # 传到 ComfyUI input 目录（IP-Adapter 的 LoadImage 只认 input 下的文件）
    COMFY_INPUT.mkdir(parents=True, exist_ok=True)
    ref_name = "test_ref_character.png"
    shutil.copy2(ref, COMFY_INPUT / ref_name)
    print("  ✅ 已上传到 ComfyUI input: %s" % ref_name)

    print()
    print("=" * 70)
    print("2) 用同一张参考图出 3 个景别")
    print("=" * 70)
    results = [("定妆照（参考）", ref)]
    for label, prompt in SHOTS:
        p = run(label, wf_ipadapter(prompt + ", " + STYLE, ref_name),
                "ipa_" + label.split("-")[0])
        if p:
            results.append((label, p))

    print()
    print("=" * 70)
    print("3) 拼对比图（裁脸 1:1）")
    print("=" * 70)
    from PIL import Image, ImageDraw, ImageFont

    crops = []
    for label, p in results:
        im = Image.open(p).convert("RGB")
        w, h = im.size
        # 定妆照是全身，脸在上部；其他镜头脸也在上中部
        cx = w // 2
        cy = int(h * (0.12 if "定妆照" in label else 0.32))
        half = 200
        box = (max(0, cx - half), max(0, cy - half),
               min(w, cx + half), min(h, cy + half))
        crops.append((label, im.crop(box).resize((400, 400), Image.LANCZOS)))

    if crops:
        cols = 2
        cell, pad = 400, 40
        rows = (len(crops) + cols - 1) // cols
        canvas = Image.new("RGB", (cols * cell, rows * (cell + pad)),
                           (255, 255, 255))
        d = ImageDraw.Draw(canvas)
        try:
            font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 20)
        except Exception:  # noqa: BLE001
            font = ImageFont.load_default()
        for i, (label, im) in enumerate(crops):
            x = (i % cols) * cell
            y = (i // cols) * (cell + pad)
            canvas.paste(im, (x, y))
            d.text((x + 6, y + cell + 8), label, fill=(0, 0, 0), font=font)
        outp = OUT / "_对比_IPAdapter一致性.jpg"
        canvas.save(outp, quality=95)
        print("  ✅ %s" % outp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
