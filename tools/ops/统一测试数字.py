# -*- coding: utf-8 -*-
"""收尾：把「617 个测试」等过期数字统一更新为实测值（663 用例 / 40 文件 / 897 断言）。

为什么必须改：
    简历、作品说明、功能清单、README 里都写着「617 个 pytest 测试（32 文件 / 839 断言）」，
    但今晚新增了字幕字体等单测，实测是 663 用例 / 40 个测试文件 / 897 条 assert。
    数字对不上是面试最容易被抓的点。

口径：
    用例数 = pytest 收集数（统一用例数.py 实测 663）
    文件数 = tests/test_*.py 的个数（40）
    断言数 = 测试文件里 assert 语句条数（897）
"""
import sys
from pathlib import Path

from docx import Document

sys.stdout.reconfigure(encoding="utf-8")

MANJU = Path(r"D:\deepseek文件区\manju")
MAT = Path(r"D:\deepseek文件区\求职材料")

REPLACEMENTS = [
    # (旧, 新)
    ("617 个测试", "663 个测试"),
    ("617 个自动化测试", "663 个自动化测试"),
    ("617 个 pytest 测试（32 文件 / 839 断言）", "663 个 pytest 测试（40 文件 / 897 断言）"),
    ("617 个 pytest 测试", "663 个 pytest 测试"),
    ("32 文件 / 839 断言", "40 文件 / 897 断言"),
]


def patch_text_file(p: Path):
    t = p.read_text(encoding="utf-8")
    orig = t
    for old, new in REPLACEMENTS:
        t = t.replace(old, new)
    if t != orig:
        p.write_text(t, encoding="utf-8")
        print("  ✅ %s" % p.name)
        return True
    return False


def patch_docx(p: Path):
    d = Document(str(p))
    changed = 0
    for para in d.paragraphs:
        for run in para.runs:
            for old, new in REPLACEMENTS:
                if old in run.text:
                    run.text = run.text.replace(old, new)
                    changed += 1
    for tb in d.tables:
        for row in tb.rows:
            for cell in row.cells:
                for para in cell.paragraphs:
                    for run in para.runs:
                        for old, new in REPLACEMENTS:
                            if old in run.text:
                                run.text = run.text.replace(old, new)
                                changed += 1
    if changed:
        d.save(str(p))
        print("  ✅ %s（%d 处）" % (p.name, changed))
    else:
        print("  - %s 无需改" % p.name)


def main():
    print("=== manju 仓库 ===")
    for rel in ["README.md", "docs/安装说明.md", "docs/README.md"]:
        p = MANJU / rel
        if p.exists():
            patch_text_file(p)

    print("=== 求职材料 md ===")
    for p in MAT.glob("*.md"):
        patch_text_file(p)

    print("=== 求职材料 docx ===")
    for name in ["01_简历_陈油波.docx", "02_作品说明.docx"]:
        p = MAT / name
        if p.exists():
            patch_docx(p)

    print("=== 检查还有没有 617 残留 ===")
    left = []
    for root in (MANJU, MAT):
        for p in root.rglob("*"):
            if p.suffix in (".md", ".py") and p.is_file() and ".git" not in str(p):
                try:
                    if "617" in p.read_text(encoding="utf-8"):
                        left.append(str(p.relative_to(root)))
                except Exception:  # noqa: BLE001
                    pass
    print("  剩余含 617 的文本文件: %s" % (left[:8] or "无 ✅"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
