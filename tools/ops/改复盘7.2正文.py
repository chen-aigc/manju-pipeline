# -*- coding: utf-8 -*-
"""把 07 docx 里 7.2 节的正文改成「训了 LoRA」的实测版本。

为什么必须单独改正文：
    标题已经改成「7.2 LoRA 只训了 SD1.5 一个角色」，但正文还是
    旧的两句「基本一致 / 知道怎么做，但没做」。标题和正文矛盾比不改更糟。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

from docx import Document
from docx.shared import Pt
from docx.oxml.ns import qn

P = Path(r"D:\deepseek文件区\求职材料\07_项目复盘_完整版.docx")


def set_para_text(para, text):
    if para.runs:
        para.runs[0].text = text
        for r in para.runs[1:]:
            r.text = ""
    else:
        run = para.add_run(text)
        run.font.name = "微软雅黑"
        run._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
        run.font.size = Pt(10.5)


def main():
    doc = Document(str(P))

    idx = None
    for i, p in enumerate(doc.paragraphs):
        if p.text.strip().startswith("7.2 "):
            idx = i
            break
    if idx is None:
        print("  ❌ 找不到 7.2 节")
        return 1

    paras = doc.paragraphs
    # 第 2、3 段是旧正文（「角色一致性只能做到…」/「知道怎么做，但没做。」）
    new_lines = [
        "角色一致性只能做到「基本一致」，不是「完全一致」——这句话在训 LoRA 之前是对的。",
        "后来训了：月白角色 LoRA（SD1.5 / Counterfeit），1200 步 / 30 分钟 / RTX 3060 6GB / 成本 ¥0。",
        "通过管线真实调用实测：关闭 0.636 → 开启 0.747（ArcFace 对角色参考图），"
        "已超过「同角色参考图之间」的上限 0.71。",
        "但只在 SD1.5 档位有效：SDXL（Animagine）没有对应 LoRA，6 GB 显存也训不动 SDXL。",
        "所以结论要改成：特定档位下锁得住，不是所有档位都锁得住。",
    ]

    # 覆盖原来两段，多出来的插入到后面
    targets = [paras[idx + 1], paras[idx + 2]]
    for i, text in enumerate(new_lines):
        if i < len(targets):
            set_para_text(targets[i], text)
        else:
            anchor = targets[-1]
            np = anchor.insert_paragraph_before(text)
            # insert_paragraph_before 插在前面，所以这里改为在末尾追加
            np._p.getparent().remove(np._p)
            newp = doc.add_paragraph()
            run = newp.add_run(text)
            run.font.name = "微软雅黑"
            run._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
            run.font.size = Pt(10.5)
            # 移到 7.2 段之后
            paras[-1]._p.addnext(newp._p)

    doc.save(str(P))
    print("  ✅ 7.2 正文已改成实测版本")
    return 0


if __name__ == "__main__":
    sys.exit(main())
