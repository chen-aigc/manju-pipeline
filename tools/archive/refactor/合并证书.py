# -*- coding: utf-8 -*-
"""把技能证书并入教育背景，压缩自我评价。"""
import sys

sys.stdout.reconfigure(encoding='utf-8')

from docx import Document
from pathlib import Path

P = Path(r'D:\deepseek文件区\resume\chen-aigc_AI漫剧管线架构_简历.docx')
doc = Document(str(P))

body = None
p_cert_title = p_cert_item = p_eval_title = None
p_course = None

paras = doc.paragraphs
for i, p in enumerate(paras):
    t = p.text.strip()
    if t == '技能证书':
        p_cert_title = p
        body = p._p.getparent()
    elif t.startswith('· 计算机维修中级工'):
        p_cert_item = p
    elif t == '自我评价':
        p_eval_title = p
    elif t.startswith('· 主修课程'):
        p_course = p

print("找到：证书标题=%s 证书条目=%s 自评标题=%s 课程=%s"
      % (bool(p_cert_title), bool(p_cert_item),
         bool(p_eval_title), bool(p_course)))

# 1. 把证书并进主修课程那一行
if p_course is not None and p_cert_item is not None:
    old = p_course.text.strip()
    # 追加证书
    new = old + '   |   计算机维修中级工（国家职业资格）'
    for r in p_course.runs:
        r.text = ""
    if p_course.runs:
        p_course.runs[0].text = new
    else:
        p_course.text = new
    print("✅ 证书并入教育背景")

# 2. 删除「技能证书」标题和条目
for p in (p_cert_title, p_cert_item):
    if p is not None:
        body.remove(p._p)
print("✅ 删除技能证书章节")

doc.save(str(P))

# 验证
doc2 = Document(str(P))
print()
print("=== 验证 ===")
for p in doc2.paragraphs:
    t = p.text.strip()
    if t.startswith('· 主修课程') or t == '技能证书' or t == '自我评价' or t == '教育背景':
        print('  %s' % t[:80])
