# -*- coding: utf-8 -*-
"""给简历补第 4 页内容：能力边界 / 部署上手 / 可演示 / 成本模型 / 交付物 / 实测边界。

背景：
    WPS 渲染比 LibreOffice 宽，3 页塞不下（差 2 条内容）。
    决定接受 4 页，但第 4 页只有 2 条内容太空 —— 补上有实质价值的信息。

补的内容都是「小公司老板 / 技术负责人」真正会问的：
    能做什么、要多好的机器、能演示什么、多少钱、交付什么、哪些没解决
"""
import copy
import sys
from pathlib import Path

from docx import Document
from docx.text.paragraph import Paragraph

sys.stdout.reconfigure(encoding="utf-8")

DOCX = Path(r"D:\deepseek文件区\resume\chen-aigc_AI漫剧管线架构_简历.docx")
doc = Document(str(DOCX))

# 找格式模板：标题段 和 正文条目段
heading_tpl = None
body_tpl = None
for p in doc.paragraphs:
    t = p.text.strip()
    if heading_tpl is None and t in ("技术决策与取舍", "自我评价"):
        heading_tpl = p
    if body_tpl is None and t.startswith("· ") and p.runs:
        body_tpl = p
    if heading_tpl is not None and body_tpl is not None:
        break

if heading_tpl is None or body_tpl is None:
    raise SystemExit("找不到格式模板")

SECTIONS = [
    ("能力边界", [
        "· 输入一段小说（3000–8000 字），输出一集成片（1080p）+ 标准化素材包（分镜图 / 视频片段 / 配音 / 字幕 / 时间轴）",
        "· 附加能力：3D 场景渲染（Blender）、电台节目（TTS + BGM + 字幕）、AI 多 Agent 狼人杀沙盒（6 个模型对局，规则引擎纯代码判定）",
    ]),
    ("部署与上手", [
        "· 一台普通办公电脑就够，不需要显卡：出图 / 视频 / 配音全走云端 API，本地只跑编排与 ffmpeg 合成",
        "· Docker 镜像 633 MB，一条命令启动；.env 填 3 个 key 即可跑真实任务",
        "· mock 插件零成本走通全链路（约 10 分钟、花 0 元），不填任何 key 也能先看效果",
        "· 想省 API 费：可切本地 ComfyUI 出图（需 8GB+ 显存），业务代码 0 改动",
    ]),
    ("可现场演示", [
        "· Web 端 18 个页面：总览 / 任务 / 章节 / 审核 / 成本 / 资源 / 版本 / 快照 / 回收站 / 用户 / 记忆 / 设置…",
        "· 单镜重做：改 seed、换供应商、换提示词，即时出图并保留历史版本",
        "· 成本账本：逐次记账，可按项目 / 阶段 / 服务商 / 日期聚合，支持导出 Excel",
        "· 版本回滚：任选历史版本恢复，误删走回收站",
    ]),
    ("成本模型", [
        "· 出图 ¥0.20/张 × 40 = ¥8；视频 ¥4.02/4 秒 × 21 段 = ¥84；配音 ¥4.5/万字 ≈ ¥0.45",
        "· 一集约 ¥92；40 镜全做动态视频约 ¥168。人工外包参照：4.5 小时 × ¥60 = ¥438",
        "· 视频占成本 95% —— 所以「不是每镜都做视频」是省钱关键，只给该动的镜做动态",
    ]),
    ("交付物清单", [
        "· 分镜图 40 张 / 视频片段 21 段 / 配音 18 句 / SRT 字幕 / 时间轴 CSV / manifest.json / 说明文档",
        "· 打包 zip：40 镜 221 MB，导出耗时 7.6 秒；外部剪辑团队拿到即可开工",
    ]),
    ("实测边界（没解决的问题）", [
        "· 只完整跑通过 1 集（40 镜脚本 + 21 镜真图 + 85 秒成片），更多集数未验证",
        "· 双人同框手部崩坏率 43%，改局部特写后归零，代价是镜头语言变单一",
        "· 写实度到照片级会被图生视频以「检测到真实人像」拒绝，必须保持风格化",
        "· 美术方向反复改才是真实成本，管线解决不了审美判断",
        "· 3D 场景未上主线：Blender 搭一个可用场景 1–3 天，AI 出图 15 秒一张，性价比低",
    ]),
]

# 从最后一个有内容的段落开始往后追加
last = doc.paragraphs[-1]
anchor = last
added = 0

for title, items in SECTIONS:
    # 标题
    new_p = copy.deepcopy(heading_tpl._p)
    anchor._p.addnext(new_p)
    para = Paragraph(new_p, heading_tpl._parent)
    para.runs[0].text = title
    for r in para.runs[1:]:
        r.text = ""
    anchor = para
    added += 1

    # 条目
    for it in items:
        new_p = copy.deepcopy(body_tpl._p)
        anchor._p.addnext(new_p)
        para = Paragraph(new_p, body_tpl._parent)
        para.runs[0].text = it
        for r in para.runs[1:]:
            r.text = ""
        anchor = para
        added += 1

doc.save(str(DOCX))

doc2 = Document(str(DOCX))
total = sum(len(p.text) for p in doc2.paragraphs)
print("  ✅ 追加 %d 段" % added)
print("  总字数: %d" % total)
print()
print("=== 新增内容首行 ===")
for title, _ in SECTIONS:
    print("  · %s" % title)
