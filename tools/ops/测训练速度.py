# -*- coding: utf-8 -*-
"""测训练速度：不同参数组合下每秒能跑几步。

背景（2026-11-28 实测）：
    默认参数（512x768 / batch1 / 梯度累积2 / 梯度检查点 / 训文本编码器）
    在这一台 3060 Laptop 6 GB 上是 **14.36 秒/步**。
    1200 步 = 5 小时，不可接受。

这个脚本短测几组参数（每组 3 步），挑出最快又不 OOM 的组合。
注意：只测速度，不看效果；选完再用最优参数跑正式训练。
"""
import os
import re
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

SD = Path(r"D:\train\sd-scripts")
ENV = Path(r"D:\train\env")
DATASET = Path(r"D:\train\dataset")
OUTPUT = Path(r"D:\train\output_probe")
LOGS = Path(r"D:\train\logs")
COMFY_PY = Path(r"D:\ComfyUI\venv\Scripts\python.exe")
BASE = Path(r"D:\ComfyUI\ComfyUI\models\checkpoints\Counterfeit-V2.5_fp16.safetensors")


def run_case(name, extra, steps=3, timeout=900):
    OUTPUT.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    log = LOGS / ("probe_%s.log" % name)
    cmd = [
        str(COMFY_PY), "-m", "accelerate.commands.launch",
        "--num_cpu_threads_per_process", "2",
        "--mixed_precision", "fp16",
        "train_network.py",
        "--pretrained_model_name_or_path", str(BASE),
        "--train_data_dir", str(DATASET),
        "--output_dir", str(OUTPUT),
        "--output_name", "probe_%s" % name,
        "--logging_dir", str(LOGS / "tb"),
        "--network_module", "networks.lora",
        "--network_dim", "32",
        "--network_alpha", "16",
        "--learning_rate", "1e-4",
        "--optimizer_type", "AdamW",
        "--lr_scheduler", "cosine",
        "--max_train_steps", str(steps),
        "--save_every_n_epochs", "99",
        "--seed", "42",
        "--max_data_loader_n_workers", "2",
        "--no_metadata",
        "--cache_latents",
        "--cache_latents_to_disk",
    ] + extra

    env = os.environ.copy()
    env["PYTHONPATH"] = str(ENV)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
    env["PYTORCH_CUDA_ALLOC_CONF"] = "max_split_size_mb:128"

    try:
        p = subprocess.run(cmd, cwd=str(SD), env=env, capture_output=True,
                           text=True, encoding="utf-8", errors="replace",
                           timeout=timeout)
        text = (p.stdout or "") + (p.stderr or "")
        log.write_text(text, encoding="utf-8")
    except subprocess.TimeoutExpired:
        print("  %-26s 超时（>%d 秒），判定为太慢" % (name, timeout))
        return None

    if "out of memory" in text.lower():
        print("  %-26s ❌ 显存不足" % name)
        return None

    # 从 tqdm 行里取最后一个 s/it
    hits = re.findall(r"([\d.]+)s/it", text)
    it_s = re.findall(r"([\d.]+)it/s", text)
    per = None
    if hits:
        per = float(hits[-1])
    elif it_s:
        per = 1.0 / float(it_s[-1])
    if per is None:
        print("  %-26s ⚠️ 没测到速度（看日志 %s）" % (name, log.name))
        return None
    print("  %-26s %.2f 秒/步 → 600 步约 %.0f 分钟" % (name, per, per * 600 / 60))
    return per


def main():
    print("=" * 72)
    print("  训练速度探针（每组 3 步，只看速度）")
    print("=" * 72)

    base = ["--resolution", "512,512", "--train_batch_size", "1",
            "--gradient_accumulation_steps", "1", "--sdpa",
            "--mixed_precision", "fp16", "--save_precision", "fp16"]
    ckpt = base + ["--gradient_checkpointing"]
    unet = base + ["--network_train_unet_only"]

    cases = [
        ("A_512_b1_ckpt", ckpt),
        ("B_512_b1_ckpt_unetonly", ckpt + ["--network_train_unet_only"]),
        ("C_512_b1_nockpt", base),
        ("D_512_b1_nockpt_unetonly", unet),
        ("E_512_b2_ckpt", ["--resolution", "512,512",
                           "--train_batch_size", "2",
                           "--gradient_accumulation_steps", "1",
                           "--sdpa", "--mixed_precision", "fp16",
                           "--save_precision", "fp16",
                           "--gradient_checkpointing"]),
    ]

    results = {}
    for name, extra in cases:
        print()
        print("  [%s]" % name)
        per = run_case(name, extra)
        if per:
            results[name] = per

    print()
    print("=" * 72)
    print("  结果（越小越快）")
    print("=" * 72)
    for name, per in sorted(results.items(), key=lambda x: x[1]):
        print("  %-26s %.2f 秒/步   600 步 = %.0f 分钟   1200 步 = %.0f 分钟"
              % (name, per, per * 600 / 60, per * 1200 / 60))
    if results:
        best = min(results, key=results.get)
        print()
        print("  ✅ 最快: %s（%.2f 秒/步）" % (best, results[best]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
