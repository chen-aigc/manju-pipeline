# -*- coding: utf-8 -*-
"""训练月白角色 LoRA（SD1.5 / Counterfeit-V2.5）。

为什么参数这么选（6 GB 显存的红线）：
    · 512x768 而不是 768x1024：显存按面积涨，6 GB 上 512 才是安全区
    · network_dim=32：角色 LoRA 的常用值，16 偏弱（学不像），64 过拟合
    · batch_size=1 + 梯度累积 2：等效 batch 2，显存只要 1 份
    · --gradient_checkpointing + --sdpa：省显存的标配，速度略降
    · --cache_latents：图片只有 32 张，latent 缓存后每步不用再过 VAE
    · max_train_steps=1200：32 张 × repeat10 = 320 步/轮，1200 步约 7.5 轮，
      对 32 张的集合是「够学不至于背下来」的量级
    · --shuffle_caption + --keep_tokens=2：打乱 caption 词序但保住
      「触发词 + 1girl」，避免模型把词序当特征

为什么用 --target 目录 + PYTHONPATH 而不是装进 ComfyUI：
    ComfyUI 的 transformers 是 5.22（很新），sd-scripts 依赖链未必兼容。
    装到独立目录后 sys.path 里 env 优先、torch 仍来自 ComfyUI venv，
    两边互不影响；训完把 venv 目录删掉也不影响画图。
"""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

TRAIN_ROOT = Path(r"D:\train")
SD = TRAIN_ROOT / "sd-scripts"
ENV = TRAIN_ROOT / "env"
DATASET = TRAIN_ROOT / "dataset"
OUTPUT = TRAIN_ROOT / "output"
LOGS = TRAIN_ROOT / "logs"
COMFY_PY = Path(r"D:\ComfyUI\venv\Scripts\python.exe")
BASE_MODEL = Path(r"D:\ComfyUI\ComfyUI\models\checkpoints\Counterfeit-V2.5_fp16.safetensors")
COMFY_LORA_DIR = Path(r"D:\ComfyUI\ComfyUI\models\loras")

JOB_NAME = "yuebai_v1"


def say(msg):
    print(msg, flush=True)


def check():
    problems = []
    if not COMFY_PY.exists():
        problems.append("找不到 ComfyUI python")
    if not (SD / "train_network.py").exists():
        problems.append("sd-scripts 没装好")
    if not (ENV / "diffusers").exists():
        problems.append("训练依赖没装好（env/diffusers 不存在）")
    if not BASE_MODEL.exists():
        problems.append("找不到底模 %s" % BASE_MODEL)
    n_img = len(list(DATASET.glob("10_yuebai/*.png")))
    if n_img < 8:
        problems.append("训练集只有 %d 张" % n_img)
    if problems:
        for p in problems:
            say("  ❌ %s" % p)
        return False
    say("  ✅ 前置检查通过（底模 %.1f GB / 训练图 %d 张）"
        % (BASE_MODEL.stat().st_size / 1024 ** 3, n_img))
    return True


def build_cmd(extra=None):
    cmd = [
        str(COMFY_PY), "-m", "accelerate.commands.launch",
        "--num_cpu_threads_per_process", "2",
        "--mixed_precision", "fp16",
        "train_network.py",
        "--pretrained_model_name_or_path", str(BASE_MODEL),
        "--train_data_dir", str(DATASET),
        "--output_dir", str(OUTPUT),
        "--output_name", JOB_NAME,
        "--logging_dir", str(LOGS),
        "--resolution", "512,768",
        "--network_module", "networks.lora",
        "--network_dim", "32",
        "--network_alpha", "16",
        "--learning_rate", "1e-4",
        "--unet_lr", "1e-4",
        "--text_encoder_lr", "5e-5",
        "--optimizer_type", "AdamW",
        "--lr_scheduler", "cosine",
        "--lr_warmup_steps", "100",
        "--max_train_steps", "1200",
        "--train_batch_size", "1",
        "--gradient_accumulation_steps", "2",
        "--mixed_precision", "fp16",
        "--save_precision", "fp16",
        "--gradient_checkpointing",
        "--sdpa",
        "--cache_latents",
        "--cache_latents_to_disk",
        "--shuffle_caption",
        "--keep_tokens", "2",
        "--save_every_n_epochs", "2",
        "--save_model_as", "safetensors",
        "--seed", "42",
        # ⚠️ 必须是 0（2026-11-28 实测的性能关键点）：
        #     Windows 上 DataLoader 用 spawn 起子进程，32 张图这么小的数据集
        #     光进程间传数据就把 GPU 饿死了 —— 采样时 GPU 利用率只有 24%。
        #        workers=2  → 14.49 秒/步（1200 步 4.8 小时）
        #        workers=0  → 1.44 秒/步（1200 步 29 分钟，正式训练实测；
#                    探针 2 步测到 0.65 偏乐观，不可用于报时）
        #     同样参数只改这一项，快 14 倍。这是本次训练最关键的一次调参。
        "--max_data_loader_n_workers", "0",
        "--no_metadata",
        "--sample_prompts", str(make_sample_prompts()),
        # 1200 步只有 3.75 轮，按 epoch 采样太粗，改成按步
        "--sample_every_n_steps", "400",
    ]
    if extra:
        cmd += extra
    return cmd


