# -*- coding: utf-8 -*-
"""修顺序：把场景四、五移到项目状态前面。"""
import sys

sys.stdout.reconfigure(encoding='utf-8')

from docx import Document
from pathlib import Path

P = Path(r'D:\deepseek文件区\resume\chen-aigc_AI漫剧管线架构_简历.docx')
doc = Document(str(P))

# 找到场景四、场景五、项目状态
p_s4 = p_s5 = p_status = None
for p in doc.paragraphs:
    t = p.text.strip()
    if t.startswith('· 场景四'):
        p_s4 = p
    elif t.startswith('· 场景五'):
        p_s5 = p
    elif t.startswith('· 项目状态'):
        p_status = p

if not all([p_s4, p_s5, p_status]):
    print("❌ 找不到段落")
    sys.exit(1)

# 记录内容
t4 = p_s4.text
t5 = p_s5.text

# 把项目状态的内容移到场景五后面
# 做法：删除原场景四五段落，在项目状态前重新插入
body = p_status._p.getparent()

# 从 XML 移除场景四、五
for p in (p_s4, p_s5):
    body.remove(p._p)

# 在项目状态前插入
import copy
from docx.text.paragraph import Paragraph

for text in (t4, t5):
    new_p = copy.deepcopy(p_status._p)
    p_status._p.addprevious(new_p)
    para = Paragraph(new_p, p_status._parent)
    for r in para.runs:
        r.text = ""
    if para.runs:
        para.runs[0].text = text
    else:
        para.text = text

doc.save(str(P))

# 验证
doc2 = Document(str(P))
print("=== 验证顺序 ===")
for p in doc2.paragraphs:
    t = p.text.strip()
    if t.startswith('· 场景') or t.startswith('· 项目状态') or t.startswith('· 质量保障'):
        print('  %s' % t[:55])
