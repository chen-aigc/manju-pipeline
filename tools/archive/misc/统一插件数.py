# -*- coding: utf-8 -*-
"""统一插件数字口径为 42，并标注真实实现数。"""
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')

DIR = r'D:\deepseek文件区\manju\架构图'

REAL = 30
TOTAL = 42
PLACEHOLDER = 12

# ================================================================
# 1. 改三个 HTML
# ================================================================
print("=" * 70)
print("修改 HTML")
print("=" * 70)

subs_html = [
    # 总副标题
    ('22 个可替换 AI Provider',
     '42 个 AI Provider 实现（30 真实 + 12 占位）'),
    # 插件层标题
    ('插件层 · 7 类能力 / 22 个实现 · 统一签名 · 注册即用',
     '插件层 · 7 类能力 / 42 个实现（30 真实 + 12 占位）· 统一签名 · 注册即用'),
    # 图片 alt 或说明
    ('7 类能力 / 22 个实现',
     '7 类能力 / 42 个实现'),
]

for fn in ('01_总体架构.html', '02_流水线数据流.html', '03_安全与可回溯.html'):
    p = os.path.join(DIR, fn)
    if not os.path.exists(p):
        continue
    t = io.open(p, encoding='utf-8').read()
    orig = t
    n = 0
    for old, new in subs_html:
        if old in t:
            t = t.replace(old, new)
            n += 1
    if t != orig:
        io.open(p, 'w', encoding='utf-8').write(t)
        print("  ✅ %-28s 改了 %d 处" % (fn, n))
    else:
        print("  -  %-28s 无需改动" % fn)

# ================================================================
# 2. 改架构说明.md
# ================================================================
print()
print("=" * 70)
print("修改 架构说明.md")
print("=" * 70)

md_path = os.path.join(DIR, '架构说明.md')
t = io.open(md_path, encoding='utf-8').read()
orig = t

# 2a. 表格里的合计
t = t.replace('| **合计** | **42** | |',
              '| **合计** | **42** | 其中 **30 真实实现 + 12 功能占位** |')

# 2b. 删掉那段绕口的说明
OLD_NOTE = '''**注：** 上面统计的是代码中注册的全部实现（42 个）。简历中写的"22 个"是
按"每类能力的主流可用实现"口径（10+8+7+4+4+5+4=42 减去 mock/manual/null/none
等占位实现后的约 22 个可用实现）。**建议统一口径为 42 个已注册实现。**'''

NEW_NOTE = '''**口径说明（面试必备）：**

| 口径 | 数量 | 含义 |
|---|---|---|
| **全部注册实现** | **42 个** | 代码中通过 `@register` 注册的所有插件 |
| 其中真实实现 | 30 个 | 真正调用外部服务 / 做实际处理 |
| 其中功能占位 | 12 个 | `manual`（人工介入）、`mock`（测试桩）、`null`/`none`（空实现）、`placeholder`（占位图）、`console`（仅打印） |

**为什么占位实现也是必要的：**
- `manual`：允许"这一段我人工处理"，流水线不至于卡死
- `null` / `none`：明确关闭某个环节（比如先不做视频）
- `mock`：测试用，不花钱验证管线正确性
- `placeholder`：生成占位图，用于验证排版和时长

**统一对外口径：42 个 Provider 实现（30 真实 + 12 占位）。**'''

if OLD_NOTE in t:
    t = t.replace(OLD_NOTE, NEW_NOTE)
    print("  ✅ 替换了口径说明")

# 2c. 标题里的数字
t = t.replace('7 类能力统一签名，注册即用',
              '7 类能力 42 个实现统一签名，注册即用')

io.open(md_path, 'w', encoding='utf-8').write(t)
print("  ✅ 架构说明.md 已更新  %d -> %d 字符" % (len(orig), len(t)))

# ================================================================
# 3. 改 Mermaid
# ================================================================
print()
print("=" * 70)
print("修改 架构图.mmd")
print("=" * 70)

mmd_path = os.path.join(DIR, '架构图.mmd')
t = io.open(mmd_path, encoding='utf-8').read()
orig = t
t = t.replace('插件层 · 7 类能力 / 42 个实现 · 统一签名',
              '插件层 · 7 类能力 / 42 个实现（30 真实 + 12 占位）· 统一签名')
io.open(mmd_path, 'w', encoding='utf-8').write(t)
print("  ✅ 架构图.mmd 已更新")

# ================================================================
# 4. 改简历
# ================================================================
print()
print("=" * 70)
print("修改简历")
print("=" * 70)

from docx import Document
from docx.shared import Pt
from docx.oxml.ns import qn

RESUME = r'D:\deepseek文件区\resume\chen-aigc_AI漫剧管线架构_简历.docx'
doc = Document(RESUME)

changed = 0
for p in doc.paragraphs:
    full = p.text
    if '22 个可替换的 AI Provider' in full or '22 个可替换 AI Provider' in full:
        # 逐 run 替换，保持格式
        for r in p.runs:
            if '22' in r.text:
                r.text = r.text.replace('22 个可替换的 AI Provider',
                                        '42 个可替换的 AI Provider')
                r.text = r.text.replace('22 个可替换 AI Provider',
                                        '42 个可替换 AI Provider')
        changed += 1
        print("  ✅ 个人简介：22 → 42")

    if '插件化 Provider 抽象（7 类能力统一签名）' in full:
        for r in p.runs:
            if '7 类能力统一签名' in r.text:
                r.text = r.text.replace('7 类能力统一签名',
                                        '7 类能力 42 个实现统一签名')
        changed += 1
        print("  ✅ 核心技能：加 42 个实现")

    if '共 22 个实现' in full:
        for r in p.runs:
            if '共 22 个实现' in r.text:
                r.text = r.text.replace('共 22 个实现',
                                        '共 42 个实现（30 真实 + 12 占位）')
        changed += 1
        print("  ✅ 架构设计：共 22 → 共 42")

doc.save(RESUME)
print()
print("  共修改 %d 处" % changed)

# 验证
d2 = Document(RESUME)
print()
print("=== 验证简历里的数字 ===")
for p in d2.paragraphs:
    tx = p.text
    if '42' in tx or '22 个' in tx:
        print("  ", tx[:110])
