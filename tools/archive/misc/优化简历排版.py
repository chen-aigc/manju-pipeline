# -*- coding: utf-8 -*-
"""微调简历排版，压缩到 2 页。"""
import sys

from docx import Document
from docx.shared import Pt, Cm
from docx.oxml.ns import qn

sys.stdout.reconfigure(encoding='utf-8')

PATH = r'D:\deepseek文件区\resume\chen-aigc_AI漫剧管线架构_简历.docx'
doc = Document(PATH)

# ---------- 1. 全局行距收紧 ----------
style = doc.styles['Normal']
style.paragraph_format.line_spacing = 1.05
style.paragraph_format.space_after = Pt(0.5)
style.font.size = Pt(9)

# ---------- 2. 逐段调整 ----------
for p in doc.paragraphs:
    text = p.text.strip()
    if not text:
        continue

    pf = p.paragraph_format

    # 标题段（个人简介/核心技能/项目经验等）
    is_section = text in (
        '个人简介', '核心技能', '项目经验', '实习经历',
        '教育背景', '技能证书', '自我评价')

    if is_section:
        pf.space_before = Pt(6)
        pf.space_after = Pt(2)
        for run in p.runs:
            run.font.size = Pt(10.5)
        continue

    # 姓名
    if text == 'chen-aigc':
        pf.space_after = Pt(1)
        continue

    # 求职意向
    if text.startswith('求职意向'):
        pf.space_after = Pt(0.5)
        for run in p.runs:
            run.font.size = Pt(10)
        continue

    # 联系方式
    if '【已移除】' in text:
        pf.space_after = Pt(4)
        for run in p.runs:
            run.font.size = Pt(8.5)
        continue

    # 项目标题行（含 "　　" 或 "|" 分隔）
    if ('独立设计与开发' in text or '独立开发与云端部署' in text
            or '运维实习生' in text or '计算机应用技术' in text):
        pf.space_before = Pt(4)
        pf.space_after = Pt(1.5)
        continue

    # 普通内容
    pf.space_before = Pt(0)
    pf.space_after = Pt(1)
    for run in p.runs:
        # 保持标签的粗体，但缩小字号
        if run.font.bold:
            run.font.size = Pt(9)
        else:
            run.font.size = Pt(9)

# ---------- 3. 页边距收窄 ----------
sec = doc.sections[0]
sec.top_margin = Cm(1.2)
sec.bottom_margin = Cm(1.2)
sec.left_margin = Cm(1.6)
sec.right_margin = Cm(1.6)

doc.save(PATH)
print("已优化:", PATH)

# 验证
d2 = Document(PATH)
print("段落数:", len([p for p in d2.paragraphs if p.text.strip()]))
print("行距:", d2.styles['Normal'].paragraph_format.line_spacing)
print("字号:", d2.styles['Normal'].font.size.pt, "pt")
