# -*- coding: utf-8 -*-
"""核实第二类问题：文档/简历里的数字与代码实际是否一致。

对照三方：
    A. 代码实测（上一支脚本算出）
    B. README / docs 里的写法
    C. 简历与求职材料里的写法
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\deepseek文件区\manju")


def read(p):
    try:
        return Path(p).read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""


def main():
    readme = read(ROOT / "README.md")
    print("=" * 78)
    print("【二】README 里的关键数字（逐项对照实测）")
    print("=" * 78)

    # 端点
    print("1) 端点数量")
    for pat, label in [(r"(\d+)\s*个?\s*REST", "REST 端点"),
                       (r"端点[^0-9]{0,6}(\d+)", "端点（后置）"),
                       (r"(\d+)\s*个\s*接口", "接口")]:
        for m in re.findall(pat, readme)[:5]:
            print("   README 写法: %s = %s" % (label, m))
    print("   实测装饰器: 139 / 去重路径: 121 / /api 前缀: 136")

    # 编排器行数
    print()
    print("2) 编排器行数")
    for m in re.findall(r"(\d[\d,]*)\s*行[^。\n]{0,12}orchestrator", readme)[:3]:
        print("   README: %s 行" % m)
    orch_dir = ROOT / "src/manju/core/orchestrator"
    orch_lines = sum(len(f.read_text(encoding="utf-8").split("\n"))
                     for f in orch_dir.glob("*.py"))
    print("   实测 orchestrator 包: %d 行" % orch_lines)

    # core 模块数
    print()
    print("3) core 模块数")
    for m in re.findall(r"(\d+)\s*个核心模块", readme)[:5]:
        print("   README: %s 个核心模块" % m)
    print("   实测: core 直属 .py 47 / 含子目录 53（去 __init__ 51）")

    # docs 数
    print()
    print("4) 文档数量")
    for m in re.findall(r"(\d+)\s*份文档", readme)[:5]:
        print("   README: %s 份文档" % m)
    print("   实测 docs/: 26 个文件（24 .md + 2 .docx）")

    # 插件数
    print()
    print("5) 插件/Provider 数")
    for m in re.findall(r"(\d+)\s*个?\s*(?:AI\s*)?(?:Provider|插件|实现)", readme)[:8]:
        print("   README: %s" % m)
    print("   实测: plugins/ 下 33 个 .py，82 个类定义（13 个 Mock/Manual/Placeholder/Null 系）")

    # 测试与覆盖
    print()
    print("6) 测试与覆盖率")
    for m in re.findall(r"(\d+)\s*个\s*pytest", readme)[:3]:
        print("   README: %s 个 pytest" % m)
    for m in re.findall(r"(\d+)\s*%", readme)[:6]:
        print("   README 百分比: %s%%" % m)
    print("   实测: 33 个测试文件 / 598 个 def test_ / parametrize 5 处")
    print("   覆盖率产物: 只有 1 个（可能 .coverage），pyproject 无 [tool.coverage]")

    # 前端
    print()
    print("7) 前端规模")
    for m in re.findall(r"(\d+)\s*个模块", readme)[:5]:
        print("   README「模块」: %s" % m)
    for m in re.findall(r"(\d+(?:\.\d+)?)\s*KB", readme)[:6]:
        print("   README KB 值: %s" % m)
    print("   实测: static/app 22 个 .js / 7143 行；legacy/index.html 222 KB 仍在")

    # 层数
    print()
    print("8) 架构层数表述")
    for kw in ["三层", "四层", "五层"]:
        n = readme.count(kw)
        if n:
            print("   README 里「%s」出现 %d 次" % (kw, n))
    print("   实测分层: 插件层 / 核心层 / 服务层 = 3 层（文档表格可能画第 4 行）")

    # 一致性关键词
    print()
    print("9) 已知局限/失败描述")
    for kw in ["CLIP", "ArcFace", "buffalo", "下载中", "222 KB", "改起来慢"]:
        idx = [m.start() for m in re.finditer(kw, readme)]
        if idx:
            print("   README 出现「%s」%d 次" % (kw, len(idx)))
            for i in idx[:2]:
                seg = readme[max(0, i - 60):i + 80].replace("\n", " ")
                print("      …%s…" % seg.strip()[:130])

    # 30 秒版 / 成品图
    print()
    print("10) README 结构与成品展示")
    lines = readme.split("\n")
    print("   README 行数: %d，字符数: %d（约 %.1f 万 token）"
          % (len(lines), len(readme), len(readme) / 1000))
    print("   前 40 行里出现图片语法 ![](: %s"
          % ("是" if "![" in "\n".join(lines[:40]) else "否"))
    print("   全文图片数: %d" % len(re.findall(r"!\[", readme)))
    print("   全文视频/gif 引用: %d" % len(re.findall(r"\.(mp4|gif)", readme, re.I)))
    print("   前 15 行标题:")
    for l in lines[:15]:
        if l.strip():
            print("      %s" % l.strip()[:80])

    # ---------- 【三】docs 里的冲突数字 ----------
    print()
    print("=" * 78)
    print("【三】docs/ 里的数字与说法")
    print("=" * 78)
    arch = read(ROOT / "docs" / "架构设计.md")
    arch2 = read(ROOT / "docs" / "架构说明.md")
    for name, t in [("架构设计.md", arch), ("架构说明.md", arch2)]:
        if not t:
            continue
        print("── %s（%d 行）" % (name, len(t.split("\n"))))
        for pat, label in [(r"(\d+)\s*个?\s*REST", "REST"),
                           (r"(\d+)\s*个\s*端点", "端点"),
                           (r"(\d[\d,]*)\s*行", "行数"),
                           (r"(\d+)\s*个核心模块", "核心模块")]:
            vals = re.findall(pat, t)[:4]
            if vals:
                print("   %s: %s" % (label, vals))
        for kw in ["buffalo_l", "下载中", "CLIP", "ArcFace"]:
            if kw in t:
                i = t.find(kw)
                print("   含「%s」: …%s…" % (kw, t[max(0, i - 50):i + 70].replace("\n", " ")[:130]))

    # ---------- 【四】简历与求职材料里的数字 ----------
    print()
    print("=" * 78)
    print("【四】简历/材料里的数字（这些会被面试官当面对照仓库）")
    print("=" * 78)
    try:
        from docx import Document
        doc = Document(r"D:\deepseek文件区\求职材料\01_简历_陈油波.docx")
        resume = "\n".join(p.text for p in doc.paragraphs)
    except Exception as e:
        resume = ""
        print("  读取简历失败: %r" % e)
    if resume:
        for pat, label in [(r"(\d[\d,]*)\s*行 Python", "Python 行数"),
                           (r"（(\d+)\s*个文件）", "文件数"),
                           (r"(\d+)\s*个 AI Provider", "Provider"),
                           (r"(\d+)\s*个 REST 端点", "REST"),
                           (r"(\d+)\s*个管理页面|(\d+)\s*页", "页面"),
                           (r"(\d+)\s*个 pytest 测试", "pytest"),
                           (r"(\d+)\s*个断言", "断言"),
                           (r"(\d+)\s*%", "覆盖率")]:
            vals = re.findall(pat, resume)[:4]
            if vals:
                print("   简历 %-12s: %s" % (label, vals))

    # 实测：全仓 .py 行数/文件数（排除 venv/node_modules）
    py_files, py_lines = [], 0
    for p in ROOT.rglob("*.py"):
        s = str(p)
        if any(x in s for x in ["\\.venv", "node_modules", "__pycache__", "\\.git"]):
            continue
        py_files.append(p)
        py_lines += len(read(p).split("\n"))
    print()
    print("   实测全仓 .py: %d 个文件 / %d 行" % (len(py_files), py_lines))
    src_files, src_lines = [], 0
    for p in (ROOT / "src").rglob("*.py"):
        src_files.append(p)
        src_lines += len(read(p).split("\n"))
    print("   实测 src/ 下: %d 个文件 / %d 行" % (len(src_files), src_lines))


if __name__ == "__main__":
    main()
