# -*- coding: utf-8 -*-
"""把简历 docx 的纸张调成 A4 并收紧页边距（默认是 Letter + 3.17cm 边距，浪费空间）。

为什么需要：
    md转docx.py 用的是 python-docx 默认版面 —— Letter 纸（21.6×27.9cm）+ 上下 2.54 /
    左右 3.17cm 边距。中文简历按 A4 打印时内容会被挤到第二页，观感差一截。
    这里只改版面不动内容，跑完重新导 PDF 就能压回一页。
"""
import sys
from pathlib import Path

from docx import Document
from docx.shared import Cm

sys.stdout.reconfigure(encoding="utf-8")


def tighten(path: Path, top=1.8, bottom=1.8, left=2.2, right=2.2):
    """A4 + 收紧边距；返回改前的尺寸用于确认。"""
    d = Document(str(path))
    s = d.sections[0]
    before = (round(s.page_width.cm, 1), round(s.page_height.cm, 1),
              round(s.left_margin.cm, 2), round(s.top_margin.cm, 2))
    s.page_width = Cm(21.0)      # A4 宽
    s.page_height = Cm(29.7)     # A4 高（比 Letter 高 1.8cm，正好救回一行半）
    s.top_margin = Cm(top)
    s.bottom_margin = Cm(bottom)
    s.left_margin = Cm(left)
    s.right_margin = Cm(right)
    d.save(str(path))
    return before


if __name__ == "__main__":
    for rel in sys.argv[1:]:
        p = Path(rel)
        if not p.exists():
            print("  ⚠️ 缺文件 %s" % p)
            continue
        before = tighten(p)
        print("  ✅ %s  %s → A4(21.0×29.7) 边距 1.8/1.8/2.2/2.2" % (p.name, before))
