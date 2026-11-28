# -*- coding: utf-8 -*-
"""建 LoRA 训练环境（隔离，不污染 ComfyUI）。

为什么这么做而不是直接 pip install 进 ComfyUI 的 venv：
    ComfyUI venv 里的包是画图管线在用的（transformers 5.22.1 已经很新）。
    sd-scripts（kohya）对版本敏感，直接装很可能把 ComfyUI 搞坏。

做法：
    1. sd-scripts 代码解压到 D:\\train\\sd-scripts
    2. 依赖装到 D:\\train\\env（pip --target 独立目录）
    3. 训练时 PYTHONPATH=D:\\train\\env，torch 复用 ComfyUI venv 的 cu121 版本
       这样：
         · ComfyUI 的 site-packages 一个字都不动
         · 不用重新下载 2.5 GB 的 torch
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

TRAIN_ROOT = Path(r"D:\train")
SD = TRAIN_ROOT / "sd-scripts"
ENV = TRAIN_ROOT / "env"
COMFY_PY = Path(r"D:\ComfyUI\venv\Scripts\python.exe")
ZIP = TRAIN_ROOT / "sd-scripts.zip"
URLS = [
    "https://github.com/kohya-ss/sd-scripts/archive/refs/heads/master.zip",
    "https://ghproxy.net/https://github.com/kohya-ss/sd-scripts/archive/refs/heads/master.zip",
    "https://gh-proxy.com/https://github.com/kohya-ss/sd-scripts/archive/refs/heads/master.zip",
]


def say(msg):
    print(msg, flush=True)


def download():
    TRAIN_ROOT.mkdir(parents=True, exist_ok=True)
    if ZIP.exists() and ZIP.stat().st_size > 100_000:
        say("  ✅ 已有下载好的 zip（%d KB）" % (ZIP.stat().st_size // 1024))
        return True
    for url in URLS:
        try:
            say("  下载 %s" % url[:70])
            t0 = time.time()
            urllib.request.urlretrieve(url, ZIP)
            size = ZIP.stat().st_size
            if size < 100_000:
                raise IOError("下载文件太小：%d 字节" % size)
            say("  ✅ 下载完成 %d KB，用时 %.1f 秒" % (size // 1024, time.time() - t0))
            return True
        except Exception as exc:  # noqa: BLE001
            say("  ⚠️ 失败：%r" % exc)
            if ZIP.exists():
                ZIP.unlink()
    return False


def extract():
    if SD.exists() and (SD / "train_network.py").exists():
        say("  ✅ sd-scripts 已解压")
        return True
    if not ZIP.exists():
        return False
    tmp = TRAIN_ROOT / "_unzip"
    if tmp.exists():
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ZIP) as z:
        z.extractall(tmp)
    inner = next(p for p in tmp.iterdir() if p.is_dir())
    if SD.exists():
        import shutil
        shutil.rmtree(SD, ignore_errors=True)
    inner.rename(SD)
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)
    ok = (SD / "train_network.py").exists()
    say("  %s 解压到 %s" % ("✅" if ok else "❌", SD))
    return ok


def install():
    req = SD / "requirements.txt"
    if not req.exists():
        say("  ❌ 找不到 requirements.txt")
        return False
    # 读出来看看有没有 torch —— 有 torch 就跳过，避免重下 2.5 GB
    lines = [ln.strip() for ln in req.read_text(encoding="utf-8").splitlines()]
    has_torch = any(ln.lower().startswith("torch") for ln in lines)
    say("  requirements 共 %d 行，含 torch：%s" % (len(lines), has_torch))

    # 过滤掉 torch / torchvision / torchaudio（用 ComfyUI 的）
    filtered = [ln for ln in lines
                if ln and not ln.startswith("#")
                and not ln.lower().startswith(("torch", "torchvision",
                                               "torchaudio", "xformers"))]
    ENV.mkdir(parents=True, exist_ok=True)
    args = [str(COMFY_PY), "-m", "pip", "install", "--target", str(ENV),
            "--no-warn-script-location", "--upgrade",
            "-i", "https://pypi.tuna.tsinghua.edu.cn/simple"]
    args += filtered
    say("  安装依赖（%d 个包）…" % len(filtered))
    t0 = time.time()
    p = subprocess.run(args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    tail = (p.stdout or "")[-1200:] + (p.stderr or "")[-600:]
    say("  退出码 %d，用时 %.0f 秒" % (p.returncode, time.time() - t0))
    if p.returncode != 0:
        say("  ---- 输出尾部 ----")
        for ln in tail.splitlines()[-15:]:
            say("   " + ln)
        return False
    say("  ✅ 依赖装好")
    return True


def verify():
    """用 PYTHONPATH 指向 env，验证能 import 且 torch 是 CUDA 版。"""
    code = (
        "import sys, torch\n"
        "print('torch', torch.__version__, 'cuda', torch.cuda.is_available())\n"
        "import diffusers, accelerate, transformers\n"
        "print('diffusers', diffusers.__version__)\n"
        "print('accelerate', accelerate.__version__)\n"
        "print('transformers', transformers.__version__)\n"
        "import library\n"
        "print('sd-scripts library OK')\n"
    )
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ENV)
    env["PYTHONIOENCODING"] = "utf-8"
    p = subprocess.run([str(COMFY_PY), "-c", code], capture_output=True,
                       text=True, encoding="utf-8", errors="replace",
                       cwd=str(SD), env=env)
    say("  验证输出：")
    for ln in (p.stdout or "").splitlines():
        say("    " + ln)
    if p.returncode != 0:
        say("  ---- 错误 ----")
        for ln in (p.stderr or "").splitlines()[-25:]:
            say("    " + ln)
        return False
    return True


def main():
    say("=" * 60)
    say("  建 LoRA 训练环境（隔离，不改 ComfyUI）")
    say("=" * 60)
    say("  目标目录: %s" % TRAIN_ROOT)
    say("  Python  : %s" % COMFY_PY)
    say("")

    if not COMFY_PY.exists():
        say("  ❌ 找不到 ComfyUI 的 python")
        return 1
    if not download():
        say("  ❌ 下载失败，网络问题，稍后重试")
        return 1
    if not extract():
        return 1
    if not install():
        return 1
    ok = verify()
    say("")
    say("=" * 60)
    say("  %s" % ("✅ 训练环境就绪" if ok else "❌ 环境有问题"))
    say("=" * 60)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
