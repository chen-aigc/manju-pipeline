# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""把 routers/*.py 里的 PROJECTS 常量引用改成 projects_dir() 动态调用。

背景：
    第 5 步发现「模块级 PROJECTS 常量 + 测试 monkeypatch config」不兼容，
    已把 paths.py 改成 projects_dir()。router 里还在 `from ..paths import PROJECTS`
    的绑定的是导入时的值，也要一起改。

做法：
    1. `from ..paths import PROJECTS` → `from ..paths import projects_dir`
    2. 代码里 `PROJECTS` → `projects_dir()`
    3. 但 `PROJECTS.resolve()` / `PROJECTS.iterdir()` 这类会变成
       `projects_dir().resolve()`，语义正确，无需特殊处理。
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(r"D:\deepseek文件区\manju_refactor\src\manju\web\routers")


def main():
    for p in sorted(BASE.glob("*.py")):
        t = p.read_text(encoding="utf-8")
        if "PROJECTS" not in t:
            continue
        orig = t

        # 1) 导入行
        t = t.replace("from ..paths import PROJECTS\n", "from ..paths import projects_dir\n")
        t = t.replace("from ..paths import PROJECTS,", "from ..paths import projects_dir,")
        t = t.replace("import PROJECTS\n", "import projects_dir\n")

        # 2) 使用处（避免改动 import 行里的名字本身）
        t = re.sub(r"(?<![\w.])PROJECTS(?!\s*import)(?![\w])", "projects_dir()", t)

        if t != orig:
            p.write_text(t, encoding="utf-8")
            n = len(re.findall(r"projects_dir\(\)", t))
            print("  ✅ %-14s 改为 projects_dir()（%d 处）" % (p.name, n))

    print()
    print("  复查是否还有裸 PROJECTS：")
    bad = 0
    for p in sorted(BASE.glob("*.py")):
        t = p.read_text(encoding="utf-8")
        hits = [l.strip() for l in t.split("\n")
                if re.search(r"(?<![\w.])PROJECTS(?![\w])", l)]
        if hits:
            bad += len(hits)
            print("    %s: %s" % (p.name, hits[:3]))
    if not bad:
        print("    ✅ 无残留")
    return 0


if __name__ == "__main__":
    sys.exit(main())
