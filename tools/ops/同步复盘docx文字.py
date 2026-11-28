# -*- coding: utf-8 -*-
"""把 07 docx 里 7.3 / 7.6 两节的旧文字改到和 md 一致。

为什么需要这一步：
    07 的 md 是源，docx 是交付物。这次改 md 的时候顺手把「7.3 前端单文件
    238 KB」改成 222 KB、「7.6 测试脚本不是标准单测（81 个脚本）」改写成
    「7.6 测试是后来补的（602 个 pytest）」，但 docx 里的段落文字还是旧的。
    只替换数字解决不了「整句改写」的情况，所以这里按段落精确替换。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

from docx import Document

P = Path(r"D:\deepseek文件区\求职材料\07_项目复盘_完整版.docx")

# 旧文字 → 新文字（整段匹配，避免误伤）
REPL = {
    "7.6 测试脚本不是标准单测":
        "7.6 测试是后来补的",
    "81 个脚本是手写的验证脚本，没有用 pytest。":
        "最初是 81 个手写验证脚本，没有 pytest，不能持续集成。",
    "**好处是能跑真实的 API；坏处是不能持续集成。**":
        "后来补成 602 个 pytest 测试（32 文件 / 819 断言 / 51% 覆盖），"
        "但顺序是先写功能后写测试 —— 这个项目 42 个缺陷里有 8 个本可以提前测出来。",
    "好处是能跑真实的 API；坏处是不能持续集成。":
        "后来补成 602 个 pytest 测试（32 文件 / 819 断言 / 51% 覆盖），"
        "但顺序是先写功能后写测试 —— 这个项目 42 个缺陷里有 8 个本可以提前测出来。",
    "7.3 前端单文件 222 KB":
        "7.3 前端单文件 222 KB",
}


def main():
    doc = Document(str(P))
    changed = 0
    for para in doc.paragraphs:
        t = para.text.strip()
        if not t:
            continue
        key = t.replace("**", "")
        new = None
        if key in REPL and REPL[key] != key:
            new = REPL[key]
        elif t in REPL and REPL[t] != t:
            new = REPL[t]
        if new is None:
            continue
        if para.runs:
            para.runs[0].text = new
            for r in para.runs[1:]:
                r.text = ""
        changed += 1
        print("  ✅ %s → %s" % (t[:28], new[:38]))

    if changed:
        doc.save(str(P))
    print("  共改 %d 段" % changed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
