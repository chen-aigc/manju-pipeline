# -*- coding: utf-8 -*-
"""给第 2 页留余量，确保 WPS 打开也是 2 页。

方法：
    1. 行距从 1.05 收到 1.0
    2. 段落间距微调
    3. 自我评价合并两条相近的
"""
import sys

from docx import Document
from docx.shared import Pt

sys.stdout.reconfigure(encoding='utf-8')

PATH = r'D:\deepseek文件区\resume\chen-aigc_AI漫剧管线架构_简历.docx'
doc = Document(PATH)

# ---------- 1. 全局行距收紧 ----------
style = doc.styles['Normal']
old_spacing = style.paragraph_format.line_spacing
style.paragraph_format.line_spacing = 1.0
print("  行距: %s → 1.0" % old_spacing)

# ---------- 2. 逐段微调间距 ----------
for p in doc.paragraphs:
    pf = p.paragraph_format
    t = p.text.strip()

    if not t:
        continue

    # 章节标题
    if t in ('个人简介', '核心技能', '项目经验', '实习经历',
             '教育背景', '技能证书', '自我评价'):
        pf.space_before = Pt(5)
        pf.space_after = Pt(1.5)
        continue

    # 项目/经历小标题
    if ('独立设计与开发' in t or '独立开发与云端部署' in t
            or '运维实习生' in t or '计算机应用技术' in t):
        pf.space_before = Pt(3)
        pf.space_after = Pt(1)
        continue

    # 姓名
    if t == 'chen-aigc':
        pf.space_after = Pt(0.5)
        continue

    # 求职意向
    if t.startswith('求职意向'):
        pf.space_after = Pt(0.5)
        continue

    # 联系方式
    if '【已移除】' in t:
        pf.space_after = Pt(3)
        continue

    # 普通 bullet：压到最小
    pf.space_before = Pt(0)
    pf.space_after = Pt(0.5)

# ---------- 3. 合并自我评价最后两条 ----------
# 找到「能诚实评估边界」和「对 AI 内容生产」两条
p_honest = None
p_interest = None

for p in doc.paragraphs:
    t = p.text
    if t.startswith('· 能诚实评估边界'):
        p_honest = p
    elif t.startswith('· 对 AI 内容生产的工程化问题'):
        p_interest = p

if p_honest is not None and p_interest is not None:
    # 把兴趣那条删掉，内容并入诚实那条（简短化）
    from docx.oxml.ns import qn

    for r in list(p_honest.runs):
        r._element.getparent().remove(r._element)

    r0 = p_honest.add_run('· ')
    r0.font.size = Pt(9)
    r0.font.name = '微软雅黑'
    r0.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

    r1 = p_honest.add_run('能诚实评估边界：')
    r1.font.size = Pt(9)
    r1.font.bold = True
    r1.font.name = '微软雅黑'
    r1.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

    r2 = p_honest.add_run(
        '清楚项目当前验证到什么程度、哪些部分只有架构没有真实数据支撑，'
        '不做超出实际的表述。对 AI 内容生产的工程化问题有持续兴趣——'
        '模型能力会变，但「异构能力的编排、结果的可控与可追溯」是长期问题。')
    r2.font.size = Pt(9)
    r2.font.name = '微软雅黑'
    r2.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

    p_interest._element.getparent().remove(p_interest._element)
    print("  ✅ 自我评价 5 条 → 4 条")

doc.save(PATH)
print()
print("已保存:", PATH)

# 验证
d2 = Document(PATH)
print("段落数:", len([p for p in d2.paragraphs if p.text.strip()]))
print("行距:", d2.styles['Normal'].paragraph_format.line_spacing)
