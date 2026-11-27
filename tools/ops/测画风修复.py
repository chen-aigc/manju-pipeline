# -*- coding: utf-8 -*-
"""对比：画风后缀「中文直拼」vs「翻成英文」出图差异。

背景：SDXL 模式下把中文画风词直接拼进提示词，画面会崩成红绿色块。
修法是出图前过一遍 zh_to_en。这个脚本用同一个 seed、同一个镜头，
分别按「修前」和「修后」的提示词各出一张，直观对比。
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"D:\deepseek文件区\manju\src")

HOST = "http://127.0.0.1:8188"
OUT = Path(r"D:\deepseek文件区\manju\_comfy_out")
SEED = 20261127
CKPT = "animagine-xl-4.0.safetensors"

from manju import config, image_gen  # noqa: E402

# 用真实剧本风格的分镜（不是 mock 占位文字）
SHOT = {
    "index": 5,
    "shot_type": "中景",
    "scene": "院门外",
    "narration": "少年站在雪地里，手里提着一盏灯笼。",
    "characters": ["林越"],
    "image_prompt": "少年提灯站在雪夜院门外",
    "action_en": "standing still, holding a lantern",
}

NEG_SDXL = ("lowres, bad anatomy, bad hands, extra fingers, deformed face, "
            "watermark, text, signature, logo, photo, photorealistic, "
            "3d render, japanese room, tatami, shoji screen")


def post(path, payload, timeout=30):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(HOST + path, data=data,
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())


def get(path, timeout=30):
    return json.loads(urllib.request.urlopen(HOST + path, timeout=timeout).read())


def workflow(pos, neg, w=832, h=1216, hires=True):
    wf = {
        "4": {"class_type": "CheckpointLoaderSimple",
              "inputs": {"ckpt_name": CKPT}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": w, "height": h, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode",
              "inputs": {"text": pos, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode",
              "inputs": {"text": neg, "clip": ["4", 1]}},
        "3": {"class_type": "KSampler",
              "inputs": {"seed": SEED, "steps": 28, "cfg": 7.0,
                         "sampler_name": "dpmpp_2m", "scheduler": "karras",
                         "denoise": 1.0, "model": ["4", 0],
                         "positive": ["6", 0], "negative": ["7", 0],
                         "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode",
              "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": "style", "images": ["8", 0]}},
    }
    if hires:
        wf["10"] = {"class_type": "LatentUpscaleBy",
                    "inputs": {"samples": ["3", 0], "scale_by": 1.5,
                               "upscale_method": "bicubic"}}
        wf["11"] = {"class_type": "KSampler",
                    "inputs": {"seed": SEED, "steps": 20, "cfg": 6.0,
                               "sampler_name": "dpmpp_2m",
                               "scheduler": "karras", "denoise": 0.45,
                               "model": ["4", 0],
                               "positive": ["6", 0], "negative": ["7", 0],
                               "latent_image": ["10", 0]}}
        wf["8"]["inputs"]["samples"] = ["11", 0]
    return wf


def run(label, wf):
    print("=" * 62)
    print("[%s]" % label)
    t0 = time.time()
    r = post("/prompt", {"prompt": wf})
    pid = r.get("prompt_id")
    if not pid:
        print("  ❌", str(r)[:150])
        return None
    deadline = time.time() + 900
    hist = None
    while time.time() < deadline:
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
        print("  ❌ 失败/超时")
        return None
    for node_out in (hist.get("outputs") or {}).values():
        for im in (node_out.get("images") or []):
            p = OUT / im.get("filename", "")
            if p.exists():
                from PIL import Image
                sz = Image.open(p).size
                print("  ✅ %.1f 秒  %dx%d  %s" % (el, sz[0], sz[1], p.name))
                return p
    print("  ❌ 无输出")
    return None


def main():
    # 基础提示词（英文，模拟 build_prompts 的产物）
    base_pos, _ = image_gen.build_prompts(SHOT, None)
    style_zh = (getattr(config, "IMAGE_STYLE_SUFFIX", "") or "").strip()
    style_en = image_gen.zh_to_en(style_zh).strip()

    # 修前：中文直拼
    pos_before = f'{base_pos.rstrip("，,。. ")}，{style_zh}'
    # 修后：英文拼接
    pos_after = f'{base_pos.rstrip("，,。. ")}，{style_en}'

    print("  修前提示词尾部: ...%s" % pos_before[-80:])
    print("  修后提示词尾部: ...%s" % pos_after[-80:])
    print()

    a = run("修前：中文画风后缀", workflow(pos_before, NEG_SDXL))
    b = run("修后：英文画风后缀", workflow(pos_after, NEG_SDXL))

    print()
    print("=" * 62)
    print("  修前: %s" % (a.name if a else "失败"))
    print("  修后: %s" % (b.name if b else "失败"))

    if a and b:
        from PIL import Image
        ia = Image.open(a).convert("RGB")
        ib = Image.open(b).convert("RGB")
        # 等宽并排
        w = 520
        ha = int(ia.size[1] * w / ia.size[0])
        hb = int(ib.size[1] * w / ib.size[0])
        ia = ia.resize((w, ha), Image.LANCZOS)
        ib = ib.resize((w, hb), Image.LANCZOS)
        h = max(ha, hb)
        canvas = Image.new("RGB", (w * 2 + 20, h + 40), (255, 255, 255))
        canvas.paste(ia, (0, 0))
        canvas.paste(ib, (w + 20, 0))
        from PIL import ImageDraw, ImageFont
        d = ImageDraw.Draw(canvas)
        try:
            font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 20)
        except Exception:  # noqa: BLE001
            font = ImageFont.load_default()
        d.text((8, h + 8), "修前：中文画风后缀（色块风）", fill=(180, 30, 30),
               font=font)
        d.text((w + 28, h + 8), "修后：英文画风后缀", fill=(20, 130, 60),
               font=font)
        out = OUT / "_对比_画风修复.jpg"
        canvas.save(out, quality=93)
        print("  对比图: %s" % out)


if __name__ == "__main__":
    main()
