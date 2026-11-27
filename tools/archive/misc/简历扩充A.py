# -*- coding: utf-8 -*-
"""简历扩充：加素材包交付、人工素材管线、视频校验。"""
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


def add_after(anchor_para, text):
    """在指定段落后插入新段落（复制样式）。"""
    import copy
    new_p = copy.deepcopy(anchor_para._p)
    anchor_para._p.addnext(new_p)
    from docx.text.paragraph import Paragraph
    para = Paragraph(new_p, anchor_para._parent)
    # 清空再写
    for r in para.runs:
        r.text = ""
    if para.runs:
        para.runs[0].text = text
    else:
        para.text = text
    return para


# 定位
idx = {}
for i, p in enumerate(doc.paragraphs):
    t = p.text.strip()
    if t.startswith('· 用量审计'):
        idx['usage'] = i
    elif t.startswith('· 质量保障'):
        idx['qc'] = i
    elif t.startswith('· 项目状态'):
        idx['status'] = i

print("定位：", idx)
print()

# ================================================================
# 1. 核心技能：在「用量审计」后加「素材交付」和「人工与 AI 协同」
# ================================================================
TEXT_DELIVERY = (
    "· 素材交付：一键导出标准化素材包（分镜图 / 视频片段 / 配音 / 字幕 / "
    "时间轴 + manifest.json + timeline.csv + 说明文档 + 自检清单），可直接交给"
    "外部剪辑团队在剪映/PR 里使用；支持按项目·集数导出并打包 zip"
)

TEXT_HUMAN = (
    "· 人工与 AI 协同：人工素材（图/视频/配音）优先于 AI 生成，支持自动分类"
    "（按后缀分目录）、智能命名识别（shot_01 / 第1镜 / 镜1 / s01_02 等多种写法）、"
    "认不出时进入待确认队列并给相似度推荐镜号；人工图自动登记为角色定妆照；"
    "无效文件写进待办而非中断流水线"
)

if 'usage' in idx:
    anchor = doc.paragraphs[idx['usage']]
    add_after(anchor, TEXT_DELIVERY)
    print("✅ 素材交付 已插入")
    # 重新定位（插入后索引会变）
    for i, p in enumerate(doc.paragraphs):
        if p.text.strip().startswith('· 素材交付'):
            anchor2 = p
            break
    add_after(anchor2, TEXT_HUMAN)
    print("✅ 人工与 AI 协同 已插入")

doc.save(str(P))
print()
print("✅ 已保存")
