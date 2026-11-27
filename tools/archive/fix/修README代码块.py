# -*- coding: utf-8 -*-
"""按行号重写 README 的「快速开始 → 方式二」段落。

用行号而不是字符串匹配：前一次因为模板里少一个换行就没匹配上。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
F = chr(96) * 3
P = Path(r"D:\deepseek文件区\manju\README.md")

lines = P.read_text(encoding="utf-8").split("\n")

# 定位：从 "### 方式一：本地安装" 到 "**镜像" 之前
start = None
end = None
for i, ln in enumerate(lines):
    if ln.strip() == "### 方式一：本地安装" and start is None:
        start = i
    if start is not None and ln.startswith("**镜像") and end is None:
        end = i
        break

if start is None or end is None:
    print("❌ 定位失败 start=%r end=%r" % (start, end))
    sys.exit(1)

print("替换第 %d ~ %d 行（共 %d 行）" % (start + 1, end, end - start))

NEW = f"""### 方式一：本地安装

{F}bash
# 1. 安装（自动建虚拟环境、装依赖）
python 安装.py

# 2. 配置密钥
cp .env.example .env
# 编辑 .env，填入 ARK_API_KEY / VOLC_TTS_TOKEN / LLM_API_KEY

# 3. 启动
python 启动.py
{F}

浏览器打开 <http://127.0.0.1:8501>

### 方式二：Docker（推荐，不用配环境）

{F}bash
# 构建（首次约 3 分钟；之后只重跑 COPY 层，十几秒）
docker build -t manju:latest .

# 运行
docker run -d --name manju -p 8501:8501 \\
  -e ARK_API_KEY=your_key \\
  -e VOLC_TTS_TOKEN=your_token \\
  -v D:/path/to/projects:/app/projects \\
  manju:latest
{F}
""".split("\n")

lines[start:end] = NEW

t = "\n".join(lines)

# 镜像说明更新
t = t.replace(
    "**镜像 263 MB**（python:3.12-slim + ffmpeg + 依赖，不含模型）。",
    "**镜像约 1 GB 磁盘 / 263 MB 层内容**（python:3.12-slim + 依赖，不含模型）。\n"
    "ffmpeg 用 `imageio-ffmpeg` 自带的二进制，镜像里不装系统 ffmpeg——\n"
    "少一个 apt 层，构建不用去 deb.debian.org 拉索引（国内网络实测会卡几分钟）。")

P.write_text(t, encoding="utf-8")

print("✅ 已重写")
print("   README: %d 字" % len(t))
print("   代码块边界: %d（%s）" % (t.count(F),
                                   "偶数 ✅" if t.count(F) % 2 == 0 else "❌"))
print()
i = t.find("### 方式一：本地安装")
j = t.find("**镜像约 1 GB")
print("=== 结果 ===")
print(t[i:j])
