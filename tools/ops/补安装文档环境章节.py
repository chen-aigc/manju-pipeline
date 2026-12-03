# -*- coding: utf-8 -*-
r"""把「Python 环境被误删 → 用官方 Python 重建」写进安装文档。

为什么写：
    2026-12-04 火绒把 DSH 运行时的 python.exe 判成 Backdoor/Lotok.AAA 删掉，
    manju\.venv 和 D:\ComfyUI\venv 全部失效（两个 venv 都以它为 base）。
    现在两个环境都改成基于 python.org 官方 Python 3.12.10 重建，
    以后 DSH 升级、运行时装更新都不会再连带弄坏它们。

    这条要写进文档，否则下次再遇到同样症状（"No Python at ..."）会摸不着头脑。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

INSTALL = Path(r"D:\deepseek文件区\manju\docs\安装说明.md")

SECTION = """
---

## 附：虚拟环境必须是「自己的」Python（2026-12-04 踩坑记录）

### 症状

PowerShell 里执行 venv 的 python 时报：

```
No Python at '"C:\\Users\\<用户>\\.dsh\\dsh-runtimes\\...\\python.exe'
```

或者 `pip` 直接报同样的错。

### 原因

`.venv/pyvenv.cfg` 里的 `home` 指向的那个解释器**不见了**。

```ini
home = C:\\Users\\<用户>\\.dsh\\dsh-runtimes\\dsh-primary-runtime\\dependencies\\python
```

常见触发原因：

| 原因 | 说明 |
|---|---|
| **安全软件误删** | 本例：火绒把 `python.exe` 判为 `Backdoor/Lotok.AAA` 直接删掉（该文件带 DeepSeek 官方签名，属误报，但确实被删） |
| DSH 升级 / 重装 | 旧的 runtime 目录被替换，venv 指向的路径失效 |
| 手工移动/清理 | 把 runtime 目录挪走或删了 |

### 正确做法：venv 用官方 Python 建，不要挂到工具链的运行时上

```powershell
# 1) 装官方 Python 3.12（签名为 Python Software Foundation，不会误报）
winget install --id Python.Python.3.12 --scope user

# 2) 用官方解释器建 venv
C:\\Users\\<用户>\\AppData\\Local\\Programs\\Python\\Python312\\python.exe -m venv .venv

# 3) 验证 base 指向官方目录
.venv\\Scripts\\python.exe -c "import sys; print(sys.base_prefix)"
# 期望输出 C:\\Users\\<用户>\\AppData\\Local\\Programs\\Python\\Python312
```

### 本项目两个环境都按这个重建过

| 环境 | 解释器 | 状态 |
|---|---|---|
| `manju\\.venv` | Python 3.12.10（官方） | 依赖已装，617 个测试全过 |
| `D:\\ComfyUI\\venv` | Python 3.12.10（官方） + torch 2.5.1+cu121 | CUDA 可用，出图验证通过（27 秒/张） |

### ComfyUI 的额外注意事项

`ComfyUI/requirements.txt` 里有三行是不带版本约束的 `torch / torchvision / torchaudio`，
直接用它会装成 CPU 版（默认 PyPI 源）。要 GPU 出图必须单独装 CUDA 版：

```powershell
# 先装 CUDA 版 torch
D:\\ComfyUI\\venv\\Scripts\\python.exe -m pip install `
  torch==2.5.1 torchvision==0.20.1 torchaudio==2.5.1 `
  --index-url https://download.pytorch.org/whl/cu121

# 再装其余依赖（requirements 里已剔除 torch 三行）
D:\\ComfyUI\\venv\\Scripts\\python.exe -m pip install -r requirements_nocuda.txt

# 验证
D:\\ComfyUI\\venv\\Scripts\\python.exe -c "import torch; print(torch.__version__, torch.cuda.is_available())"
# 期望 2.5.1+cu121 True
```

另外 `ComfyUI/requirements.txt` 里没有 `requests`，但 `app/frontend_management.py` 会 import 它 ——
启动时会报 `ModuleNotFoundError: No module named 'requests'`，补一条：

```powershell
D:\\ComfyUI\\venv\\Scripts\\python.exe -m pip install requests
```
"""


def main():
    t = INSTALL.read_text(encoding="utf-8")
    if "虚拟环境必须是「自己的」Python" in t:
        print("  已有该章节，跳过")
        return 0
    INSTALL.write_bytes((t.rstrip() + "\n" + SECTION).replace("\r", "").encode("utf-8"))
    print("  ✅ 已追加到 %s" % INSTALL.name)
    print("  新行数: %d" % len(INSTALL.read_text(encoding='utf-8').split("\n")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
