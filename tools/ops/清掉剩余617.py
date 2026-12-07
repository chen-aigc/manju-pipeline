# -*- coding: utf-8 -*-
"""收尾 2：把剩下 3 处「617」清掉（07/08/10 的 md + docx 表格）。

已定位的残留：
    07_项目复盘_完整版.md:2009   | **测试脚本** | 617 个 |
    08_管线功能清单.md:469       | pytest 测试 | **617 个**（32 个文件 / 839 个断言） |
    10_对比_漫剧公司流程.md:52   代码 35,711 行 / 617 测试。
对应的 docx 里是表格单元格 → 也要改。
"""
import sys
from pathlib import Path

from docx import Document

sys.stdout.reconfigure(encoding="utf-8")

MAT = Path(r"D:\deepseek文件区\求职材料")

MD_PAIRS = [
    ("| **测试脚本** | 617 个 |", "| **测试脚本** | 663 个 |"),
    ("| pytest 测试 | **617 个**（32 个文件 / 839 个断言） |",
     "| pytest 测试 | **663 个**（40 个文件 / 897 个断言） |"),
    ("代码 35,711 行 / 617 测试。", "代码 35,711 行 / 663 测试。"),
]

DOCX_PAIRS = [
    ("617 个（32 个文件 / 839 个断言）", "663 个（40 个文件 / 897 个断言）"),
    ("617 个", "663 个"),
    ("839 个断言", "897 个断言"),
    ("32 个文件", "40 个文件"),
]


def patch_md():
    for name in ["07_项目复盘_完整版.md", "08_管线功能清单.md", "10_对比_漫剧公司流程.md"]:
        p = MAT / name
        t = p.read_text(encoding="utf-8")
        orig = t
        for old, new in MD_PAIRS:
            t = t.replace(old, new)
        if t != orig:
            p.write_text(t, encoding="utf-8")
            print("  ✅ %s" % name)


def patch_docx(name):
    p = MAT / name
    if not p.exists():
        return
    d = Document(str(p))
    n = 0
    for tb in d.tables:
        for row in tb.rows:
            for cell in row.cells:
                for para in cell.paragraphs:
                    for run in para.runs:
                        for old, new in DOCX_PAIRS:
                            if old in run.text:
                                run.text = run.text.replace(old, new)
                                n += 1
    for para in d.paragraphs:
        for run in para.runs:
            for old, new in DOCX_PAIRS:
                if old in run.text:
                    run.text = run.text.replace(old, new)
                    n += 1
    if n:
        d.save(str(p))
        print("  ✅ %s（%d 处）" % (name, n))
    else:
        print("  - %s 无需改" % name)


def main():
    patch_md()
    for name in ["07_项目复盘_完整版.docx", "10_对比_漫剧公司流程.docx"]:
        patch_docx(name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
