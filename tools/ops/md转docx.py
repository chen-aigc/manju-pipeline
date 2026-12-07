# -*- coding: utf-8 -*-
"""通用 Markdown → docx（给求职材料用）。

为什么单独写一个：
    仓库里已有的 清单转docx.py / 手册转docx.py 都把源文件路径写死在常量里，
    只能生成那一份文档。求职材料现在有 14/15/16/17 四份要出 docx，
    再复制四份脚本不划算，所以抽一个带参数的通用的。

风格沿用 清单转docx.py：微软雅黑 + 9.5pt 正文、表格 9pt、代码块 Consolas 8.5pt，
让新生成的文档和已有材料看起来是同一套。

用法：
    python tools/ops/md转docx.py <源.md> [目标.docx]
"""
import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

sys.stdout.reconfigure(encoding="utf-8")

CN_FONT = "微软雅黑"
MONO_FONT = "Consolas"


def set_cn_font(run, name=CN_FONT):
    run.font.name = name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)


def shade(cell, hex_fill):
    tcPr = cell._tc.get_or_add_tcPr()
    el = tcPr.makeelement(qn("w:shd"), {
        qn("w:val"): "clear", qn("w:color"): "auto", qn("w:fill"): hex_fill})
    tcPr.append(el)


def add_heading(doc, text, level):
    sizes = {1: 17, 2: 13.5, 3: 11.5, 4: 10.5}
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10 if level <= 2 else 6)
    p.paragraph_format.space_after = Pt(4)
    run = p.add_run(text)
    run.bold = True
    run.font.size = Pt(sizes.get(level, 11))
    set_cn_font(run)
    if level == 1:
        run.font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)
    elif level == 2:
        run.font.color.rgb = RGBColor(0x2A, 0x52, 0x98)


def add_code_block(doc, lines):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(3)
    p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.left_indent = Pt(10)
    run = p.add_run("\n".join(lines))
    run.font.size = Pt(8.5)
    run.font.name = MONO_FONT
    run._element.rPr.rFonts.set(qn("w:eastAsia"), MONO_FONT)
    run.font.color.rgb = RGBColor(0x33, 0x33, 0x33)


def clean_inline(text):
    """去掉行内标记，保留文字。**粗体** / `代码` / [文字](链接)。"""
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = text.replace("**", "").replace("__", "")
    text = text.replace("`", "")
    return text.strip()


def add_para(doc, text, bold=False):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(3)
    run = p.add_run(clean_inline(text))
    run.font.size = Pt(9.5)
    run.bold = bold
    set_cn_font(run)
    return p


def add_bullet(doc, text, indent=0):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Pt(12 + indent * 12)
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run("• " + clean_inline(text))
    run.font.size = Pt(9.5)
    set_cn_font(run)


def add_table(doc, rows):
    """rows: [[cell, cell, ...], ...]；第一行当表头。"""
    rows = [r for r in rows if r]
    if not rows:
        return
    cols = max(len(r) for r in rows)
    table = doc.add_table(rows=len(rows), cols=cols)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, row in enumerate(rows):
        for j in range(cols):
            cell = table.cell(i, j)
            text = clean_inline(row[j]) if j < len(row) else ""
            cell.text = ""
            para = cell.paragraphs[0]
            run = para.add_run(text)
            run.font.size = Pt(9)
            set_cn_font(run)
            if i == 0:
                run.bold = True
                shade(cell, "E8EEF7")
    doc.add_paragraph()


def parse_md(md_text):
    """把 md 切成块：heading / code / table / bullet / para。"""
    blocks = []
    lines = md_text.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # 代码块
        if stripped.startswith("```"):
            i += 1
            code = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            i += 1
            blocks.append(("code", code))
            continue

        # 标题
        m = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if m:
            blocks.append(("heading", (len(m.group(1)), m.group(2))))
            i += 1
            continue

        # 表格
        if stripped.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                raw = lines[i].strip().strip("|")
                cells = [c.strip() for c in raw.split("|")]
                # 跳过 |---|---| 分隔行
                if not all(re.fullmatch(r":?-{2,}:?", c.replace(" ", "")) for c in cells):
                    rows.append(cells)
                i += 1
            blocks.append(("table", rows))
            continue

        # 引用
        if stripped.startswith(">"):
            blocks.append(("quote", stripped.lstrip(">").strip()))
            i += 1
            continue

        # 列表
        if re.match(r"^([-*+]|\d+\.)\s+", stripped):
            text = re.sub(r"^([-*+]|\d+\.)\s+", "", stripped)
            indent = 1 if line.startswith(("  ", "\t")) else 0
            blocks.append(("bullet", (text, indent)))
            i += 1
            continue

        # 分隔线
        if stripped.startswith("---"):
            blocks.append(("hr", None))
            i += 1
            continue

        # 整行加粗（**小标题**）：单独成段，避免和下面的正文挤在一行
        if re.fullmatch(r"\*\*[^*]+\*\*", stripped):
            blocks.append(("para_bold", stripped))
            i += 1
            continue

        # 普通段落（连续行合并）
        para = [stripped]
        i += 1
        while i < len(lines):
            nxt = lines[i].strip()
            if (not nxt or nxt.startswith(("#", "|", ">", "```"))
                    or re.match(r"^([-*+]|\d+\.)\s+", nxt) or nxt.startswith("---")):
                break
            para.append(nxt)
            i += 1
        blocks.append(("para", " ".join(para)))
    return blocks


def convert(src: Path, dst: Path):
    md = src.read_text(encoding="utf-8")
    blocks = parse_md(md)

    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = CN_FONT
    style.font.size = Pt(9.5)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), CN_FONT)

    for kind, payload in blocks:
        if kind == "heading":
            level, text = payload
            add_heading(doc, clean_inline(text), level)
        elif kind == "code":
            add_code_block(doc, payload)
        elif kind == "table":
            add_table(doc, payload)
        elif kind == "bullet":
            text, indent = payload
            add_bullet(doc, text, indent)
        elif kind == "quote":
            p = add_para(doc, payload)
            for run in p.runs:
                run.italic = True
                run.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
        elif kind == "para_bold":
            add_para(doc, payload, bold=True)
        elif kind == "hr":
            continue
        else:
            add_para(doc, payload)

    doc.save(str(dst))
    return len(doc.paragraphs), len(doc.tables)


def main():
    if len(sys.argv) < 2:
        print("用法: python md转docx.py <源.md> [目标.docx]")
        return 1
    src = Path(sys.argv[1])
    dst = Path(sys.argv[2]) if len(sys.argv) > 2 else src.with_suffix(".docx")
    if not src.exists():
        print("源文件不存在：%s" % src)
        return 1
    paras, tables = convert(src, dst)
    print("  已生成: %s" % dst.name)
    print("  段落 %d / 表格 %d" % (paras, tables))
    return 0


if __name__ == "__main__":
    sys.exit(main())