def make_sample_prompts():
    """训练过程中抽样出图，能中途看出学得怎么样。"""
    p = TRAIN_ROOT / "sample_prompts.txt"
    cap = ("ybwoman, 1girl, brown hair, low ponytail, indigo ribbon, "
           "beige cross-collar hanfu, wide sleeves, upper body, "
           "bamboo forest, soft light")
    lines = [
        cap,
        "ybwoman, 1girl, close-up, face focus, snow, night",
        "ybwoman, 1girl, full body, standing, indoor, warm lamp light",
    ]
    p.write_text("\n".join(lines), encoding="utf-8")
    return p


def main():
    say("=" * 66)
    say("  训练 月白 角色 LoRA（SD1.5 / Counterfeit-V2.5）")
    say("=" * 66)
    if not check():
        return 1

    OUTPUT.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    log_path = LOGS / ("train_%s.log" % time.strftime("%Y%m%d_%H%M%S"))

    env = os.environ.copy()
    env["PYTHONPATH"] = str(ENV)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    # 6 GB 卡，让 torch 别预分配太多显存
    env["PYTORCH_CUDA_ALLOC_CONF"] = "max_split_size_mb:128"
    env["HF_HUB_DISABLE_TELEMETRY"] = "1"
    # HuggingFace 直连在国内不通（实测 HEAD 请求超时 5 次、每次 60 秒）。
    # sd-scripts 训练 SD1.5 时要拉 CLIP tokenizer（openai/clip-vit-large-patch14
    # 的 vocab.json / merges.txt / tokenizer_config.json，合计 1.7 MB），
    # 所以必须换镜像，否则会卡在下载上 6 分钟然后退出。
    env.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
    # 下载慢一点没关系，别因为超时直接失败
    env["HF_HUB_DOWNLOAD_TIMEOUT"] = "60"
    env["HF_HUB_ETAG_TIMEOUT"] = "60"

    smoke = os.environ.get("SMOKE") == "1"
    extra = []
    if smoke:
        # 冒烟模式：只跑 2 步、不出抽样图，用来验证参数/显存/依赖
        extra = ["--max_train_steps", "2", "--save_every_n_epochs", "99"]
        say("  ⚠️ 冒烟模式：只跑 2 步，不产出可用 LoRA")
    cmd = build_cmd(extra)
    say("  工作目录: %s" % SD)
    say("  日志    : %s" % log_path)
    say("  训练集  : %d 张 / 1200 步" % len(list(DATASET.glob("10_yuebai/*.png"))))
    say("")
    say("  开始训练（预计 10~40 分钟，6 GB 卡）…")
    say("-" * 66)

    t0 = time.time()
    with open(log_path, "w", encoding="utf-8", errors="replace") as log:
        proc = subprocess.Popen(cmd, cwd=str(SD), env=env,
                                stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8",
                                errors="replace", bufsize=1)
        last_print = 0.0
        for line in proc.stdout:
            log.write(line)
            log.flush()
            s = line.rstrip()
            # 只打印有信息量的行，别把进度条刷屏
            if any(k in s for k in ("steps:", "epoch", "loss=", "Error",
                                    "error", "Traceback", "CUDA out of memory",
                                    "saving", "model saved", "writing")):
                now = time.time()
                if "steps:" in s and now - last_print < 15:
                    continue
                last_print = now
                say("  " + s[:160])
        proc.wait()

    cost = time.time() - t0
    say("-" * 66)
    say("  退出码 %d，耗时 %.1f 分钟" % (proc.returncode, cost / 60))

    made = sorted(OUTPUT.glob("%s*.safetensors" % JOB_NAME))
    if not made:
        say("  ❌ 没有产出 LoRA 文件，看日志：%s" % log_path)
        return 1

    final = made[-1]
    say("  ✅ 产出: %s（%.1f MB）" % (final.name, final.stat().st_size / 1024 / 1024))

    # 复制到 ComfyUI 的 loras 目录，便利验证
    try:
        COMFY_LORA_DIR.mkdir(parents=True, exist_ok=True)
        dst = COMFY_LORA_DIR / final.name
        shutil.copy2(final, dst)
        say("  ✅ 已复制到 ComfyUI: %s" % dst)
    except Exception as exc:  # noqa: BLE001
        say("  ⚠️ 复制到 ComfyUI 失败（不影响训练结果）：%r" % exc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
