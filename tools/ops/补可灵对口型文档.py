# -*- coding: utf-8 -*-
"""把「可灵对口型」写进扩展开发指南的对口型一节。

重点写清一个容易被忽略的前提：
    可灵只收公网视频 URL（没有文件上传接口），所以必须把视频临时挂到公网目录。
    这是「绑 API」真正的工作量所在，不是写几行请求代码。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

GUIDE = Path(r"D:\deepseek文件区\manju\docs\扩展开发指南.md")

OLD_HEAD = "### 对口型（已实现）"
NEW_BLOCK = """### 对口型（已实现，三种形态）

| 形态 | 依赖 | 成本 | 适合 |
|---|---|---|---|
| `local` | 本地 Wav2Lip（`inference.py` + `wav2lip_gan.pth`） | 免费 | 有显卡的开发机、批量出片 |
| `kling` | 可灵 API（复用 `KLING_API_KEY`）+ 一个公网目录 | 可灵按积分扣 | 已有可灵账号、要高质量 |
| `http` | 任意「上传视频+音频 → 轮询 → 下载」的接口 | 0.5~2 元/分钟 | HeyGen / 闪剪 / 智影 / EMO / 自建代理 |

#### 形态 B：可灵（Kling Lip-Sync）

官方接口（2026-12 核对 <https://kling.ai/document-api/api/video/lip-sync>）：

```
POST /v1/videos/identify-face            video_url  → session_id + face_data[].face_id
POST /v1/videos/advanced-lip-sync        session_id + face_choose[] → task_id
GET  /v1/videos/advanced-lip-sync/{id}   → task_status(succeed/failed) / task_result.videos[].url
```

**必须先知道的两个硬限制**（决定了怎么配）：

```
① 视频只能传「公网可访问 URL」或可灵自己生成的 video_id —— 没有文件上传接口
   → 所以我们把视频临时拷到「被 nginx 暴露的目录」，对齐完立刻删
② 音频可以 Base64（≤5MB、2~60 秒）→ 小文件直接内联，不用托管
③ 一次只能对一张脸；视频要求 2~60 秒、边长 ≥512px、720p/1080p
```

配置（`.env`）：

```bash
LIPSYNC_PROVIDER=kling
KLING_API_KEY=...                        # 出视频那个 key，直接复用
KLING_BASE_URL=https://api-beijing.klingai.com

# 公网目录：本地目录 ↔ nginx 暴露的 URL（两个要对应）
LIPSYNC_PUBLIC_DIR=D:/www/tmp/lipsync
LIPSYNC_PUBLIC_URL=https://chen-itops.cn/tmp/lipsync
```

nginx 侧对应配置（宝塔 → 网站 → 配置文件里加）：

```nginx
location /tmp/lipsync/ {
    alias D:/www/tmp/lipsync/;     # Linux 上写 /www/wwwroot/tmp/lipsync/
    autoindex off;
}
```

> **安全提示**：这个目录是临时素材中转站，文件名带随机前缀，任务结束会被删。
> 不要把它做成 `autoindex on`，也不要放长期文件。

**没配公网目录会怎样**：`available()` 返回 False；强行跑则报错并提示两条出路
（配公网目录，或改用 `local` 形态）。

#### 设计约定（三种形态共用）

```
· 失败不阻断交付：对口型失败就交付原成片，日志说明原因，不能让整集卡住
· 产物原子替换：先下到 .tmp 再 replace
· 成本按分钟记账（LIPSYNC_PRICE_MIN）
· 临时挂到公网的素材，无论成败都在 finally 里删掉
```

**测试**：`tests/test_lipsync.py`（11 条，通用/本地/HTTP）+ `tests/test_lipsync_kling.py`（6 条，可灵全链路与失败分支）。
"""


def main():
    t = GUIDE.read_text(encoding="utf-8")
    start = t.find(OLD_HEAD)
    if start < 0:
        print("  ⚠️ 找不到「对口型」小节")
        return 1
    end = t.find("\n---\n", start)
    if end < 0:
        end = len(t)
    if "形态 B：可灵" in t[start:end]:
        print("  - 已包含可灵说明")
        return 0
    t = t[:start] + NEW_BLOCK + t[end:]
    GUIDE.write_text(t, encoding="utf-8")
    print("  ✅ 扩展开发指南：对口型改成三种形态（含可灵的 URL 托管坑与 nginx 配置）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
