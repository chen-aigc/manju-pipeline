# -*- coding: utf-8 -*-
"""简历扩充 B：项目经验里加两个新场景。"""
import sys

sys.stdout.reconfigure(encoding='utf-8')

from docx import Document
from docx.text.paragraph import Paragraph
from pathlib import Path

P = Path(r'D:\deepseek文件区\resume\chen-aigc_AI漫剧管线架构_简历.docx')
doc = Document(str(P))


def add_after(anchor_para, text):
    import copy
    new_p = copy.deepcopy(anchor_para._p)
    anchor_para._p.addnext(new_p)
    para = Paragraph(new_p, anchor_para._parent)
    for r in para.runs:
        r.text = ""
    if para.runs:
        para.runs[0].text = text
    else:
        para.text = text
    return para


# 找「项目状态」段，在它前面插入新场景
anchor = None
for p in doc.paragraphs:
    if p.text.strip().startswith('· 项目状态'):
        anchor = p
        break

if anchor is None:
    print("❌ 找不到项目状态")
    sys.exit(1)

TEXT_S4 = (
    "· 场景四 · 同一角色跨镜换了衣服：单镜生成时每镜独立跑 prompt，"
    "同一「青年剑客」在 3 个镜头里分别是浅蓝长袍 / 深红披风 / 深蓝长袍。"
    "原因是 prompt 里只写了角色名没写外形，模型每次自由发挥。改成两层保障："
    "① 剧本新增 character_profiles 字段存外形描述；② 首跑时为每个角色生成"
    "定妆照并缓存，之后每镜自动把定妆照作为参考图传入（支持多角色多图，"
    "上限 3 张）。追加成本仅每个角色 ¥0.20 一次"
)

TEXT_S5 = (
    "· 场景五 · 交付环节靠人理文件：40 张图 + 21 段视频 + 18 句配音手工整理"
    "成能交给剪辑师的状态要半小时，且每次命名不一致。做成导出模块：自动"
    "扫描 images/images_v2/videos_videos_v2 等多版本目录，按镜号归档到"
    "六个标准子目录，生成 manifest.json（含每镜的景别/场景/角色/台词/时长）、"
    "timeline.csv（Excel 直接打开）、SRT 字幕、说明文档和自检清单"
    "（列出哪些镜缺视频需用静态图），最后打包 zip。40 镜 221 MB 导出耗时 7.6 秒"
)

# 插入（先插 S5 再插 S4，因为都是插到同一个 anchor 前面）
p5 = add_after(anchor, TEXT_S5)
add_after(anchor, TEXT_S4)

print("✅ 场景四、场景五 已插入")

doc.save(str(P))
print("✅ 已保存")

# 验证
doc2 = Document(str(P))
for p in doc2.paragraphs:
    t = p.text.strip()
    if t.startswith('· 场景') or t.startswith('· 项目状态'):
        print('  %s' % t[:60])
