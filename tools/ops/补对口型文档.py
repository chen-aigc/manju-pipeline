# -*- coding: utf-8 -*-
"""把「对口型」从「未实现」更新成「已实现（local / http 两种形态）」。

涉及：
    docs/扩展开发指南.md   「### 对口型」整节重写：加配置项、协议假定、失败降级说明
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

GUIDE = Path(r"D:\deepseek文件区\manju\docs\扩展开发指南.md")

NEW_SECTION = """### 对口型（已实现）

真人剧的语音是 TTS 合成的，画面里的人嘴不会动 —— 必须对一遍口型。
`src/manju/plugins/edit/lipsync.py` 已实现两种形态，用 `LIPSYNC_PROVIDER` 选：

| 形态 | 依赖 | 成本 | 适合 |
|---|---|---|---|
| `local` | 本地 Wav2Lip（`inference.py` + `wav2lip_gan.pth`） | 免费 | 有显卡的开发机、批量出片 |
| `http` | 任意「上传视频+音频 → 轮询 → 下载」的接口 | 0.5~2 元/分钟 | HeyGen / 闪剪 / 腾讯智影 / 阿里 EMO / 自建代理 |

**配置（`.env`）**：

```bash
# 形态一：本地 Wav2Lip
LIPSYNC_PROVIDER=local
WAV2LIP_DIR=D:/AI/Wav2Lip            # 含 inference.py 的仓库目录
WAV2LIP_PYTHON=                      # 可选，默认当前解释器
WAV2LIP_CHECKPOINT=                  # 可选，默认 <WAV2LIP_DIR>/checkpoints/wav2lip_gan.pth
WAV2LIP_EXTRA_ARGS=                  # 可选，如 "--resize_factor 2"（6GB 显存建议）

# 形态二：云端 / 自建接口
LIPSYNC_PROVIDER=http
LIPSYNC_ENDPOINT=https://your-api/lipsync
LIPSYNC_API_KEY=xxx
LIPSYNC_POLL_INTERVAL=5              # 秒
LIPSYNC_TIMEOUT=900                  # 秒，超时放弃
LIPSYNC_PRICE_MIN=1.0                # 每分钟价格，用于成本记账
```

**http 形态的协议假定**（大多数平台都长这样；接新平台只需改 `_http_submit/_http_poll`）：

```
POST endpoint   multipart: video + audio   → {"id": "..."} 或直接 {"video_url": ...}
GET  endpoint/{id}                          → {"status": "processing|done|failed", "video_url": "..."}
GET  video_url                              → 视频二进制
```

**设计约定**（和管线其他环节一致，写进代码了）：

```
· 失败不阻断交付：对口型失败就交付原成片，日志说明原因，不能让整集卡住
· 产物原子替换：先下到 .tmp 再 replace
· 成本按分钟记账（LIPSYNC_PRICE_MIN），跑完能进账本
```

**没配好会怎样**：`available()` 返回 False，管线自动退回普通剪辑，不报错。
**测试**：`tests/test_lipsync.py`（11 条，覆盖配置判定、Wav2Lip 命令拼装、
HTTP 提交/轮询/下载、超时与失败、以及 build() 的降级行为）。
"""


def main():
    t = GUIDE.read_text(encoding="utf-8")
    start = t.find("### 对口型")
    if start < 0:
        print("  ⚠️ 找不到「### 对口型」")
        return 1
    # 到下一个 "---" 分隔线的前面
    end = t.find("\n---\n", start)
    if end < 0:
        end = len(t)
    old = t[start:end]
    if "已实现" in old.split("\n")[0]:
        print("  - 已是新版")
        return 0
    t = t[:start] + NEW_SECTION + t[end:]
    GUIDE.write_text(t, encoding="utf-8")
    print("  ✅ 扩展开发指南：「对口型」改写为已实现（local/http + 配置 + 协议 + 降级）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
