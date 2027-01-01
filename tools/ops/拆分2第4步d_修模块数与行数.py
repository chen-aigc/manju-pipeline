# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""拆分第 4 步收尾 2：把 core 模块数口径改成「文件 + 包」，并修 README 行数。

三处要改：
    1) _core_module_count 只数 core/*.py —— orchestrator 变成包之后少算一个。
       新口径：core 下的顶层 .py（不含 __init__）+ 有 __init__.py 的包目录。
       这样「46 个模块」这个数字仍然是准的（orchestrator 包算 1 个模块）。
    2) README 目录树里 `orchestrator.py 编排器（1,974 行）` 要改。
    3) 架构设计里我上一步写成了「2075 行」没有千分位，测试要求「2,075」。

顺带：架构设计的目录树里 core/ 下写的是 orchestrator.py，也要改成 orchestrator/。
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
    formatted = format(n, ",")
    print("  orchestrator 包: %d 行（显示 %s 行）" % (n, formatted))

    # ---------- 1) 测试的 core 模块数口径 ----------
    t = TEST.read_text(encoding="utf-8")
    old = '''def _core_module_count() -> int:
    return len([p for p in (ROOT / "src" / "manju" / "core").glob("*.py")
                if p.name != "__init__.py"])'''
    new = '''def _core_module_count() -> int:
    """core 下的「模块」数：顶层 .py（不含 __init__）+ 有 __init__.py 的包目录。

    为什么要加包目录（2026-12-06）：
        orchestrator 从单文件拆成了包，只数 *.py 会少一个 ——
        「46 个模块」这个对外说法就变成 45，容易让人以为丢东西了。
        包本身就是一个模块单位，算 1 个。
    """
    core = ROOT / "src" / "manju" / "core"
    files = [p for p in core.glob("*.py") if p.name != "__init__.py"]
    pkgs = [d for d in core.iterdir() if d.is_dir() and (d / "__init__.py").exists()]
    return len(files) + len(pkgs)'''
    assert old in t, "测试里的 _core_module_count 结构变了"
    t = t.replace(old, new, 1)
    TEST.write_text(t, encoding="utf-8")
    print("  ✅ 测试的 core 模块数口径已改为「文件 + 包」")

    # ---------- 2) README 目录树 ----------
    p = R / "README.md"
    d = p.read_text(encoding="utf-8")
    d = d.replace("│   │   ├── orchestrator.py     编排器（1,974 行）",
                  "│   │   ├── orchestrator/       编排器包（%s 行 / 6 个 mixin）" % formatted)
    d = re.sub(r"orchestrator\.py\s+编排器（[\d,]+ 行）",
               "orchestrator/          编排器包（%s 行 / 6 个 mixin）" % formatted, d)
    p.write_text(d, encoding="utf-8")
    print("  ✅ README 目录树已改")

    # ---------- 3) 架构设计：补千分位 + 目录树 ----------
    p = R / "docs/架构设计.md"
    d = p.read_text(encoding="utf-8")
    d = re.sub(r"orchestrator 包 \(2075 行\)", "orchestrator 包 (%s 行)" % formatted, d)
    d = re.sub(r"orchestrator 包 2075 行", "orchestrator 包 %s 行" % formatted, d)
    d = re.sub(r"(?<![\d,])2075 行", "%s 行" % formatted, d)
    d = d.replace("orchestrator.py", "orchestrator/")
    p.write_text(d, encoding="utf-8")
    print("  ✅ 架构设计已改（含千分位与目录树）")

    # 重构计划里也提过 1,974
    p = R / "docs/重构计划.md"
    if p.exists():
        d = p.read_text(encoding="utf-8")
        d = re.sub(r"orchestrator(?:\.py)?[^\n]{0,12}1,974 行",
                   "orchestrator 包 %s 行（拆前单文件 1,974 行）" % formatted, d)
        p.write_text(d, encoding="utf-8")
        print("  ✅ 重构计划已同步")
    return 0


if __name__ == "__main__":
    sys.exit(main())
