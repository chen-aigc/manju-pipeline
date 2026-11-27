# -*- coding: utf-8 -*-
"""诊断：高清修复为什么把「动漫脸」画成「3D 塑料脸」。

现象：hires fix 之后脸变成光滑塑料质感、五官轻微错位，
      而单遍出图（同 seed 同提示词）是正常的动漫脸。

怀疑原因（逐个验证）：
    A. nearest-exact 放大 → latent 出现块状，第二遍把块当成细节去「雕」出来
    B. denoise 0.45 偏高 → 第二遍改动了原构图/五官
    C. cfg 6.0 偏高 → 强化出「高细节」质感，但动漫模型的高细节=偏写实
    D. 分辨率超过模型训练范围（Animagine 训练在 1024 附近）
    E. 提示词里的「水墨/笔触」和高清细节冲突，模型改走写实路

做法：同 seed、同提示词、只要特写镜，生成 5 个变体，
      每个都裁出「脸」区域拼成对比图，直观看出差别。
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

HOST = "http://127.0.0.1:8188"
OUT = Path(r"D:\deepseek文件区\manju\_face_test")
OUT.mkdir(parents=True, exist_ok=True)

CKPT = "animagine-xl-4.0.safetensors"
SEED = 20261127

# 特写镜提示词：让脸占画面主要部分，便于比较
POS = ("masterpiece, best quality, 1girl, close-up portrait, face focus, "
       "chinese ink painting style, hanfu, long black hair, "
       "delicate features, soft lighting, xianxia")
NEG = ("lowres, bad anatomy, bad hands, text, watermark, blurry, "
       "3d render, plastic, doll, photorealistic, glossy skin, "
       "cgi, octane render, waxy")


def post(path, payload, timeout=30):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(HOST + path, data=data,
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())


def get(path, timeout=30):
    return json.loads(urllib.request.urlopen(HOST + path, timeout=timeout).read())


def build(w, h, hires=None, extra_neg=None):
    """构造 workflow。hires=None 表示不做高清修复。

    hires 是 dict：{'scale': 1.5, 'denoise': 0.45, 'cfg': 6.0,
                    'steps': 20, 'method': 'nearest-exact'}
    """
    neg = NEG + ((", " + extra_neg) if extra_neg else "")
    wf = {
        "4": {"class_type": "CheckpointLoaderSimple",
              "inputs": {"ckpt_name": CKPT}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": w, "height": h, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode",
              "inputs": {"text": POS, "clip": ["4", 1]}},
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
              "inputs": {"filename_prefix": "face", "images": ["8", 0]}},
    }
    if hires:
        wf["10"] = {"class_type": "LatentUpscaleBy",
                    "inputs": {"samples": ["3", 0],
                               "scale_by": hires["scale"],
                               "upscale_method": hires["method"]}}
        wf["11"] = {"class_type": "KSampler",
                    "inputs": {"seed": SEED, "steps": hires["steps"],
                               "cfg": hires["cfg"],
                               "sampler_name": "dpmpp_2m",
                               "scheduler": "karras",
                               "denoise": hires["denoise"],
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
        print("  ❌ 提交失败:", str(r)[:200])
        return None

    hist = None
    deadline = time.time() + 900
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
    if not hist:
        print("  ❌ 超时")
        return None
    if (hist.get("status") or {}).get("status_str") == "error":
        print("  ❌ 执行失败")
        for m in ((hist.get("status") or {}).get("messages") or [])[-2:]:
            print("     ", json.dumps(m, ensure_ascii=False)[:200])
        return None

    for node_out in (hist.get("outputs") or {}).values():
        for im in (node_out.get("images") or []):
            p = OUT / im.get("subfolder", "") / im.get("filename")
            if p.exists():
                from PIL import Image
                sz = Image.open(p).size
                print("  ✅ %.1f 秒  %dx%d" % (el, sz[0], sz[1]))
                return p
    print("  ❌ 没输出")
    return None


def main():
    print("ComfyUI:", HOST)
    print("seed:", SEED)
    results = []

    # A. 单遍 832x1216（基准：动漫模型舒服的尺寸）
    results.append(("A 单遍 832x1216（基准）",
                    run("A 单遍 832x1216（基准）", build(832, 1216))))

    # B. 单遍直接 1080x1920（超训练分辨率，看会不会本身就不对）
    results.append(("B 单遍 1080x1920",
                    run("B 单遍 1080x1920", build(1080, 1920))))

    # C. 当前生产配置：nearest-exact + denoise 0.45 + cfg 6.0
    results.append(("C hires nearest d0.45 cfg6（当前）",
                    run("C hires nearest d0.45 cfg6（当前）",
                        build(832, 1216,
                              hires={"scale": 1.5, "denoise": 0.45,
                                     "cfg": 6.0, "steps": 20,
                                     "method": "nearest-exact"}))))

    # D. 只换放大算法：bicubic
    results.append(("D hires bicubic d0.45 cfg6",
                    run("D hires bicubic d0.45 cfg6",
                        build(832, 1216,
                              hires={"scale": 1.5, "denoise": 0.45,
                                     "cfg": 6.0, "steps": 20,
                                     "method": "bicubic"}))))

    # E. 降 denoise + 降 cfg：让第二遍只做微调，不重新「雕」
    results.append(("E hires bicubic d0.30 cfg4.5",
                    run("E hires bicubic d0.30 cfg4.5",
                        build(832, 1216,
                              hires={"scale": 1.5, "denoise": 0.30,
                                     "cfg": 4.5, "steps": 24,
                                     "method": "bicubic"}))))

    # F. 保持当前参数但加强反 3D 负面词
    results.append(("F 当前参数 + 反3D负面词",
                    run("F 当前参数 + 反3D负面词",
                        build(832, 1216,
                              hires={"scale": 1.5, "denoise": 0.45,
                                     "cfg": 6.0, "steps": 20,
                                     "method": "nearest-exact"}))))

    print()
    print("=" * 62)
    print("汇总：")
    for label, p in results:
        print("  %-30s %s" % (label, p.name if p else "❌"))

    # 拼对比图：每张裁上半部分（脸所在区域）
    print()
    print("拼对比图…")
    try:
        from PIL import Image, ImageDraw, ImageFont

        crops = []
        for label, p in results:
            if not p:
                continue
            im = Image.open(p).convert("RGB")
            w, h = im.size
            # 特写镜的脸在中上部，裁上半 55%，再居中取正方形
            crop = im.crop((0, int(h * 0.06), w, int(h * 0.06) + int(w * 1.0)))
            crop = crop.resize((420, 420), Image.LANCZOS)
            crops.append((label, crop))

        if crops:
            cols = 3
            rows = (len(crops) + cols - 1) // cols
            cell = 420
            pad = 34
            canvas = Image.new("RGB", (cols * cell, rows * (cell + pad)),
                               (255, 255, 255))
            d = ImageDraw.Draw(canvas)
            try:
                font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 18)
            except Exception:  # noqa: BLE001
                font = ImageFont.load_default()
            for i, (label, im) in enumerate(crops):
                cx = (i % cols) * cell
                cy = (i // cols) * (cell + pad)
                canvas.paste(im, (cx, cy))
                d.text((cx + 6, cy + cell + 6), label, fill=(20, 20, 20),
                       font=font)
            out = OUT / "_对比_脸部.jpg"
            canvas.save(out, quality=92)
            print("  ✅ %s" % out)
    except Exception as exc:  # noqa: BLE001
        print("  ❌ 拼图失败:", repr(exc)[:150])


if __name__ == "__main__":
    main()
