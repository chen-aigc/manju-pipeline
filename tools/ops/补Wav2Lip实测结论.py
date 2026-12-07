# -*- coding: utf-8 -*-
"""把「本地 Wav2Lip 实测结论」写进扩展开发指南（踩坑清单）。

2026-12-08 实测（RTX 3060 Laptop 6GB / 当前 venv 是 CPU 版 torch）：
    1. 官方仓库 + 权重能装好（权重 415.6MB，从 hf-mirror 拿；
       github release 直下会被断连）
    2. 官方 audio.py 与 librosa>=1.0 不兼容：mel 过滤器位置参数报 TypeError
       → 必须改成关键字参数（sr={...}）
    3. 首次运行会由 face_alignment 下载 s3fd 检测模型（85.7MB，
       从 adrianbulat.com 拉，实测 150KB/s ≈ 10 分钟）
    4. **CPU 版 torch 不可用**：6 秒片段光人脸检测就跑了 14 分钟，
       且最终因为「片段里没有可检出的脸」直接报错
       → 必须装 CUDA 版 torch（约 2.4GB）
    5. Wav2Lip 要求「每一帧都有人脸」——水墨风/阔景/背影镜头不能做口型，
       这决定了它只适合真人剧的近景对白镜
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

GUIDE = Path(r"D:\deepseek文件区\manju\docs\扩展开发指南.md")

ADD = """
#### 形态 A：本地 Wav2Lip 的实测踩坑（2026-12-08）

```bash
# 装好仓库与权重（实测可行的组合）
git clone --depth 1 https://github.com/Rudrabha/Wav2Lip.git D:/AI/Wav2Lip
# 权重 415.6MB：github release 直下会断连，用 hf-mirror
#   https://hf-mirror.com/Nekochu/Wav2Lip/resolve/main/wav2lip_gan.pth
# 依赖：pip install librosa numba face_alignment
# 第一次运行会下 s3fd 检测模型（85.7MB，实测 150KB/s ≈ 10 分钟）
```

**必须打的一个补丁**（官方代码与 librosa>=1.0 不兼容）：

```python
# audio.py 的 _build_mel_basis()
# 旧：librosa.filters.mel(hp.sample_rate, hp.n_fft, n_mels=..., ...)  → TypeError
# 新：librosa.filters.mel(sr=hp.sample_rate, n_fft=hp.n_fft, n_mels=..., ...)
```

**两条硬结论**：

| 结论 | 说明 |
|---|---|
| **必须 GPU** | CPU 版 torch 跑 6 秒片段，光人脸检测就 14 分钟 —— 不可用。要装 CUDA 版 torch（约 2.4GB） |
| **每帧都要有脸** | Wav2Lip 会逐帧检测，任一顿没人脸就直接报错。水墨阔景 / 背影 / 侧身镜头做不了，只适合真人剧近景对白镜 |

所以真人剧的正确用法是：**先挑出「正面近景」的镜，只对这些镜跑口型**，
其余镜头用「旁白 + 背影/远景」规避 —— 这也决定了 `LIPSYNC_PROVIDER=local` 应该按镜调用，
而不是对整集成片调用。
"""


def main():
    t = GUIDE.read_text(encoding="utf-8")
    if "形态 A：本地 Wav2Lip 的实测踩坑" in t:
        print("  - 已记录")
        return 0
    anchor = "#### 形态 B：可灵（Kling Lip-Sync）"
    if anchor not in t:
        print("  ⚠️ 找不到可灵小节锚点")
        return 1
    t = t.replace(anchor, ADD.strip("\n") + "\n\n" + anchor, 1)
    GUIDE.write_text(t, encoding="utf-8")
    print("  ✅ 扩展开发指南：补 Wav2Lip 实测踩坑（librosa 补丁 / s3fd / CPU 不可用 / 每帧有脸）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
