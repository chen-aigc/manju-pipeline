# -*- coding: utf-8 -*-
"""修重构后 ruff 报的 120 个问题（8 个真错误 + 112 个可自动修）。

真错误（F821 undefined-name）：
    helpers.py   用了 _proj_dir  → 补 `from .paths import proj_dir as _proj_dir`
    assets.py    用了 PROJECTS   → 改 projects_dir()
    misc.py      用了 PROJECTS   → 改 projects_dir()
    state.py     用了 time       → 补 `import time`

可自动修（ruff --fix）：
    F401 未使用的导入（多导入的公共头）、F811 重复定义（函数内本地导入覆盖了顶部导入）
    —— 这些都是「一刀切导入多个名字」的副作用，ruff 能安全清理。
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju")
WEB = R / "src" / "manju" / "web"


def patch_helpers():
    p = WEB / "helpers.py"
    t = p.read_text(encoding="utf-8")
    if "from .paths import proj_dir as _proj_dir" not in t:
        t = t.replace("from .. import config",
                      "from .. import config\nfrom .paths import proj_dir as _proj_dir", 1)
        p.write_text(t, encoding="utf-8")
        print("  ✅ helpers.py 补 _proj_dir")


def patch_state():
    p = WEB / "state.py"
    t = p.read_text(encoding="utf-8")
    if not re.search(r"^import time", t, re.M):
        t = t.replace("from .jobs import JobManager",
                      "import time\n\nfrom .jobs import JobManager", 1)
        p.write_text(t, encoding="utf-8")
        print("  ✅ state.py 补 import time")


def patch_projects_refs():
    for name in ["assets.py", "misc.py"]:
        p = WEB / "routers" / name
        t = p.read_text(encoding="utf-8")
        n = len(re.findall(r"\bPROJECTS\b", t))
        t = re.sub(r"\bPROJECTS\b(?!\w)", "projects_dir()", t)
        if n:
            p.write_text(t, encoding="utf-8")
            print("  ✅ %s 修正 PROJECTS → projects_dir()（%d 处）" % (name, n))


def main():
    patch_helpers()
    patch_state()
    patch_projects_refs()
    print()
    print("  接下来用 ruff --fix 清理未使用导入/重复定义")
    return 0


if __name__ == "__main__":
    sys.exit(main())
