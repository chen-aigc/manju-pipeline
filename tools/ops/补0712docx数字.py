# -*- coding: utf-8 -*-
"""对 05 / 07 的 docx 做 run 级替换（不重新排版，只改数字）。

为什么不重新从 md 生成 07：
    07_项目复盘_完整版.docx 是手工排版过的 400 段长文档（1868 行 md），
    用 md转docx 重生成会丢掉原有排版（标题层级、表格样式）。
    只替换 run 文本里的数字，风险最小。
"""
import sys
from pathlib import Path

from docx import Document

sys.stdout.reconfigure(encoding="utf-8")

MAT = Path(r"D:\deepseek文件区\求职材料")

PAIRS = [
    ("617 个测试", "663 个测试"),
    ("617 个自动化测试", "663 个自动化测试"),
    ("617 个 pytest 测试（32 文件 / 839 断言）", "663 个 pytest 测试（40 文件 / 897 断言）"),
    ("617 个 pytest 测试", "663 个 pytest 测试"),
    ("32 文件 / 839 断言", "40 文件 / 897 断言"),
    ("617 个用例", "663 个用例"),
    ("617 个自动化用例", "663 个自动化用例"),
]


def patch(path: Path):
    d = Document(str(path))
    n = 0
    for para in d.paragraphs:
        for run in para.runs:
            for old, new in PAIRS:
                if old in run.text:
                    run.text = run.text.replace(old, new)
                    n += 1
    for tb in d.tables:
        for row in tb.rows:
            for cell in row.cells:
                for para in cell.paragraphs:
                    for run in para.runs:
                        for old, new in PAIRS:
                            if old in run.text:
                                run.text = run.text.replace(old, new)
                                n += 1
    if n:
        d.save(str(path))
        print("  ✅ %s（%d 处）" % (path.name, n))
    else:
        print("  - %s 无需改" % path.name)
        # 打印是否还有 617（可能在别的 run 拼接里）
        for para in d.paragraphs:
            if "617" in para.text:
                print("     仍有 617 的段落: %s" % para.text[:80])
                break


def main():
    for name in ["05_在线简历填写模板.docx", "07_项目复盘_完整版.docx"]:
        p = MAT / name
        if p.exists():
            patch(p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
