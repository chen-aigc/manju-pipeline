# -*- coding: utf-8 -*-
"""压回 2 页：精简新增内容和项目状态。"""
import sys

sys.stdout.reconfigure(encoding='utf-8')

from docx import Document
from pathlib import Path

P = Path(r'D:\deepseek文件区\resume\chen-aigc_AI漫剧管线架构_简历.docx')
doc = Document(str(P))


def set_text(para, text):
    if para.runs:
        for j, run in enumerate(para.runs):
            run.text = text if j == 0 else ""
    else:
        para.text = text


# 找目标段落
idx_usage = idx_style = idx_status = None
for i, p in enumerate(doc.paragraphs):
    t = p.text.strip()
    if t.startswith('· 用量审计'):
        idx_usage = i
    elif t.startswith('· 画风治理'):
        idx_style = i
    elif t.startswith('· 项目状态'):
        idx_status = i

print("找到：")
print("  用量审计 [%s]" % idx_usage)
print("  画风治理 [%s]" % idx_style)
print("  项目状态 [%s]" % idx_status)
print()

# 精简版
USAGE = ("· 用量审计：SQLite 用量库逐次记录 token/图数/秒数/字数/金额/耗时，"
         "支持按项目·阶段·服务商·日期聚合；微元整数存储规避浮点误差，"
         "WAL 并发写，记账失败不影响主流程")

STYLE = ("· 画风治理：全局画风后缀（5 预设 + 自定义）自动注入所有出图 prompt，"
         "一处修改全局生效")

STATUS = ("· 项目状态：已完成端到端真实产出——火山方舟 Seedream 5.5 出图"
          "（¥0.20/张）、Seedance 2.5-flash 首帧图生视频（约 ¥1.0/秒）、"
          "豆包语音 2.0 配音（4.5 元/万字符），产出《断剑月白》第一章 21 镜"
          "图文素材、18 句带情绪配音与 85 秒成片，单集成本精确落库。"
          "累计调用百余次并据此校准预算模型；模型的不确定性（同 seed 不可复现、"
          "双人手部易崩、情绪参数须显式传 scale）均实测记录归档。")

if idx_usage is not None:
    set_text(doc.paragraphs[idx_usage], USAGE)
    print("✅ 精简「用量审计」")
if idx_style is not None:
    set_text(doc.paragraphs[idx_style], STYLE)
    print("✅ 精简「画风治理」")
if idx_status is not None:
    set_text(doc.paragraphs[idx_status], STATUS)
    print("✅ 精简「项目状态」")

doc.save(str(P))
print()
print("✅ 已保存")
