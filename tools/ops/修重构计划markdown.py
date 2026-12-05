# -*- coding: utf-8 -*-
"""修 docs/重构计划.md 的 markdown 结构（代码围栏 + 表格）。

问题（都是上一支脚本生成时留下的）：
    1. 代码围栏写成 ``src/manju/web/ （少一个反引号 + 没换行）→ 整段不渲染成代码块
    2. 目录树后面直接贴表格行，没有 ``` 收尾、没有表头 → 表格也不渲染
    3. 用例数还写着 617，实际 629（后来加了 12 个文档一致性用例）
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

DOC = Path(r"D:\deepseek文件区\manju\docs\重构计划.md")


def main():
    t = DOC.read_text(encoding="utf-8")
    orig = t

    # 1) 修围栏
    t = t.replace("``src/manju/web/", "```\nsrc/manju/web/", 1)

    # 2) 目录树结尾补收尾 + 表格独立
    marker = "| `routers/__init__.py` | 11 | 0 |"
    if "| 模块 | 行数 | 路由 |" not in t and marker in t:
        t = t.replace(
            marker,
            "```\n\n| 模块 | 行数 | 路由 |\n|---|---|---|\n" + marker,
            1,
        )
        # 表格最后一行后面的 ``` 去掉（原来那段围栏的收尾）
        t = re.sub(r"(\| `routers/versions\.py` \| \d+ \| \d+ \|)\n```", r"\1", t)

    # 3) 用例数
    t = t.replace("pytest tests/                     617 个用例",
                  "pytest tests/                     629 个用例")

    if t != orig:
        DOC.write_text(t, encoding="utf-8")
        print("  ✅ 已修复")
    else:
        print("  无需修改")

    print()
    for i, line in enumerate(t.split("\n")[:36], 1):
        print("  %3d %s" % (i, line[:95]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
