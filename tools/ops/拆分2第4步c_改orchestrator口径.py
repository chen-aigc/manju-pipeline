# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""拆分第 4 步收尾：把「orchestrator 行数」的校验口径改成「包总行数」。

为什么必须改口径：
    orchestrator 从单文件变成包之后，`test_orchestrator_line_count` 直接
    读 `core/orchestrator.py` 就 FileNotFoundError。文档里的「1,974 行」
    也失去了对应物。

新口径（写进测试和文档，避免以后又对不上）：
    **orchestrator 包内所有 .py 的行数之和**（含 __init__.py 与平台无关代码）
    拆前 1,974 行 → 拆后略多几行（每个模块多了 docstring 与 import 块）。
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju_split2")
TEST = R / "tests/test_docs_consistency.py"


def package_lines() -> int:
    base = R / "src/manju/core/orchestrator"
    return sum(len(p.read_text(encoding="utf-8").split("\n")) for p in base.glob("*.py"))


def main():
    n = package_lines()
    print("  orchestrator 包总行数: %d" % n)

    t = TEST.read_text(encoding="utf-8")
    # 1) 加一个辅助函数
    if "def _orchestrator_lines()" not in t:
        t = t.replace(
            "def _core_module_count() -> int:",
            "def _orchestrator_lines() -> int:\n"
            "    \"\"\"orchestrator 包内所有 .py 的行数之和。\n\n"
            "    为什么要这个口径（2026-12-06）：\n"
            "        orchestrator 从单文件拆成了包（base / stages_* / extras），\n"
            "        再按「单个文件行数」校验就没对应物了。\n"
            "        包总行数才是「这块逻辑有多大」的度量。\n"
            "    \"\"\"\n"
            "    base = ROOT / \"src/manju/core/orchestrator\"\n"
            "    return sum(len(p.read_text(encoding=\"utf-8\").split(\"\\n\"))\n"
            "               for p in base.glob(\"*.py\"))\n\n\n"
            "def _core_module_count() -> int:", 1)
        print("  ✅ 测试加了 _orchestrator_lines()")

    # 2) 两处断言改用新函数
    t = t.replace('n = _line_count("core/orchestrator.py")',
                  'n = _orchestrator_lines()')
    TEST.write_text(t, encoding="utf-8")
    print("  ✅ 两处断言的取值方式已改")

    # 3) 文档里的数字（README / 架构设计）
    for rel in ("README.md", "docs/架构设计.md", "docs/重构计划.md"):
        p = R / rel
        if not p.exists():
            continue
        d = p.read_text(encoding="utf-8")
        before = d
        d = re.sub(r"orchestrator(?:\.py)?（(\d[\d,]*) 行", "orchestrator 包（%d 行" % n, d)
        d = re.sub(r"orchestrator\.py \((\d[\d,]*) 行\)", "orchestrator 包 (%d 行)" % n, d)
        d = re.sub(r"orchestrator\.py\D{0,6}(\d[\d,]*) 行", "orchestrator 包 %d 行" % n, d)
        if d != before:
            p.write_text(d, encoding="utf-8")
            print("  ✅ %s 已同步为 %d 行" % (rel, n))
    return 0


if __name__ == "__main__":
    sys.exit(main())
