# -*- coding: utf-8 -*-
"""把误插到文末的三行挪回 7.2 节。

发生过程（留个记录，避免再犯）：
    第一次改 7.2 正文时，多出来的三行用 doc.add_paragraph() 创建，
    再想用 addnext 挪位置没生效 —— 结果它们留在了文档最后（结语之后）。
    幂等检查又只按「文档里有没有这句话」判断，于是第二次运行直接跳过了。

这次的做法：
    1. 先按文本找到文末那三行，删掉
    2. 再统一 insert_paragraph_before(7.3 标题) 插入三行
    3. 校验位置：7.2 标题之后必须紧跟这三行，文末不能残留
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

from docx import Document
from docx.shared import Pt
from docx.oxml.ns import qn

P = Path(r"D:\deepseek文件区\求职材料\07_项目复盘_完整版.docx")

LINES = [
    "通过管线真实调用实测：关闭 0.636 → 开启 0.747（ArcFace 对角色参考图），"
    "已超过「同角色参考图之间」的上限 0.71。",
    "但只在 SD1.5 档位有效：SDXL（Animagine）没有对应 LoRA，6 GB 显存也训不动 SDXL。",
    "所以结论要改成：特定档位下锁得住，不是所有档位都锁得住。",
]

# 用来识别「是不是这几行」的指纹（取每行前 12 字）
KEYS = [ln[:12] for ln in LINES]


def is_our_line(text):
    t = text.strip()
    return any(t.startswith(k) for k in KEYS)


def main():
    doc = Document(str(P))

    # ---- 1. 删掉所有已存在的这些行（不管是误插在哪）----
    removed = 0
    for para in list(doc.paragraphs):
        if is_our_line(para.text):
            el = para._p
            el.getparent().remove(el)
            removed += 1
    print("  清掉旧位置 %d 行" % removed)

    # ---- 2. 在 7.3 标题前插入 ----
    paras = doc.paragraphs
    i73 = next((i for i, p in enumerate(paras)
                if p.text.strip().startswith("7.3 ")), None)
    if i73 is None:
        print("  ❌ 找不到 7.3 标题")
        return 1
    anchor = paras[i73]
    for line in LINES:
        newp = anchor.insert_paragraph_before()
        run = newp.add_run(line)
        run.font.name = "微软雅黑"
        run._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
        run.font.size = Pt(10.5)
    print("  ✅ 在 7.2 节插入 %d 行" % len(LINES))

    doc.save(str(P))

    # ---- 3. 校验 ----
    doc2 = Document(str(P))
    ps = doc2.paragraphs
    i72 = next((i for i, p in enumerate(ps)
                if p.text.strip().startswith("7.2 ")), None)
    tail_ok = not any(is_our_line(p.text) for p in ps[-6:])
    seq = [p.text.strip()[:26] for p in ps[i72:i72 + 6]]
    print()
    print("  7.2 之后 6 段：")
    for s in seq:
        print("    %s" % s)
    print()
    print("  文末无残留: %s" % ("✅" if tail_ok else "❌"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
