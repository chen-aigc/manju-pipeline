# -*- coding: utf-8 -*-
"""实测：本地 ComfyUI 能不能出 1080p 动漫风镜头。

测三个方案，记录「显存是否爆 / 耗时 / 出图尺寸」：
    A. SD1.5 512x768      → 放大到 1080p（稳，但细节受 SD1.5 限制）
    B. SDXL 720x1280      → 放大到 1080p（6GB 显存边缘，可能 OOM）
    C. SDXL 832x1216      → 直接接近 9:16

不优化、不重试，就看一次实际结果。
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

HOST = "http://127.0.0.1:8188"
OUT = Path(r"D:\deepseek文件区\manju\_comfy_out")
OUT.mkdir(parents=True, exist_ok=True)

# 测试用的提示词：水墨国风动漫，竖屏
POSITIVE = (
    "masterpiece, best quality, 1girl, chinese ink painting style, "
    "hanfu, long black hair, standing in snowy courtyard at night, "
    "lantern light, falling snow, delicate brush strokes, "
    "xianxia, cinematic lighting, highly detailed"
)
NEGATIVE = (
    "lowres, bad anatomy, bad hands, text, watermark, "
    "modern clothing, japanese elements, blurry"
)


def post(path, payload, timeout=30):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(HOST + path, data=data,
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())


def get(path, timeout=30):
    return json.loads(urllib.request.urlopen(HOST + path, timeout=timeout).read())


def build_workflow(ckpt, width, height, steps=28, cfg=7.0,
                   seed=12345, lora=None, lora_strength=0.8):
    """构造最简 txt2img workflow（checkpoint → clip/latent → ksampler → decode → save）。"""
    wf = {
        "4": {"class_type": "CheckpointLoaderSimple",
              "inputs": {"ckpt_name": ckpt}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": width, "height": height, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode",
              "inputs": {"text": POSITIVE, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode",
              "inputs": {"text": NEGATIVE, "clip": ["4", 1]}},
        "3": {"class_type": "KSampler",
              "inputs": {"seed": seed, "steps": steps, "cfg": cfg,
                         "sampler_name": "dpmpp_2m", "scheduler": "karras",
                         "denoise": 1.0, "model": ["4", 0],
                         "positive": ["6", 0], "negative": ["7", 0],
                         "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode",
              "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": "test", "images": ["8", 0]}},
    }
    # 可选挂 LoRA
    if lora:
        wf["20"] = {"class_type": "LoraLoader",
                    "inputs": {"lora_name": lora,
                               "strength_model": lora_strength,
                               "strength_clip": lora_strength,
                               "model": ["4", 0], "clip": ["4", 1]}}
        # 把 KSampler 的 model 和两个 CLIPTextEncode 的 clip 改成走 LoRA
        wf["3"]["inputs"]["model"] = ["20", 0]
        wf["6"]["inputs"]["clip"] = ["20", 1]
        wf["7"]["inputs"]["clip"] = ["20", 1]
    return wf


def run_once(label, ckpt, w, h, lora=None, lora_strength=0.8):
    print("=" * 66)
    print("[%s] %s  %dx%d%s" % (
        label, ckpt, w, h,
        ("  + LoRA %s@%.1f" % (lora, lora_strength)) if lora else ""))
    wf = build_workflow(ckpt, w, h, lora=lora, lora_strength=lora_strength)

    t0 = time.time()
    try:
        r = post("/prompt", {"prompt": wf}, timeout=30)
    except Exception as exc:  # noqa: BLE001
        print("  ❌ 提交失败: %r" % (exc,))
        return None
    pid = r.get("prompt_id")
    if not pid:
        print("  ❌ 没有 prompt_id: %s" % str(r)[:200])
        return None

    # 轮询
    deadline = time.time() + 600
    hist = None
    while time.time() < deadline:
        time.sleep(3)
        try:
            h = get("/history/%s" % pid, timeout=15)
        except Exception:  # noqa: BLE001
            continue
        if pid in h:
            hist = h[pid]
            break

    elapsed = time.time() - t0
    if not hist:
        print("  ❌ 超时（600 秒）")
        return None

    status = (hist.get("status") or {})
    if status.get("status_str") == "error" or not status.get("completed", True):
        msgs = status.get("messages") or []
        print("  ❌ 执行失败（%.1f 秒）" % elapsed)
        for m in msgs[-3:]:
            s = json.dumps(m, ensure_ascii=False)[:300]
            print("     %s" % s)
        return None

    # 找输出图片
    outputs = hist.get("outputs") or {}
    imgs = []
    for node_out in outputs.values():
        imgs.extend(node_out.get("images") or [])
    if not imgs:
        print("  ❌ 没有输出图片（%.1f 秒）" % elapsed)
        return None

    info = imgs[0]
    print("  ✅ 完成  耗时 %.1f 秒" % elapsed)
    print("     文件: %s" % info.get("filename"))
    print("     子目录: %s" % info.get("subfolder", "(空)"))

    # 从磁盘读实际尺寸
    p = OUT / info.get("subfolder", "") / info.get("filename")
    if p.exists():
        try:
            from PIL import Image
            im = Image.open(p)
            print("     实际尺寸: %dx%d" % im.size)
            print("     文件大小: %.1f KB" % (p.stat().st_size / 1024))
        except Exception as exc:  # noqa: BLE001
            print("     读尺寸失败: %r" % (exc,))
    return p


def main():
    print("ComfyUI:", HOST)
    print()
    results = []

    # A. SD1.5 512x768 + 国风 LoRA（当前生产配置）
    p = run_once("A 现配置", "Counterfeit-V2.5_fp16.safetensors",
                 512, 768, lora="hanfuSong.safetensors", lora_strength=0.8)
    results.append(("A SD1.5 512x768+LoRA", p))

    # B. SDXL animagine 720x1280（6GB 边缘）
    p = run_once("B SDXL 竖屏", "animagine-xl-4.0.safetensors", 720, 1280)
    results.append(("B SDXL 720x1280", p))

    # C. SDXL animagine 832x1216
    p = run_once("C SDXL 标准", "animagine-xl-4.0.safetensors", 832, 1216)
    results.append(("C SDXL 832x1216", p))

    print()
    print("=" * 66)
    print("汇总：")
    for label, p in results:
        print("  %-26s %s" % (label, "✅ " + p.name if p else "❌ 失败"))


if __name__ == "__main__":
    main()
