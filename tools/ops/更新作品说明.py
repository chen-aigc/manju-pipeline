# -*- coding: utf-8 -*-
"""更新《作品说明_AI漫剧管线.docx》里的规模数字。

策略：优先做 run 级替换（保留段落内其他 run 的格式）；
整个 old 跨 run 时才退化为「整段重写」（并把内容塞进第一个 run）。
表格单元格里的段落也一起处理。
"""
import sys
from pathlib import Path

from docx import Document

sys.stdout.reconfigure(encoding="utf-8")

DOCX = Path(r"D:\deepseek文件区\resume\作品说明_AI漫剧管线.docx")

PAIRS = [
    ("28,014 行 Python，97 个文件", "34,185 行 Python，119 个文件"),
    ("9 类，47 个可替换实现", "10 类，54 个可替换实现"),
    ("128 个 REST 端点", "135 个 REST 端点"),
    ("81 个测试/验证脚本", "456 个 pytest 测试，50% 代码覆盖"),
    ("47 个 AI 实现", "54 个 AI 实现"),
    ("128 个接口", "135 个接口"),
    ("2.8 万行", "3.4 万行"),
    ("122 个接口", "135 个接口"),
]


def all_paragraphs(doc):
    """文档正文 + 所有表格单元格里的段落。"""
    for p in doc.paragraphs:
        yield p
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    yield p


doc = Document(str(DOCX))
counts = {old: 0 for old, _ in PAIRS}

for para in all_paragraphs(doc):
    full = para.text
    if not full:
        continue
    for old, new in PAIRS:
        if old not in full:
            continue
        # 先试 run 级替换
        done = False
        for run in para.runs:
            if old in run.text:
                run.text = run.text.replace(old, new)
                counts[old] += 1
                done = True
        if not done:
            # 跨 run：整段重写（格式退化为第一个 run）
            replaced = full.replace(old, new)
            if para.runs:
                para.runs[0].text = replaced
                for r in para.runs[1:]:
                    r.text = ""
                counts[old] += 1
                done = True
        if done:
            break

for old, n in counts.items():
    mark = "✅" if n else "⚠️"
    print("  %s %-28s 替换 %d 处" % (mark, old[:26], n))

doc.save(str(DOCX))

# 校验
doc2 = Document(str(DOCX))
text = "\n".join(p.text for p in all_paragraphs(doc2))
print()
print("=== 残留检查 ===")
bad = [k for k, _ in PAIRS if k in text]
print("  残留: %s" % (bad if bad else "无 ✅"))
