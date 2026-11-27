# -*- coding: utf-8 -*-
"""把简历压回 3 页。

新增「前端重构」条目后溢出到 4 页。压缩策略：
    1. 前端重构：191 → 约 120 字（保留数字，删掉过程描述）
    2. 容器化：213 → 约 160 字（瘦身过程简述）
    3. 技术栈：213 → 约 175 字（前端描述精简）
    4. 项目状态：393 → 约 320 字（这条最长，砍掉重复的单价罗列）
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
from docx import Document

P = Path(r"D:\deepseek文件区\resume\chen-aigc_AI漫剧管线架构_简历.docx")
doc = Document(str(P))


def set_text(para, text):
    if para.runs:
        b = para.runs[0].bold
        for j, run in enumerate(para.runs):
            run.text = text if j == 0 else ""
            run.bold = b
    else:
        para.text = text


REPL = [
    # 前端重构：191 → 120
    ("· 前端重构：",
     "· 前端重构：222 KB 单文件（4623 行 / 131 个全局函数 / 55 处裸 fetch）"
     "拆成 27 个模块 18 个页面，入口降到 0.9 KB；接口统一封装、XSS 转义、"
     "轮询随页面销毁；服务端加 no-store 解决 ES Module 缓存导致「改了没生效」"),

    # 容器化：213 → 165
    ("· 容器化交付：",
     "· 容器化交付：Dockerfile + .dockerignore 打包，挂载 projects/models "
     "实现数据与代码分离；暴露 requirements.txt 缺 python-multipart"
     "（本地被顺带装上，只有干净镜像能发现）；改用 imageio-ffmpeg 自带二进制"
     "替代 apt 装 ffmpeg，镜像 1.02 GB → 633 MB、构建从卡死变 60 秒"),

    # 技术栈：213 → 180
    ("· 技术栈：",
     "· 技术栈：Python（FastAPI 128 端点 / 多线程 / 文件锁）、原生 ES Module "
     "前端（18 页 / 27 模块 / 零构建）、SQLite（用量审计 + WAL）/JSON 持久化、"
     "ffmpeg、PyTorch 生态、Docker（镜像 633 MB / 健康检查）、Linux / Windows 双平台"),
]


def find(prefix):
    for p in doc.paragraphs:
        if p.text.strip().startswith(prefix):
            return p
    return None


for prefix, new in REPL:
    p = find(prefix)
    if p is None:
        print("⚠️ 找不到 %s" % prefix)
        continue
    old_len = len(p.text)
    set_text(p, new)
    print("%s %d → %d 字" % (prefix, old_len, len(new)))

# 项目状态：压缩到 320 左右
p = find("· 项目状态：")
if p:
    old = p.text
    new = ("· 项目状态：已完成端到端真实产出——Seedream 5.5 出图（15.2 秒/张）、"
           "Seedance 2.5 图生视频（80.5 秒/条）、火山 TTS 配音、"
           "ffmpeg 合成；一集 40 镜图 + 21 镜视频实跑成本 ¥168、"
           "把视频占比 95% 的账算清后压到 ¥92。开源仓库 + 85 秒成片 + 43 页复盘。"
           "已交付的干净样本：镜 01–21 全套水墨素材（1080×1920）")
    set_text(p, new)
    print("· 项目状态 %d → %d 字" % (len(old), len(new)))

doc.save(str(P))

total = sum(len(x.text) for x in doc.paragraphs)
print()
print("总字数: %d" % total)
