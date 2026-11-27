# -*- coding: utf-8 -*-
"""把《管线功能清单.md》渲染成排版好的 docx。

用 python-docx 手写渲染器而不是 pandoc：
    1. 本机没装 pandoc
    2. 需要控制字体（中文微软雅黑）、表格样式、代码块底色

支持的 markdown 子集：
    # / ## / ### 标题
    ``` 代码块 ```
    | 表格 |（第一行表头 + 分隔行）
    - / · 列表
    > 引用
    普通段落
    **粗体** 行内（只处理整行包住的情况，不解析混排）
"""
import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\deepseek文件区\求职材料")
MD = ROOT / "08_管线功能清单.md"
DOCX = ROOT / "08_管线功能清单.docx"

CN_FONT = "微软雅黑"
MONO_FONT = "Consolas"


def set_cn_font(run, name=CN_FONT):
    run.font.name = name
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), name)


def shade(cell_or_para, hex_fill):
    """给单元格或段落加底色。"""
    el = cell_or_para._element
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_fill)
    if hasattr(el, "get_or_add_tcPr"):
        el.get_or_add_tcPr().append(shd)
    else:
        el.get_or_add_pPr().append(shd)


def add_heading(doc, text, level):
    p = doc.add_paragraph()
    sizes = {1: 18, 2: 14, 3: 11.5}
    space = {1: (18, 8), 2: (14, 6), 3: (10, 4)}
    run = p.add_run(text)
    run.bold = True
    run.font.size = Pt(sizes.get(level, 11))
    run.font.color.rgb = RGBColor(0x1A, 0x36, 0x5D)
    set_cn_font(run)
    p.paragraph_format.space_before = Pt(space.get(level, (8, 4))[0])
    p.paragraph_format.space_after = Pt(space.get(level, (8, 4))[1])
    if level == 1:
        p.paragraph_format.space_before = Pt(0)
    return p


def add_code_block(doc, lines):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Pt(8)
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(8)
    p.paragraph_format.line_spacing = 1.0
    shade(p, "F4F6F9")
    run = p.add_run("\n".join(lines))
    run.font.size = Pt(8.5)
    run.font.name = MONO_FONT
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), MONO_FONT)
    return p


def add_table(doc, rows):
    header, body = rows[0], rows[1:]
    table = doc.add_table(rows=1, cols=len(header))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER

    hdr = table.rows[0].cells
    for i, h in enumerate(header):
        hdr[i].text = ""
        p = hdr[i].paragraphs[0]
        run = p.add_run(clean_inline(h))
        run.bold = True
        run.font.size = Pt(9)
        set_cn_font(run)
        shade(hdr[i], "E8EEF7")

    for row in body:
        cells = table.add_row().cells
        for i, v in enumerate(row[: len(header)]):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            run = p.add_run(clean_inline(v))
            run.font.size = Pt(9)
            set_cn_font(run)

    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return table


def clean_inline(text):
    """去掉行内 markdown 标记（**粗体** / `代码`）。"""
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = text.replace(chr(96), "")      # chr(96) 就是反引号
    return text


def add_bullet(doc, text, indent=0):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Pt(12 + indent * 12)
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run("· " + clean_inline(text))
    run.font.size = Pt(9.5)
    set_cn_font(run)
    return p


def add_para(doc, text, italic=False, color=None):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(4)
    run = p.add_run(text)
    run.font.size = Pt(9.5)
    run.italic = italic
    if color:
        run.font.color.rgb = color
    set_cn_font(run)
    return p


def main():
    text = MD.read_text(encoding="utf-8")
    lines = text.split("\n")

    doc = Document()
    sec = doc.sections[0]
    sec.top_margin = Pt(42)
    sec.bottom_margin = Pt(42)
    sec.left_margin = Pt(48)
    sec.right_margin = Pt(48)

    style = doc.styles["Normal"]
    style.font.name = CN_FONT
    style.font.size = Pt(9.5)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), CN_FONT)

    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        stripped = line.strip()

        # 空行
        if not stripped:
            i += 1
            continue

        # 代码块
        if stripped.startswith("```"):
            block = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                block.append(lines[i])
                i += 1
            i += 1
            add_code_block(doc, block)
            continue

        # 表格
        if stripped.startswith("|") and i + 1 < n and re.match(
                r"^\|[\s:\-|]+\|$", lines[i + 1].strip()):
            rows = []
            while i < n and lines[i].strip().startswith("|"):
                raw = lines[i].strip().strip("|")
                cells = [c.strip() for c in raw.split("|")]
                if not re.match(r"^[\s:\-]+$", "".join(cells)):
                    rows.append(cells)
                i += 1
            if rows:
                add_table(doc, rows)
            continue

        # 标题
        m = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if m:
            level = len(m.group(1))
            add_heading(doc, m.group(2).strip(), level)
            i += 1
            continue

        # 引用（连续多行合并成一段，空行结束）
        if stripped.startswith(">"):
            buf = []
            while i < n:
                cur = lines[i].strip()
                if not cur.startswith(">"):
                    break
                body = cur.lstrip(">").strip()
                if body:
                    buf.append(clean_inline(body))
                i += 1
            if buf:
                p = doc.add_paragraph()
                p.paragraph_format.left_indent = Pt(14)
                p.paragraph_format.space_before = Pt(2)
                p.paragraph_format.space_after = Pt(8)
                shade(p, "F7F7F9")
                run = p.add_run("\n".join(buf))
                run.font.size = Pt(9)
                run.italic = True
                run.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
                set_cn_font(run)
            continue

        # 分隔线
        if re.match(r"^-{3,}$", stripped):
            i += 1
            continue

        # 列表
        m = re.match(r"^(\s*)[-·*]\s+(.*)$", line)
        if m:
            indent = len(m.group(1)) // 2
            # 处理 **粗体** 开头
            add_bullet(doc, m.group(2).strip(), indent)
            i += 1
            continue

        # 普通段落（去掉行内 ** **）
        add_para(doc, clean_inline(stripped))
        i += 1

    doc.save(str(DOCX))
    print("  已生成: %s" % DOCX)
    print("  段落数: %d  表格数: %d" % (len(doc.paragraphs), len(doc.tables)))


if __name__ == "__main__":
    main()
