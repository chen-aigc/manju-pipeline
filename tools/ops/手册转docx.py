# -*- coding: utf-8 -*-
"""把使用手册 md 转成 docx（给不懂技术的人看，双击就能开）。

为什么不直接用 pandoc：
    环境里没有，而且这个手册的排版要求很固定（标题分级 + 表格 + 代码块），
    自己写一遍反而能控制得更好，比如代码块用等宽字体加灰底。
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor, Cm

SRC = Path(r"D:\deepseek文件区\manju\docs\使用手册.md")
DST = Path(r"D:\deepseek文件区\manju\docs\漫剧工厂-使用手册.docx")

doc = Document()

# ---- 全局字体 ----
style = doc.styles["Normal"]
style.font.name = "微软雅黑"
style.font.size = Pt(10.5)
style.element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
style.paragraph_format.line_spacing = 1.35
style.paragraph_format.space_after = Pt(4)

TITLE_COLORS = {
    1: RGBColor(0x1F, 0x3A, 0x5F),
    2: RGBColor(0x2A, 0x52, 0x8A),
    3: RGBColor(0x33, 0x33, 0x33),
}


def add_heading(text, level):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14 if level <= 2 else 10)
    p.paragraph_format.space_after = Pt(6)
    run = p.add_run(text)
    run.bold = True
    sizes = {1: 17, 2: 14, 3: 12, 4: 11}
    run.font.size = Pt(sizes.get(level, 11))
    run.font.name = "微软雅黑"
    run.font.color.rgb = TITLE_COLORS.get(level, RGBColor(0x33, 0x33, 0x33))
    return p


def add_runs(p, text, base_size=10.5):
    """往段落里写文本，处理 **粗体** 和 `代码`。

    要处理三种情况：
        1. 纯文本
        2. `代码`
        3. **粗体** —— 而且粗体里可能还包着 `代码`（如 **`安装.py`**），
           第一版只做了一层 split，结果反引号被当普通字符写进文档里了。
    """
    tokens = re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", text)
    for tok in tokens:
        if not tok:
            continue

        if tok.startswith("**") and tok.endswith("**"):
            inner = tok[2:-2]
            # 粗体里可能还有 `代码`，再拆一层
            subs = re.split(r"(`[^`]+`)", inner)
            for sub in subs:
                if not sub:
                    continue
                if sub.startswith("`") and sub.endswith("`"):
                    r = p.add_run(sub[1:-1])
                    r.bold = True
                    r.font.name = "Consolas"
                    r.font.size = Pt(base_size - 1)
                    r.font.color.rgb = RGBColor(0xB0, 0x3A, 0x2E)
                else:
                    r = p.add_run(sub)
                    r.bold = True
                    r.font.name = "微软雅黑"
                    r.font.size = Pt(base_size)
                r.element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
            continue

        if tok.startswith("`") and tok.endswith("`"):
            r = p.add_run(tok[1:-1])
            r.font.name = "Consolas"
            r.font.size = Pt(base_size - 1)
            r.font.color.rgb = RGBColor(0xB0, 0x3A, 0x2E)
        else:
            r = p.add_run(tok)
            r.font.name = "微软雅黑"
            r.font.size = Pt(base_size)
        r.element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
    return p


def add_code_block(lines):
    """代码块：等宽字体 + 灰底。用单格表格做底色，比段落底纹稳。"""
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    cell = table.cell(0, 0)
    cell.text = ""
    shading = cell._tc.get_or_add_tcPr()
    shd = shading.makeelement(qn("w:shd"), {
        qn("w:val"): "clear",
        qn("w:color"): "auto",
        qn("w:fill"): "F4F5F7",
    })
    shading.append(shd)

    for i, line in enumerate(lines):
        p = cell.paragraphs[0] if i == 0 else cell.add_paragraph()
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.1
        run = p.add_run(line if line else " ")
        run.font.name = "Consolas"
        run.font.size = Pt(9)
        run.element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")

    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def add_table(rows):
    """rows: [[cell, cell, ...], ...] 第一行是表头。"""
    if not rows:
        return
    ncol = max(len(r) for r in rows)
    table = doc.add_table(rows=len(rows), cols=ncol)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.LEFT

    for ri, row in enumerate(rows):
        for ci in range(ncol):
            cell = table.cell(ri, ci)
            cell.text = ""
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(1)
            text = row[ci] if ci < len(row) else ""
            add_runs(p, text, base_size=9)
            if ri == 0:
                # 表头加粗 + 浅蓝底
                for r in p.runs:
                    r.bold = True
                tcPr = cell._tc.get_or_add_tcPr()
                shd = tcPr.makeelement(qn("w:shd"), {
                    qn("w:val"): "clear",
                    qn("w:color"): "auto",
                    qn("w:fill"): "E8EEF5",
                })
                tcPr.append(shd)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def add_para(text, style_name=None):
    """普通段落。style_name='quote' 时做成左侧竖线的提示块。"""
    if style_name == "quote":
        # 引用块用单格表格 + 左侧色条，比纯缩进更像「提示」
        table = doc.add_table(rows=1, cols=1)
        cell = table.cell(0, 0)
        cell.text = ""
        tcPr = cell._tc.get_or_add_tcPr()
        shd = tcPr.makeelement(qn("w:shd"), {
            qn("w:val"): "clear", qn("w:color"): "auto",
            qn("w:fill"): "F7F9FC",
        })
        tcPr.append(shd)
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(2)
        add_runs(p, text, base_size=10)
        doc.add_paragraph().paragraph_format.space_after = Pt(1)
        return p

    p = doc.add_paragraph()
    add_runs(p, text)
    return p


def parse_md(text):
    lines = text.split("\n")
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        stripped = line.strip()

        # 代码块
        if stripped.startswith("```"):
            i += 1
            block = []
            while i < n and not lines[i].strip().startswith("```"):
                block.append(lines[i])
                i += 1
            i += 1
            add_code_block(block)
            continue

        # 表格
        if stripped.startswith("|") and i + 1 < n \
                and re.match(r"^\|[\s:|-]+\|$", lines[i + 1].strip()):
            rows = []
            header = [c.strip() for c in stripped.strip("|").split("|")]
            rows.append(header)
            i += 2
            while i < n and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                rows.append(cells)
                i += 1
            add_table(rows)
            continue

        # 标题
        m = re.match(r"^(#+)\s+(.*)$", stripped)
        if m:
            level = len(m.group(1))
            add_heading(m.group(2), min(level, 4))
            i += 1
            continue

        # 分隔线
        if stripped in ("---", "***", "___"):
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(2)
            i += 1
            continue

        # 引用
        if stripped.startswith(">"):
            add_para(stripped.lstrip("> ").strip(), "quote")
            i += 1
            continue

        # 列表
        m = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)$", line)
        if m:
            indent = len(m.group(1))
            bullet = m.group(2)
            text_ = m.group(3)
            prefix = "• " if bullet in ("-", "*") else bullet + " "
            p = add_para(prefix + text_)
            p.paragraph_format.left_indent = Cm(0.5 + indent * 0.25)
            p.paragraph_format.space_after = Pt(2)
            i += 1
            continue

        # 空行
        if not stripped:
            i += 1
            continue

        # 普通段落
        add_para(stripped)
        i += 1


text = SRC.read_text(encoding="utf-8")
# 去掉 md 目录（docx 不适合放内链目录）
text = re.sub(r"\*\*目录\*\*\n\n(- \[.*\n)+\n", "", text)

parse_md(text)
doc.save(str(DST))

print("✅ 已生成:", DST)
print("   大小: %.1f KB" % (DST.stat().st_size / 1024))

# 复查
d2 = Document(str(DST))
print("   段落: %d 个" % len(d2.paragraphs))
print("   表格: %d 个" % len(d2.tables))
