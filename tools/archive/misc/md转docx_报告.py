# -*- coding: utf-8 -*-
"""把汇总报告 md 转成排版良好的 docx"""
import sys
import os
import re

sys.stdout.reconfigure(encoding='utf-8')

from docx import Document
from docx.shared import Pt, RGBColor, Cm, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

SRC = r'D:\deepseek文件区\manju\银狐入侵事件_汇总报告.md'
DST = r'D:\deepseek文件区\manju\银狐入侵事件_汇总报告.docx'


def set_font(run, name='微软雅黑', size=None, bold=None, color=None):
    run.font.name = name
    run._element.rPr.rFonts.set(qn('w:eastAsia'), name)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold
    if color is not None:
        run.font.color.rgb = RGBColor(*color)


def add_heading(doc, text, level):
    p = doc.add_heading(level=level)
    run = p.add_run(text)
    sizes = {1: 22, 2: 16, 3: 13, 4: 11.5}
    set_font(run, size=sizes.get(level, 11), bold=True,
             color=(0x1F, 0x3A, 0x5F) if level <= 2 else (0x2C, 0x5A, 0x8A))
    return p


def shade_cell(cell, hex_color):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear')
    shd.set(qn('w:fill'), hex_color)
    tcPr.append(shd)


def clean_inline(t):
    """去掉 markdown 内联格式，保留文字"""
    t = re.sub(r'\*\*(.+?)\*\*', r'\1', t)
    t = re.sub(r'`(.+?)`', r'\1', t)
    t = re.sub(r'\[(.+?)\]\(.+?\)', r'\1', t)
    return t


def add_table(doc, rows):
    if not rows:
        return
    header = rows[0]
    body = rows[1:]
    table = doc.add_table(rows=1, cols=len(header))
    table.style = 'Table Grid'
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr = table.rows[0].cells
    for i, h in enumerate(header):
        hdr[i].text = ''
        p = hdr[i].paragraphs[0]
        run = p.add_run(clean_inline(h))
        set_font(run, size=9.5, bold=True, color=(0xFF, 0xFF, 0xFF))
        shade_cell(hdr[i], '2C5A8A')
    for row in body:
        cells = table.add_row().cells
        for i, v in enumerate(row[:len(header)]):
            cells[i].text = ''
            p = cells[i].paragraphs[0]
            p.paragraph_format.space_after = Pt(1)
            p.paragraph_format.space_before = Pt(1)
            txt = clean_inline(v)
            is_hash = bool(re.fullmatch(r'[0-9A-Fa-f]{32,}', txt.replace(' ', '')))
            run = p.add_run(txt)
            if is_hash:
                set_font(run, name='\u5b8b\u4f53', size=7)
            else:
                set_font(run, size=8.5)
    # 表格不跨页断开
    tblPr = table._tbl.tblPr
    cant = OxmlElement('w:cantSplit')
    for row in table.rows:
        trPr = row._tr.get_or_add_trPr()
        trPr.append(OxmlElement('w:cantSplit'))
    doc.add_paragraph()


def add_code(doc, code):
    for ln in code.rstrip().split('\n'):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(0.6)
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.0
        run = p.add_run(ln if ln else ' ')
        set_font(run, name='\u5b8b\u4f53', size=9, color=(0x33, 0x33, 0x33))
        pPr = p._p.get_or_add_pPr()
        shd = OxmlElement('w:shd')
        shd.set(qn('w:val'), 'clear')
        shd.set(qn('w:fill'), 'F2F2F2')
        pPr.append(shd)


def main():
    lines = open(SRC, encoding='utf-8').read().splitlines()

    doc = Document()
    # 页边距
    for s in doc.sections:
        s.top_margin = Cm(2.2)
        s.bottom_margin = Cm(2.2)
        s.left_margin = Cm(2.4)
        s.right_margin = Cm(2.4)

    # 默认字体
    style = doc.styles['Normal']
    style.font.name = '微软雅黑'
    style.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')
    style.font.size = Pt(10)

    i = 0
    n = len(lines)
    in_code = False
    code_buf = []
    table_buf = []

    def flush_table():
        nonlocal table_buf
        if table_buf:
            add_table(doc, table_buf)
            table_buf = []

    while i < n:
        line = lines[i]
        stripped = line.strip()

        # 代码块
        if stripped.startswith('```'):
            if in_code:
                add_code(doc, '\n'.join(code_buf))
                code_buf = []
                in_code = False
            else:
                flush_table()
                in_code = True
            i += 1
            continue
        if in_code:
            code_buf.append(line)
            i += 1
            continue

        # 空行
        if not stripped:
            flush_table()
            i += 1
            continue

        # 表格行
        if stripped.startswith('|') and stripped.endswith('|'):
            cells = [c.strip() for c in stripped.strip('|').split('|')]
            # 跳过分隔行
            if all(re.fullmatch(r':?-{2,}:?', c) for c in cells if c):
                i += 1
                continue
            table_buf.append(cells)
            i += 1
            continue
        else:
            flush_table()

        # 引用块
        if stripped.startswith('>'):
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.6)
            run = p.add_run(clean_inline(stripped.lstrip('>').strip()))
            set_font(run, size=9, color=(0x55, 0x55, 0x55))
            i += 1
            continue

        # 标题
        m = re.match(r'^(#{1,4})\s+(.+)$', stripped)
        if m:
            level = len(m.group(1))
            add_heading(doc, clean_inline(m.group(2)), min(level, 4))
            i += 1
            continue

        # 分隔线
        if re.fullmatch(r'-{3,}|\*{3,}|_{3,}', stripped):
            p = doc.add_paragraph()
            pPr = p._p.get_or_add_pPr()
            pbdr = OxmlElement('w:pBdr')
            bottom = OxmlElement('w:bottom')
            bottom.set(qn('w:val'), 'single')
            bottom.set(qn('w:sz'), '6')
            bottom.set(qn('w:color'), 'BBBBBB')
            pbdr.append(bottom)
            pPr.append(pbdr)
            i += 1
            continue

        # 列表
        m = re.match(r'^(\s*)([-*+]|\d+\.)\s+(.+)$', line)
        if m:
            indent = len(m.group(1)) // 2
            bullet = m.group(2)
            text = clean_inline(m.group(3))
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.6 + indent * 0.5)
            p.paragraph_format.space_after = Pt(2)
            mark = '• ' if bullet in ('-', '*', '+') else bullet + ' '
            run = p.add_run(mark + text)
            set_font(run, size=10)
            i += 1
            continue

        # 普通段落
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(4)
        run = p.add_run(clean_inline(stripped))
        set_font(run, size=10)
        i += 1

    flush_table()
    if code_buf:
        add_code(doc, '\n'.join(code_buf))

    doc.save(DST)
    print('✅ 已生成:', DST)
    print('   大小: %d KB' % round(os.path.getsize(DST) / 1024))


if __name__ == '__main__':
    main()
