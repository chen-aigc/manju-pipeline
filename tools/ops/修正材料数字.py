# -*- coding: utf-8 -*-
"""把求职材料里的过期数字改成实测值（只有 137→139、50→54、旧前端描述三处）。

为什么只改这三处：
    222 KB 在 07 复盘里大量出现，但那些是「重构前是什么样」的历史叙述，
    属于事实记录，不该改。只有把它当「现状/局限」写的句子才要改。

替换策略：
    先试 run 级替换（保留粗体等格式）；
    跨 run 的段落再用「整段重写」兜底，并打警告方便事后核对。
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

from docx import Document

BASE = Path(r"D:\deepseek文件区\求职材料")

# 纯文本替换（md 与 docx 通用）
TEXT_RULES = [
    ("137 个 REST 端点", "139 个 REST 接口"),
    ("137 个 REST 接口", "139 个 REST 接口"),
    ("137 个接口", "139 个接口"),
    ("137 个端点", "139 个端点"),
    ("137 个路由", "139 个路由"),
    ("FastAPI 137 端点", "FastAPI 139 接口"),
    ("| **REST 端点** | 137 个 |", "| **REST 端点** | 139 个 |"),
    ("REST 端点 | 137 个", "REST 端点 | 139 个"),
    ("50 个实现", "54 个实现"),
]

# 只对特定文件做的替换（避免误伤历史叙述）
FILE_RULES = {
    "04_面试问答准备.md": [
        ("第三，前端没有框架。222 KB 单文件，改起来慢。好处是不依赖 npm。",
         "第三，前端没有框架。现在拆成了 27 个原生 ES Module，好处是不依赖 npm，"
         "代价是没有组件生态和类型检查。"),
    ],
    "08_管线功能清单.md": [
        ("依据代码实测生成（2026-11-28）", "依据代码实测生成（2026-12-05 复核）"),
    ],
}

# 只做数字替换、但注意保留历史叙述的文件
SKIP_FILES = {"13_掘金文章清单.md"}


def edit_md(p: Path):
    t = p.read_text(encoding="utf-8")
    orig = t
    n = 0
    for old, new in TEXT_RULES + FILE_RULES.get(p.name, []):
        if old in t:
            n += t.count(old)
            t = t.replace(old, new)
    if t != orig:
        p.write_text(t, encoding="utf-8")
    return n


def edit_docx(p: Path):
    doc = Document(str(p))
    n = 0
    warn = 0
    for para in doc.paragraphs:
        txt = para.text
        if not txt:
            continue
        new_txt = txt
        for old, new in TEXT_RULES:
            if old in new_txt:
                new_txt = new_txt.replace(old, new)
        if new_txt == txt:
            continue
        # 先试 run 级
        ok = False
        for r in para.runs:
            for old, new in TEXT_RULES:
                if old in r.text:
                    r.text = r.text.replace(old, new)
                    ok = True
        if not ok:
            # 兜底：整段重写（会丢段内格式，记警告）
            if para.runs:
                para.runs[0].text = new_txt
                for r in para.runs[1:]:
                    r.text = ""
                warn += 1
            else:
                para.add_run(new_txt)
                warn += 1
        n += 1
    if n:
        doc.save(str(p))
    return n, warn


def main():
    print("=== md 文件 ===")
    for p in sorted(BASE.glob("*.md")):
        if p.name in SKIP_FILES:
            continue
        n = edit_md(p)
        if n:
            print("  ✅ %-30s %d 处" % (p.name, n))

    print()
    print("=== docx 文件 ===")
    for p in sorted(BASE.glob("*.docx")):
        try:
            n, warn = edit_docx(p)
        except Exception as e:  # noqa: BLE001
            print("  ❌ %-30s %r" % (p.name, e))
            continue
        if n:
            print("  ✅ %-30s %d 段%s" % (p.name, n, ("，兜底重写 %d 段" % warn) if warn else ""))

    # ---------- 回读校验 ----------
    print()
    print("=== 回读校验（137 / 50 个实现 是否清干净）===")
    bad = 0
    for p in sorted(BASE.glob("*")):
        if p.suffix not in (".md", ".docx") or p.name.startswith("_"):
            continue
        if p.name in SKIP_FILES:
            continue
        try:
            if p.suffix == ".md":
                t = p.read_text(encoding="utf-8", errors="replace")
            else:
                t = "\n".join(x.text for x in Document(str(p)).paragraphs)
        except Exception:
            continue
        for pat in ["137 个", "50 个实现"]:
            c = t.count(pat)
            if c:
                print("  ⚠️ %-30s 仍含「%s」×%d" % (p.name, pat, c))
                bad += 1
    if not bad:
        print("  ✅ 已无旧写法")


if __name__ == "__main__":
    main()
