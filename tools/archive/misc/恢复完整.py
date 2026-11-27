# -*- coding: utf-8 -*-
"""恢复完整信息，做成 3 页完整版。

之前为了压 2 页删掉/缩短的内容都恢复。
"""
import sys

sys.stdout.reconfigure(encoding='utf-8')

from docx import Document
from pathlib import Path

P = Path(r'D:\deepseek文件区\resume\chen-aigc_AI漫剧管线架构_简历.docx')
doc = Document(str(P))


def set_text(para, text):
    if para.runs:
        b = para.runs[0].bold
        for j, run in enumerate(para.runs):
            run.text = text if j == 0 else ""
            run.bold = b
    else:
        para.text = text


# 完整版内容（恢复被压缩的部分）
FULL = {
    '· 素材交付': (
        "· 素材交付：一键导出标准化素材包——自动扫描 images / images_v2 / "
        "videos / videos_v2 等多版本目录，按镜号归档到「分镜图 / 视频片段 / "
        "配音 / 字幕 / 时间轴」五个标准子目录，附 manifest.json（每镜的景别、"
        "场景、角色、台词、起始时间、时长）、timeline.csv（Excel 直接打开）、"
        "SRT 字幕、说明文档和自检清单（列出哪些镜缺视频需用静态图），最后打包"
        "zip。设计目标是让外部剪辑团队拿到就能开工，不需要再问任何问题"
    ),
    '· 人工与 AI 协同': (
        "· 人工与 AI 协同：人工素材（图 / 视频 / 配音）优先于 AI 生成，按后缀"
        "自动分类归档，智能识别多种命名写法（shot_01 / 第1镜 / 镜1 / s01_02 / "
        "video_07 等）；认不出的进入待确认队列并在 Web 端展示缩略图和相似度推荐"
        "镜号，人工点选认领即可；人工图自动登记为角色定妆照；无效文件写进待办"
        "清单而非中断整条流水线"
    ),
    '· 场景四': (
        "· 场景四 · 同一角色跨镜换了衣服：每镜独立跑 prompt，同一「青年剑客」在"
        "三个镜头里分别是浅蓝长袍 / 深红披风 / 深蓝长袍——prompt 里只写了角色名"
        "没写外形，模型每次自由发挥。改成两层保障：① 剧本新增 character_profiles "
        "字段存年龄/发型/服装/配饰；② 首跑为每个角色生成定妆照并缓存，之后每镜"
        "自动把定妆照作为参考图传入（支持多角色多图，上限 3 张）。"
        "追加成本只有每个角色 ¥0.20 一次，但解决了整部作品的视觉一致性"
    ),
    '· 场景五': (
        "· 场景五 · 交付环节靠人理文件：40 张图 + 21 段视频 + 18 句配音手工整理"
        "成能交给剪辑师的状态要半小时，且每次命名不一致导致交接反复扯皮。"
        "做成导出模块：自动扫描多版本目录、按镜号归档、生成时间轴和说明文档、"
        "自检缺失项、打包 zip。40 镜 221 MB 导出耗时 7.6 秒。"
        "这是把「能做」变成「能交出去」的关键一环"
    ),
    '· 风格与一致性': (
        "· 风格与一致性：① 全局画风后缀（5 预设 + 自定义）自动注入所有出图 "
        "prompt，一处修改全局生效；② 场景色调约束——剧本声明每个场景的色温/"
        "光线/天气，出图时自动拼接，消除同场景不同镜的色温突变；③ 角色定妆照"
        "自动生成——首跑为每个角色生成定妆照并缓存，每镜自动带参考图（支持多角色"
        "多图），解决跨镜服装/脸不一致；④ 一致性巡检——出图后算色彩指纹找离群"
        "镜头，可选用定妆照自动重做；⑤ 视频崩坏检测——抽首/中/尾三帧比对相似度，"
        "漂移过大写入待办"
    ),
}

changed = 0
for p in doc.paragraphs:
    t = p.text.strip()
    for key, text in FULL.items():
        if t.startswith(key):
            set_text(p, text)
            changed += 1
            print("✅ 恢复 %s（%d 字）" % (key, len(text)))
            break

doc.save(str(P))
print()
print("共恢复 %d 段" % changed)
