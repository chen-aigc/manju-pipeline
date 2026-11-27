# -*- coding: utf-8 -*-
"""修正复盘和简历里的时间与数字。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

# ============================================================
# 1. 复盘：时间 + 数字
# ============================================================
P = Path(r'D:\deepseek文件区\求职材料\07_项目复盘_完整版.md')
t = P.read_text(encoding='utf-8')

REPL = [
    # 时间
    ('2025 年下半年，我开始尝试用 AI 做漫剧。',
     '2026 年 10 月，我开始尝试用 AI 做漫剧。'),
    # 数字修正
    ('27,996 行', '28,014 行'),
    ('122 个端点', '128 个端点'),
    ('122 个 REST 端点', '128 个 REST 端点'),
    # 端点统计那一行
    ('| **REST 端点** | 122 个 |', '| **REST 端点** | 128 个 |'),
]

n = 0
for a, b in REPL:
    if a in t:
        t = t.replace(a, b)
        n += 1

P.write_text(t, encoding='utf-8')
print('复盘替换 %d 处' % n)

# ============================================================
# 2. 简历：数字
# ============================================================
from docx import Document

RP = Path(r'D:\deepseek文件区\resume\chen-aigc_AI漫剧管线架构_简历.docx')
doc = Document(str(RP))


def set_text(para, text):
    if para.runs:
        b = para.runs[0].bold
        for j, run in enumerate(para.runs):
            run.text = text if j == 0 else ''
            run.bold = b
    else:
        para.text = text


RESUME_REPL = [
    ('27,996 行', '28,014 行'),
    ('122 个 REST 端点', '128 个 REST 端点'),
    ('122 个端点', '128 个端点'),
    ('122 个接口', '128 个接口'),
    ('122 个', '128 个'),
]

changed = 0
for p in doc.paragraphs:
    old = p.text
    if not old:
        continue
    new = old
    for a, b in RESUME_REPL:
        new = new.replace(a, b)
    if new != old:
        set_text(p, new)
        changed += 1

doc.save(str(RP))
print('简历替换 %d 段' % changed)

# ============================================================
# 3. 作品说明：数字
# ============================================================
WP = Path(r'D:\deepseek文件区\resume\作品说明_AI漫剧管线.md')
w = WP.read_text(encoding='utf-8')
w2 = w
for a, b in [('27,996 行', '28,014 行'),
             ('122 个 REST 端点', '128 个 REST 端点'),
             ('122 个接口', '128 个接口'),
             ('122 个', '128 个')]:
    w2 = w2.replace(a, b)
if w2 != w:
    WP.write_text(w2, encoding='utf-8')
    print('作品说明已更新')
