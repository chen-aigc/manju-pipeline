# -*- coding: utf-8 -*-
"""把前端重构写进简历。

不新增条目（3 页已经排满），改两条现有内容：
    第 20 条「技术栈」——把「238 KB 单页应用」换成模块化的描述
    第 8 条「容器化」——镜像 263 MB → 633 MB，加上瘦身的原因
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


# ---- 第 20 条：技术栈里的前端描述 ----
OLD20 = ("· 技术栈：Python（FastAPI 128 端点 / 多线程 / 文件锁）、"
         "原生 JS 单页应用（238 KB，零框架零构建）、"
         "SQLite（用量审计 + WAL 并发）/JSON 持久化、ffmpeg、"
         "PyTorch 生态、Docker（多阶段构建 / 镜像 263 MB / 健康检查）、"
         "Linux / Windows 双平台")
NEW20 = ("· 技术栈：Python（FastAPI 128 端点 / 多线程 / 文件锁）、"
         "原生 ES Module 前端（18 页 / 27 个模块 / 零框架零构建，"
         "接口层统一封装、hash 路由、XSS 转义、轮询随页面销毁）、"
         "SQLite（用量审计 + WAL 并发）/JSON 持久化、ffmpeg、"
         "PyTorch 生态、Docker（多阶段构建 / 镜像 633 MB / 健康检查）、"
         "Linux / Windows 双平台")

# ---- 第 8 条：容器化 ----
OLD8 = ("· 容器化交付：Dockerfile + .dockerignore 打成 263 MB 镜像，"
        "挂载 projects/models 目录实现数据与代码分离；"
        "容器化过程中暴露了 requirements.txt 缺 python-multipart——"
        "本地因装其他包顺带装上而无法复现，只有干净镜像才能发现，"
        "这也是容器化最实际的价值")
NEW8 = ("· 容器化交付：Dockerfile + .dockerignore 打包并挂载 projects/models "
        "实现数据与代码分离；过程中暴露 requirements.txt 缺 python-multipart"
        "（本地被其他包顺带装上，只有干净镜像能发现）；"
        "后又发现镜像里 apt 装 ffmpeg 既慢又胖——改用 imageio-ffmpeg 自带二进制后"
        "镜像 1.02 GB → 633 MB、构建从卡死变 60 秒")

# ---- 新增一条：前端重构（放到技术栈前面）----
NEW_ITEM = ("· 前端重构：把 222 KB 单文件（4623 行 / 131 个全局函数 / "
            "55 处裸 fetch）拆成 27 个模块 18 个页面，入口降到 0.9 KB；"
            "接口统一封装、XSS 转义、路由级清理（轮询随页面销毁）、"
            "服务端对前端资源加 no-store 解决 ES Module 缓存导致「改了没生效」；"
            "过程中修掉成片识别失败、表格横向裁切、图片路径 404 三个存量 bug")


def find_para(pred):
    for p in doc.paragraphs:
        if pred(p.text.strip()):
            return p
    return None


changed = 0

p20 = find_para(lambda t: t.startswith("· 技术栈："))
if p20 and p20.text.strip() == OLD20:
    set_text(p20, NEW20)
    changed += 1
    print("✅ 技术栈条目已更新")
elif p20:
    print("⚠️ 技术栈内容不匹配，当前：")
    print("   " + p20.text[:120])

p8 = find_para(lambda t: t.startswith("· 容器化交付："))
if p8 and p8.text.strip() == OLD8:
    set_text(p8, NEW8)
    changed += 1
    print("✅ 容器化条目已更新")
elif p8:
    print("⚠️ 容器化内容不匹配")

# 插到「技术栈」前面
if p20 is not None:
    from copy import deepcopy
    from docx.text.paragraph import Paragraph

    new_p = deepcopy(p20._p)
    p20._p.addprevious(new_p)
    np = Paragraph(new_p, p20._parent)
    set_text(np, NEW_ITEM)
    changed += 1
    print("✅ 已插入「前端重构」条目")

doc.save(str(P))
print()
print("共改 %d 处" % changed)

# 复查
d2 = Document(str(P))
print()
print("=== 相关条目 ===")
for p in d2.paragraphs:
    t = p.text.strip()
    if t.startswith("· 前端重构") or t.startswith("· 技术栈") \
            or t.startswith("· 容器化"):
        print("  [%d字] %s" % (len(t), t[:110]))
