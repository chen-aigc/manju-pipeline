# -*- coding: utf-8 -*-
"""压缩重复内容，把 3 个场景塞进 2 页。

重复点：
    1. 「关键设计决策」的 ① 状态机 ≈ 场景一
    2. 「关键设计决策」的 ③ 删除回收站 ≈ 场景三
    3. 「技术亮点」跨进程锁 ≈ 场景一（完全重复）
    4. 「质量保障」部分太长

处理：
    - 「关键设计决策」从 4 条压成 2 条（保留不重复的）
    - 「技术亮点」删掉（场景一已覆盖，且更具体）
"""
import sys

from docx import Document

sys.stdout.reconfigure(encoding='utf-8')

PATH = r'D:\deepseek文件区\resume\chen-aigc_AI漫剧管线架构_简历.docx'
doc = Document(PATH)

# ---------- 1. 替换「关键设计决策」 ----------
OLD_DECISION_PREFIX = '· 关键设计决策：'
NEW_DECISION = (
    '· 关键设计决策：① 状态机而非一次性脚本——每阶段完成即原子落盘，'
    '中断后从断点续跑，已完成项自动跳过；'
    '② 一律不信任生成结果——产物落盘后校验可解码性 / 尺寸 / 体积，'
    '不合格写入人工待办队列而不是抛错中断整条流水线。'
)

# ---------- 2. 删掉「技术亮点」（与场景一、场景二重复） ----------
OLD_HIGHLIGHT_PREFIX = '· 技术亮点：'

# ---------- 3. 压缩「质量保障」 ----------
OLD_QA_PREFIX = '· 质量保障：'
NEW_QA = (
    '· 质量保障：自建 24 个测试脚本覆盖 110 个接口——全量回归、并发竞争、'
    '非法输入、安全测试（路径穿越 / 越权 / 令牌伪造 / 危险操作绕过 / 命令注入）。'
    '测试驱动下累计定位并修复 14 个缺陷，其中 3 个严重级：'
    '鉴权中间件白名单过宽（任意角色可关闭鉴权 → 整个权限体系失效）、'
    '改密后旧令牌不失效、成本追踪因属性名用错而静默失效。'
)


def replace_para_text(p, new_text, size=9.0):
    """替换整段文字，保留段落格式。"""
    from docx.shared import Pt
    from docx.oxml.ns import qn

    for r in list(p.runs):
        r._element.getparent().remove(r._element)

    # 分离标签和正文（第一个冒号）
    if '：' in new_text[2:]:
        idx = new_text.index('：', 2) + 1
        label_part = new_text[:idx]
        body_part = new_text[idx:]
    else:
        label_part = ''
        body_part = new_text

    if label_part:
        r1 = p.add_run(label_part)
        r1.font.size = Pt(size)
        r1.font.bold = True
        r1.font.name = '微软雅黑'
        r1.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

    r2 = p.add_run(body_part)
    r2.font.size = Pt(size)
    r2.font.name = '微软雅黑'
    r2.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')


changed = []

for p in doc.paragraphs:
    t = p.text
    if t.startswith(OLD_DECISION_PREFIX):
        replace_para_text(p, NEW_DECISION)
        changed.append('关键设计决策 4条→2条')
    elif t.startswith(OLD_HIGHLIGHT_PREFIX):
        p._element.getparent().remove(p._element)
        changed.append('删除技术亮点')
    elif t.startswith(OLD_QA_PREFIX):
        replace_para_text(p, NEW_QA)
        changed.append('压缩质量保障')

print("修改:")
for c in changed:
    print("  ✅", c)

doc.save(PATH)
print()
print("已保存")

# 验证
d2 = Document(PATH)
print("段落数:", len([p for p in d2.paragraphs if p.text.strip()]))
print()
print("=== 项目经验（应该不含「技术亮点」）===")
in_proj = False
for p in d2.paragraphs:
    t = p.text.strip()
    if t.startswith('项目经验'):
        in_proj = True
        continue
    if in_proj and t.startswith('企业 IT'):
        break
    if in_proj and t:
        print("  ", t[:70])
