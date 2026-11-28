# -*- coding: utf-8 -*-
"""用 ComfyUI 验证 LoRA 效果：训前 vs 训后，脸像不像（量化）。

为什么改走 ComfyUI（原来写的是 diffusers，弃用）：
    diffusers 加载 LoRA 需要 peft；peft 又会把 transformers 一起升级，
    升完 transformers 5.24 要求 torch>=2.6，而 ComfyUI 的 torch 是 2.5.1+cu121
    —— 直接报「Disabling PyTorch」，整条链路废掉。
    ComfyUI 自己就有 LoraLoader 节点，不需要 peft，反而更贴近生产路径
    （项目出图本来就走 ComfyUI 的 API）。

指标口径（和之前量「跨镜换脸」完全一致）：
    取生成图的第一张脸，和 8 张 chars_lib2/月白 参考图算最大 ArcFace 余弦。
    参考值：分镜图 vs 角色参考图 中位 0.32；同角色参考图之间 中位 0.71。
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

import cv2
import numpy as np

COMFY = "http://127.0.0.1:8188"
OUT_DIR = Path(r"D:\deepseek文件区\manju\_comfy_out")
REF_DIR = Path(r"D:\deepseek文件区\manju\projects\断剑月白\chapter_001\chars_lib2\月白")
CKPT = "Counterfeit-V2.5_fp16.safetensors"
LORA = "yuebai_v1.safetensors"

# 两边 prompt 完全一致，只有触发词之差 —— 这样比较才公平。
# 用 close-up 是因为 insightface 对动漫全身图的人脸检出率很低
# （之前实测 10 张动漫图只检出 4 张），脸太小就测不出，会得出假结论。
_CORE = ("close-up, face focus, brown hair, low ponytail, indigo ribbon, "
         "beige cross-collar hanfu, upper body, soft light, best quality")
POS_LORA = "ybwoman, 1girl, " + _CORE
POS_BASE = "1girl, " + _CORE
NEG = "lowres, bad anatomy, extra fingers, watermark, text, multiple views"


def api(path, payload=None):
    url = COMFY + path
    if payload is None:
        with urllib.request.urlopen(url, timeout=30) as r:
            return json.loads(r.read())
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


def build_workflow(positive, with_lora, seed, prefix):
    """最小 txt2img 工作流（ComfyUI API 格式）。"""
    wf = {
        "1": {"class_type": "CheckpointLoaderSimple",
              "inputs": {"ckpt_name": CKPT}},
        "2": {"class_type": "CLIPTextEncode",
              "inputs": {"text": positive,
                         "clip": ["4", 1] if with_lora else ["1", 1]}},
        "3": {"class_type": "CLIPTextEncode",
              "inputs": {"text": NEG,
                         "clip": ["4", 1] if with_lora else ["1", 1]}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": 512, "height": 768, "batch_size": 1}},
    }
    model_src = ["1", 0]
    if with_lora:
        wf["4"] = {"class_type": "LoraLoader",
                   "inputs": {"model": ["1", 0], "clip": ["1", 1],
                              "lora_name": LORA,
                              "strength_model": 0.85,
                              "strength_clip": 0.85}}
        model_src = ["4", 0]
    wf["6"] = {"class_type": "KSampler",
               "inputs": {"model": model_src, "positive": ["2", 0],
                          "negative": ["3", 0], "latent_image": ["5", 0],
                          "seed": seed, "steps": 24, "cfg": 7.0,
                          "sampler_name": "euler", "scheduler": "normal",
                          "denoise": 1.0}}
    wf["7"] = {"class_type": "VAEDecode",
               "inputs": {"samples": ["6", 0], "vae": ["1", 2]}}
    wf["8"] = {"class_type": "SaveImage",
               "inputs": {"images": ["7", 0], "filename_prefix": prefix}}
    return wf


def run_one(positive, with_lora, seed, prefix, timeout=180):
    wf = build_workflow(positive, with_lora, seed, prefix)
    resp = api("/prompt", {"prompt": wf})
    pid = resp.get("prompt_id")
    if not pid:
        raise RuntimeError("提交失败: %s" % str(resp)[:300])

    t0 = time.time()
    while time.time() - t0 < timeout:
        time.sleep(1.0)
        hist = api("/history/%s" % pid)
        if pid in hist:
            outs = hist[pid].get("outputs") or {}
            files = []
            for node in outs.values():
                for im in node.get("images") or []:
                    files.append(OUT_DIR / im.get("subfolder", "") / im["filename"])
            return files
    raise TimeoutError("等了 %d 秒没出图" % timeout)


def load_img(path):
    buf = np.fromfile(str(path), dtype=np.uint8)
    return cv2.imdecode(buf, cv2.IMREAD_COLOR) if buf.size else None


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print("=" * 66)
    print("  LoRA 效果验证（ComfyUI 出图 + ArcFace 量化）")
    print("=" * 66)

    # 服务 + LoRA 检查
    try:
        obj = api("/object_info/LoraLoader")
        names = (obj.get("LoraLoader", {})
                 .get("input", {}).get("required", {})
                 .get("lora_name", [[]])[0])
        print("  ComfyUI 可见 LoRA: %s" % ("、".join(names) if names else "（无）"))
        if LORA not in names:
            print("  ❌ ComfyUI 里看不到 %s，训练产物没复制过去？" % LORA)
            return 1
    except Exception as exc:  # noqa: BLE001
        print("  ❌ ComfyUI 接口不通: %r" % exc)
        return 1

    from insightface.app import FaceAnalysis

    app = FaceAnalysis(name="buffalo_l", providers=["CPUExecutionProvider"])
    app.prepare(ctx_id=-1, det_size=(640, 640))

    refs = []
    for f in sorted(REF_DIR.iterdir()):
        if f.suffix.lower() not in (".png", ".jpg", ".jpeg"):
            continue
        img = load_img(f)
        faces = app.get(img) if img is not None else []
        if faces:
            refs.append(faces[0].normed_embedding)
    print("  参考图: %d 张（chars_lib2/月白）" % len(refs))
    if not refs:
        return 1
    ref_mat = np.stack(refs)

    def gen_and_score(tag, positive, with_lora, n=3):
        vals = []
        for i in range(n):
            seed = 1000 + i
            try:
                files = run_one(positive, with_lora, seed, tag)
            except Exception as exc:  # noqa: BLE001
                print("     ❌ 第 %d 张失败: %r" % (i + 1, exc))
                continue
            for p in files:
                img = load_img(p)
                faces = app.get(img) if img is not None else []
                if not faces:
                    print("     %-22s 没检出脸" % p.name)
                    continue
                e = faces[0].normed_embedding
                sim = float((ref_mat @ e).max())
                vals.append(sim)
                print("     %-22s 最像参考图 %.3f" % (p.name, sim))
        return vals

    print()
    print("  [A] 基线（不加 LoRA）")
    a = gen_and_score("baseline", POS_BASE, False)
    print()
    print("  [B] 训后（加 yuebai_v1，strength 0.85）")
    b = gen_and_score("lora", POS_LORA, True)

    def stat(v):
        if not v:
            return "（无数据）"
        arr = np.array(v)
        return "平均 %.3f / 中位 %.3f / 最高 %.3f" % (arr.mean(), np.median(arr), arr.max())

    print()
    print("=" * 66)
    print("  结果（ArcFace 余弦，越大越像）")
    print("=" * 66)
    print("  基线（不加 LoRA）: %s" % stat(a))
    print("  训后（加 LoRA）  : %s" % stat(b))
    if a and b:
        print("  提升            : %+.3f" % (float(np.mean(b)) - float(np.mean(a))))
    print()
    print("  参考：分镜图 vs 角色参考图 中位 0.32 ｜ 参考图之间 中位 0.71")

    (OUT_DIR / "lora_verify.json").write_text(json.dumps(
        {"baseline": a, "lora": b,
         "baseline_stat": stat(a), "lora_stat": stat(b)},
        ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
