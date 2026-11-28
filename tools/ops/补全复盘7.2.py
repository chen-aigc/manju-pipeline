# -*- coding: utf-8 -*-
"""补全 07 docx 7.2 节缺的三行（上一版只写进去两行）。

上一版为什么失败：
    想用 doc.add_paragraph() 再 addnext 挪位置，结果只处理了前两行
    （覆盖原有两段），后面三行插入逻辑没生效。
    这次改成统一用「在 7.3 标题前依次插入」，顺序自然正确。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

from docx import Document
from docx.shared import Pt
from docx.oxml.ns import qn

P = Path(r"D:\deepseek文件区\求职材料\07_项目复盘_完整版.docx")

EXTRA = [
    "通过管线真实调用实测：关闭 0.636 → 开启 0.747（ArcFace 对角色参考图），"
    "已超过「同角色参考图之间」的上限 0.71。",
    "但只在 SD1.5 档位有效：SDXL（Animagine）没有对应 LoRA，6 GB 显存也训不动 SDXL。",
    "所以结论要改成：特定档位下锁得住，不是所有档位都锁得住。",
]


def main():
    doc = Document(str(P))
    paras = doc.paragraphs

    # 已经补过就跳过（幂等）
    joined = "\n".join(p.text for p in paras)
    if "0.636 → 开启 0.747" in joined:
        print("  已经补过了，跳过")
        return 0

    # 找 7.2 标题和 7.3 标题
    i72 = next((i for i, p in enumerate(paras)
                if p.text.strip().startswith("7.2 ")), None)
    i73 = next((i for i, p in enumerate(paras)
                if p.text.strip().startswith("7.3 ")), None)
    if i72 is None or i73 is None:
        print("  ❌ 找不到 7.2 / 7.3 标题（%s / %s）" % (i72, i73))
        return 1

    anchor = paras[i73]
    for line in EXTRA:
        newp = anchor.insert_paragraph_before()
        run = newp.add_run(line)
        run.font.name = "微软雅黑"
        run._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
        run.font.size = Pt(10.5)

    doc.save(str(P))
    print("  ✅ 补了 %d 行" % len(EXTRA))
    return 0


if __name__ == "__main__":
    sys.exit(main())
