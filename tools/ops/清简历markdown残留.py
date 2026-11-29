# -*- coding: utf-8 -*-
"""清掉简历 docx 里残留的 markdown 标记，并修一个字误。

问题：
    1. 我用脚本写入的文本里带了 markdown 的 ** 和反引号（`），
       python-docx 不会解析这些，所以原样留在 Word 里很难看。
    2. 「溯源与 IL」是打错了，应该是「溯源与 IOC」。

做法：只清 docx 里的 ** 和 ` 字符，不动正文其它内容。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

from docx import Document

P = Path(r"D:\deepseek文件区\求职材料\01_简历_chen-aigc.docx")


def clean(t):
    out = t.replace("**", "").replace("`", "")
    out = out.replace("溯源与 IL", "溯源与 IOC")
    return out


def set_text(para, text):
    if para.runs:
        para.runs[0].text = text
        for r in para.runs[1:]:
            r.text = ""
    else:
        para.add_run(text)


def main():
    doc = Document(str(P))
    n = 0
    for para in doc.paragraphs:
        t = para.text
        c = clean(t)
        if c != t:
            set_text(para, c)
            n += 1
            print("  改: %s" % c[:72])
    for tb in doc.tables:
        for row in tb.rows:
            for cell in row.cells:
                for para in cell.paragraphs:
                    t = para.text
                    c = clean(t)
                    if c != t:
                        set_text(para, c)
                        n += 1
    doc.save(str(P))
    print()
    print("  共修 %d 段" % n)

    # 复查
    doc2 = Document(str(P))
    bad = [p.text[:60] for p in doc2.paragraphs
           if "**" in p.text or "`" in p.text or "溯源与 IL" in p.text]
    print("  残留: %s" % ("✅ 无" if not bad else bad))
    return 0


if __name__ == "__main__":
    sys.exit(main())
