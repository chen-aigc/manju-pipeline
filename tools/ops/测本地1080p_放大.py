# -*- coding: utf-8 -*-
"""实测：把本地出图做到 1080p（1080x1920 竖屏）。

测三种放大路线，比较「是否能跑 / 耗时 / 细节」：
    D. hires fix：SDXL 832x1216 → LatentUpscaleBy 1.5 → 二次采样 denoise 0.45
       → 得到 1248x1824，比直接拉伸细节多得多
    E. 直接生成 1080x1920（测 6GB 显存会不会 OOM）
    F. ffmpeg lanczos 纯缩放（对照，无 AI 补细节）
"""
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

HOST = "http://127.0.0.1:8188"
OUT = Path(r"D:\deepseek文件区\manju\_comfy_out")
OUT.mkdir(parents=True, exist_ok=True)

CKPT_SDXL = "animagine-xl-4.0.safetensors"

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


def prompt_json(wf, timeout=15):
    return post("/prompt", {"prompt": wf}, timeout=timeout)


def wait_done(pid, timeout=900):
    t0 = time.time()
    while time.time() - t0 < timeout:
        time.sleep(3)
        try:
            h = get("/history/%s" % pid, timeout=15)
        except Exception:  # noqa: BLE001
            continue
        if pid in h:
            return h[pid], time.time() - t0
    return None, time.time() - t0


def extract_image(hist):
    for node_out in (hist.get("outputs") or {}).values():
        for im in (node_out.get("images") or []):
            return im
    return None


def run(label, wf, filename_prefix):
    print("=" * 66)
    print("[%s]" % label)
    wf["9"]["inputs"]["filename_prefix"] = filename_prefix
    t0 = time.time()
    try:
        r = post("/prompt", {"prompt": wf})
    except Exception as exc:  # noqa: BLE001
        print("  ❌ 提交失败: %r" % (exc,))
        return None
    pid = r.get("prompt_id")
    if not pid:
        print("  ❌ 无 prompt_id: %s" % str(r)[:300])
        return None

    hist, elapsed = wait_done(pid)
    if not hist:
        print("  ❌ 超时")
        return None
    status = hist.get("status") or {}
    if status.get("status_str") == "error":
        print("  ❌ 执行失败（%.1f 秒）" % elapsed)
        for m in (status.get("messages") or [])[-3:]:
            print("     %s" % json.dumps(m, ensure_ascii=False)[:280])
        return None

    info = extract_image(hist)
    if not info:
        print("  ❌ 没输出图")
        return None
    p = OUT / info.get("subfolder", "") / info.get("filename")
    try:
        from PIL import Image
        im = Image.open(p)
        size = im.size
    except Exception:  # noqa: BLE001
        size = (0, 0)
    print("  ✅ 耗时 %.1f 秒   尺寸 %dx%d   %.0f KB" % (
        elapsed, size[0], size[1], p.stat().st_size / 1024 if p.exists() else 0))
    return p


# ---------------- D：hires fix ----------------
def wf_hires_fix():
    """SDXL 832x1216 出图 → latent 放大 1.5 → denoise 0.45 二次采样加细节。"""
    return {
        "4": {"class_type": "CheckpointLoaderSimple",
              "inputs": {"ckpt_name": CKPT_SDXL}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": 832, "height": 1216, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode",
              "inputs": {"text": POSITIVE, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode",
              "inputs": {"text": NEGATIVE, "clip": ["4", 1]}},
        # 第一遍：正常出图
        "3": {"class_type": "KSampler",
              "inputs": {"seed": 777, "steps": 28, "cfg": 7.0,
                         "sampler_name": "dpmpp_2m", "scheduler": "karras",
                         "denoise": 1.0, "model": ["4", 0],
                         "positive": ["6", 0], "negative": ["7", 0],
                         "latent_image": ["5", 0]}},
        # latent 放大 1.5 倍 → 1248x1824
        "10": {"class_type": "LatentUpscaleBy",
               "inputs": {"samples": ["3", 0], "scale_by": 1.5,
                          "upscale_method": "nearest-exact"}},
        # 第二遍：低 denoise 精修（把放大后的模糊补成细节）
        "11": {"class_type": "KSampler",
               "inputs": {"seed": 778, "steps": 20, "cfg": 6.5,
                          "sampler_name": "dpmpp_2m", "scheduler": "karras",
                          "denoise": 0.45, "model": ["4", 0],
                          "positive": ["6", 0], "negative": ["7", 0],
                          "latent_image": ["10", 0]}},
        "8": {"class_type": "VAEDecode",
              "inputs": {"samples": ["11", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": "hires", "images": ["8", 0]}},
    }


# ---------------- E：直接 1080x1920 ----------------
def wf_direct_1080():
    return {
        "4": {"class_type": "CheckpointLoaderSimple",
              "inputs": {"ckpt_name": CKPT_SDXL}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": 1080, "height": 1920, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode",
              "inputs": {"text": POSITIVE, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode",
              "inputs": {"text": NEGATIVE, "clip": ["4", 1]}},
        "3": {"class_type": "KSampler",
              "inputs": {"seed": 999, "steps": 28, "cfg": 7.0,
                         "sampler_name": "dpmpp_2m", "scheduler": "karras",
                         "denoise": 1.0, "model": ["4", 0],
                         "positive": ["6", 0], "negative": ["7", 0],
                         "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode",
              "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": "direct1080", "images": ["8", 0]}},
    }


def ffmpeg_upscale(src, dst, w=1080, h=1920):
    """对照：纯 lanczos 缩放 + 轻微锐化。"""
    from manju.tts import ffmpeg_path
    # 先缩放到能覆盖目标（保持比例），再裁切到精确尺寸
    vf = ("scale=%d:%d:force_original_aspect_ratio=increase:flags=lanczos,"
          "crop=%d:%d,unsharp=5:5:0.6" % (w, h, w, h))
    cmd = [ffmpeg_path(), "-y", "-i", str(src), "-vf", vf,
           "-frames:v", "1", str(dst)]
    r = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=180)
    return r.returncode == 0


def main():
    print("ComfyUI:", HOST)
    results = []

    # D
    p = run("D hires fix  832x1216 → 1248x1824", wf_hires_fix(), "hires")
    results.append(("D hires fix", p))

    # E
    p = run("E 直接生成 1080x1920", wf_direct_1080(), "direct1080")
    results.append(("E 直接 1080x1920", p))

    # F：拿 C 那张（832x1216）用 ffmpeg 放大做对照
    src = OUT / "test_00003_.png"
    if src.exists():
        dst = OUT / "ffmpeg_1080.png"
        ok = ffmpeg_upscale(src, dst)
        print("=" * 66)
        print("[F ffmpeg lanczos 放大对照]")
        if ok and dst.exists():
            from PIL import Image
            im = Image.open(dst)
            print("  ✅ 尺寸 %dx%d   %.0f KB" % (im.size[0], im.size[1],
                                                 dst.stat().st_size / 1024))
            results.append(("F ffmpeg lanczos", dst))
        else:
            print("  ❌ 失败")
            results.append(("F ffmpeg lanczos", None))
    else:
        print("[F] 跳过（缺少 test_00003_.png）")

    print()
    print("=" * 66)
    print("汇总：")
    for label, p in results:
        print("  %-24s %s" % (label, ("✅ " + p.name) if p else "❌ 失败"))


if __name__ == "__main__":
    main()
