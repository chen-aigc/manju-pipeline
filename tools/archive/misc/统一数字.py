# -*- coding: utf-8 -*-
"""把简历里的 123 端点 / 17 页面统一改成 122 / 18。"""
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


REPLACEMENTS = [
    ("123 个 REST 端点和 17 个管理页面", "122 个 REST 端点和 18 个管理页面"),
    ("110 个 REST 端点和 15 个管理页面", "122 个 REST 端点和 18 个管理页面"),
    ("123 个 REST 端点", "122 个 REST 端点"),
    ("123 个 API 端点", "122 个 API 端点"),
    ("123 个接口", "122 个接口"),
    ("17 个管理页面", "18 个管理页面"),
    ("15 个管理页面", "18 个管理页面"),
]

changed = 0
for i, p in enumerate(doc.paragraphs):
    t = p.text
    if not t:
        continue
    new = t
    for old, rep in REPLACEMENTS:
        new = new.replace(old, rep)
    if new != t:
        set_text(p, new)
        changed += 1
        print("[%d] 已改" % i)
        print("  %s" % new[:110])

doc.save(str(P))
print()
print("共改 %d 处" % changed)
print("✅ 保存")
