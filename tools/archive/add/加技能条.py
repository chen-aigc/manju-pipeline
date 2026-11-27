# -*- coding: utf-8 -*-
"""往核心技能里加：用量审计 + 画风治理。"""
import copy
import sys

sys.stdout.reconfigure(encoding='utf-8')

from docx import Document
from pathlib import Path

P = Path(r'D:\deepseek文件区\resume\chen-aigc_AI漫剧管线架构_简历.docx')
doc = Document(str(P))

# 找「· 成本与资源」这一条作为模板和插入点
target_idx = None
for i, p in enumerate(doc.paragraphs):
    if p.text.strip().startswith('· 成本与资源'):
        target_idx = i
        break

if target_idx is None:
    print("❌ 找不到「成本与资源」段落")
    sys.exit(1)

print("找到插入点：段落[%d]" % target_idx)
print("原文：", doc.paragraphs[target_idx].text[:80])
print()

# 新增两条
NEW1 = ("· 用量审计：SQLite 用量库逐次记录 token / 图数 / 视频秒数 / "
        "字符数 / 金额 / 耗时 / 状态，支持按项目·阶段·服务商·日期多维查询与"
        "按天聚合；成本用微元整数存储避免浮点误差，WAL 模式支持多进程并发写，"
        "记账失败不影响主流程")

NEW2 = ("· 画风治理：全局画风后缀（5 个预设 + 自定义文本）自动注入所有出图 "
        "prompt，一处修改全局生效；解决模型默认画风与项目风格不一致的问题")

# 复制模板段落的格式
tpl = doc.paragraphs[target_idx]

# 在 target 后面插入两段
new_para1 = copy.deepcopy(tpl._p)
new_para2 = copy.deepcopy(tpl._p)
tpl._p.addnext(new_para2)
tpl._p.addnext(new_para1)

# 重新取段落对象
from docx.text.paragraph import Paragraph
p1 = Paragraph(new_para1, tpl._parent)
p2 = Paragraph(new_para2, tpl._parent)

# 写文字（保留第一个 run 的格式）
for para, text in ((p1, NEW1), (p2, NEW2)):
    if para.runs:
        for j, run in enumerate(para.runs):
            run.text = text if j == 0 else ""
    else:
        para.text = text

doc.save(str(P))

print("✅ 已插入两条新技能")
print()
print("新增：")
print(" ", NEW1[:70], "...")
print(" ", NEW2[:70], "...")
print()
print("当前核心技能列表：")
in_skills = False
for p in doc.paragraphs:
    t = p.text.strip()
    if t == '核心技能':
        in_skills = True
        continue
    if t == '项目经验':
        break
    if in_skills and t:
        print("  ", t[:78])
