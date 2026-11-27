# -*- coding: utf-8 -*-
"""同步求职材料里其余文件的项目数字（旧 → 新）。

涉及文件：
    求职材料/04_投递话术_AIGC岗.md
    求职材料/05_在线简历填写模板.md / .docx
    求职材料/07_项目复盘_完整版.md / .docx

replace 顺序：具体句 → 泛化词，避免"先替换了短词导致长句匹配不上"。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\deepseek文件区\求职材料")

# 顺序重要：长/具体的放前面
PAIRS = [
    # 05 模板里的具体句
    ("27,996 行 Python、97 个文件", "34,185 行 Python、119 个文件"),
    ("自建 81 个测试脚本覆盖 122 个接口", "建了 456 个 pytest 测试，覆盖 50% 代码"),
    ("81 个测试脚本覆盖 122 个接口", "456 个 pytest 测试覆盖 50% 代码"),
    ("累计定位并修复 14 个缺陷，其中 3 个严重级",
     "累计定位并修复 42 个缺陷，其中 5 个严重级"),
    ("发现并修复 14 个缺陷，包括自己引入的 3 个严重级",
     "发现并修复 42 个缺陷，包括自己引入的 5 个严重级"),
    # 07 复盘里的
    ("28,014 行 Python，97 个文件，128 个 REST 端点",
     "34,185 行 Python，119 个文件，135 个 REST 端点"),
    ("| **Python** | 28,014 行 / 97 文件 |",
     "| **Python** | 34,185 行 / 119 文件 |"),
    ("128 个 REST 端点 · 18 个管理页面 · 238 KB 单页前端",
     "135 个 REST 端点 · 18 个管理页面 · 27 模块前端"),
    ("28,014 行 Python，97 个文件", "34,185 行 Python，119 个文件"),
    # 04 AIGC 岗话术
    ("128 个接口、2.8 万行代码", "135 个接口、3.4 万行代码"),
    # 通用（放最后）
    ("28,014", "34,185"),
    ("97 个文件", "119 个文件"),
    ("97 文件", "119 文件"),
    ("128 个 REST 端点", "135 个 REST 端点"),
    ("128 个 REST", "135 个 REST"),
    ("128 个接口", "135 个接口"),
    ("122 个接口", "135 个接口"),
    ("2.8 万行", "3.4 万行"),
    ("81 个测试脚本", "456 个测试"),
    ("81 个测试", "456 个测试"),
    ("18 个管理页面、81 个测试脚本", "18 个管理页面、456 个测试"),
    ("14 个缺陷", "42 个缺陷"),
    ("47 个可替换", "54 个可替换"),
    ("50 个实现", "54 个实现"),
    ("37 真实 + 13 占位", "47 真实 + 7 占位"),
]


def fix_text(text):
    n = 0
    for old, new in PAIRS:
        if old in text:
            n += text.count(old)
            text = text.replace(old, new)
    return text, n


def do_md(path):
    t = path.read_text(encoding="utf-8")
    t2, n = fix_text(t)
    if n:
        path.write_text(t2, encoding="utf-8")
    print("  %-34s md  改 %d 处" % (path.name, n))


def do_docx(path):
    from docx import Document

    doc = Document(str(path))
    n = 0

    def handle_para(p):
        nonlocal n
        full = p.text
        fixed, k = fix_text(full)
        if k and p.runs:
            p.runs[0].text = fixed
            for r in p.runs[1:]:
                r.text = ""
            n += k

    for p in doc.paragraphs:
        handle_para(p)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    handle_para(p)

    if n:
        doc.save(str(path))
    print("  %-34s docx 改 %d 处" % (path.name, n))


TARGETS = [
    "04_投递话术_AIGC岗.md",
    "05_在线简历填写模板.md",
    "05_在线简历填写模板.docx",
    "07_项目复盘_完整版.md",
    "07_项目复盘_完整版.docx",
]

print("=" * 62)
for name in TARGETS:
    p = ROOT / name
    if not p.exists():
        print("  ⚠️ 不存在: %s" % name)
        continue
    if p.suffix == ".md":
        do_md(p)
    else:
        do_docx(p)

print()
print("=== 复查 ===")
KEY = ["28,014", "27,996", "97 个文件", "122 个接口", "128 个接口",
       "128 个 REST", "2.8 万行", "81 个测试", "14 个缺陷"]
for name in TARGETS:
    p = ROOT / name
    if not p.exists():
        continue
    if p.suffix == ".md":
        text = p.read_text(encoding="utf-8")
    else:
        from docx import Document
        d = Document(str(p))
        parts = [x.text for x in d.paragraphs]
        for tb in d.tables:
            for row in tb.rows:
                for cell in row.cells:
                    parts.append(cell.text)
        text = "\n".join(parts)
    hits = [k for k in KEY if k in text]
    print("  %-34s %s" % (name, ("⚠️ " + str(hits)) if hits else "✅"))
