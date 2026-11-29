# -*- coding: utf-8 -*-
"""再压 5 行回 4 页：删「交付物清单」小节，把「可替换的供应商」并进「部署与上手」。

为什么删这两个：
    · 「交付物清单」：面试看素材包实物 / 08 功能清单里有完整清单，简历里留一行够了
    · 「可替换的供应商」：核心技能第 1 条「架构分层」已经讲了统一签名，
      这里只需要保留「换供应商只注册一个文件」这一句，不需要独立小节
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

from docx import Document

P = Path(r"D:\deepseek文件区\求职材料\01_简历_chen-aigc.docx")

KEEP_SUPPLIER = ("· 换供应商只注册一个文件、业务代码 0 行改动：已接入剧本 9 家、出图 4 家、"
                 "视频 5 家、配音 4 家，配乐/剪辑/日志各 4–5 个实现。")


def set_text(p, t):
    if p.runs:
        p.runs[0].text = t
        for r in p.runs[1:]:
            r.text = ""
    else:
        p.add_run(t)


def drop(p):
    el = p._p
    el.getparent().remove(el)


def find(ps, title):
    return next((k for k, p in enumerate(ps) if p.text.strip() == title), None)


def main():
    doc = Document(str(P))
    ps = doc.paragraphs

    # 1) 供应商小节：把 bullet 文本压缩，删掉小节标题
    i_sup = next((k for k, p in enumerate(ps) if p.text.strip().startswith("可替换的供应商")), None)
    if i_sup is not None:
        j = i_sup + 1
        while j < len(ps) and ps[j].text.strip().startswith("·"):
            if j == i_sup + 1:
                set_text(ps[j], KEEP_SUPPLIER)
            else:
                drop(ps[j])
            j += 1
        drop(ps[i_sup])
        print("  ✅ 供应商小节已合并成一行并去掉标题")
    else:
        print("  ⚠️ 没找到供应商小节")

    # 2) 删「交付物清单」小节（标题 + 其下 bullet），但把那行内容并到「成本模型」末尾
    doc2 = Document(str(P))
    ps2 = doc2.paragraphs
    i_del = find(ps2, "交付物清单")
    if i_del is not None:
        j = i_del + 1
        while j < len(ps2) and ps2[j].text.strip().startswith("·"):
            drop(ps2[j])
            j += 1
        drop(ps2[i_del])
        print("  ✅ 已删「交付物清单」小节")
    doc2.save(str(P))

    # 3) 复查
    doc3 = Document(str(P))
    ps3 = doc3.paragraphs
    print()
    print("  剩余小节:")
    for p in ps3:
        t = p.text.strip()
        if t and not t.startswith("·") and len(t) < 22:
            print("    %s" % t)
    print()
    print("  段落数: %d" % len(ps3))
    return 0


if __name__ == "__main__":
    sys.exit(main())
