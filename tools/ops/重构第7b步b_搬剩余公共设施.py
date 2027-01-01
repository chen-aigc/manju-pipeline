# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""第 7b 步（续）：把剩余的公共函数/常量搬出 server.py，修好 router 引用。

为什么还有这么多残留：
    路由搬走之后，它们依赖的「非路由函数和常量」还留在 server.py：
        MEM_SECTIONS   记忆分区常量（memory 路由用）
        EDITABLE       设置白名单（misc/settings 用）
        _guess_kind    素材类型猜测（assets 用）
        _build_preview 危险操作预览（misc/confirm 用）
        _key_status    配置项状态（misc/settings 用）
        _current_user  取当前用户（多处）
    这些属于「公共设施」，统一搬：
        纯函数/常量 → web/helpers.py
        依赖 Request 的 → web/deps.py
    server.py 保留别名，避免外部脚本断。

搬完 server.py 只剩：app 创建、中间件、startup 备份、serve() 和最后一个 audit 路由。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.stdout.reconfigure(encoding="utf-8")

import 重构工具 as T  # noqa: E402

R = Path(r"D:\deepseek文件区\manju_refactor")
SERVER = R / "src/manju/web/server.py"
HELPERS = R / "src/manju/web/helpers.py"
DEPS = R / "src/manju/web/deps.py"
ROUTER_DIR = R / "src/manju/web/routers"


def grab_const(t: str, name: str) -> tuple[str, str]:
    """切走模块级常量（支持多行 tuple/list/dict）。"""
    lines = t.split("\n")
    start = next((i for i, l in enumerate(lines) if l.startswith(name + " =") or l.startswith(name + "=")), None)
    if start is None:
        raise SystemExit("找不到常量: %s" % name)
    # 往上吃掉紧邻注释
    while start > 0 and lines[start - 1].lstrip().startswith("#"):
        start -= 1
    # 往下找到括号配平结束
    depth = 0
    end = start
    for i in range(start, len(lines)):
        depth += lines[i].count("(") + lines[i].count("[") + lines[i].count("{")
        depth -= lines[i].count(")") + lines[i].count("]") + lines[i].count("}")
        if depth <= 0 and i >= start:
            end = i
            break
    const = "\n".join(lines[start:end + 1])
    return "\n".join(lines[:start] + lines[end + 1:]), const


def main():
    t = SERVER.read_text(encoding="utf-8")
    orig = len(t.split("\n"))

    # ---------- 1) 纯函数/常量 → helpers ----------
    moved = []
    t, c_sections = grab_const(t, "MEM_SECTIONS")
    t, c_editable = grab_const(t, "EDITABLE")
    moved += ["MEM_SECTIONS", "EDITABLE"]

    for fn in ["_guess_kind", "_key_status", "_build_preview"]:
        t2, f = T.cut_function(t, fn)
        if f:
            t = t2
            moved.append(fn)
            name_new = fn.lstrip("_")
            t_help = HELPERS.read_text(encoding="utf-8").rstrip("\n")
            t_help += "\n\n" + f.replace("def %s(" % fn, "def %s(" % name_new)
            t_help += "\n\n# 兼容旧名字\n%s = %s\n" % (fn, name_new)
            HELPERS.write_text(t_help, encoding="utf-8")

    # ---------- 2) 常量也进 helpers ----------
    t_help = HELPERS.read_text(encoding="utf-8").rstrip("\n")
    t_help += "\n\n# ---------------------------------------------------------------- 常量\n" + c_sections + "\n\n" + c_editable + "\n"
    HELPERS.write_text(t_help, encoding="utf-8")
    print("  ✅ 搬进 helpers.py: %s" % moved)

    # ---------- 3) _current_user → deps ----------
    t2, f_cur = T.cut_function(t, "_current_user")
    if f_cur:
        t = t2
        # deps.py 里是 client_token，追加 current_user
        d = DEPS.read_text(encoding="utf-8").rstrip("\n")
        d += "\n\n" + f_cur.replace("def _current_user(", "def current_user(")
        d += "\n\n# 兼容旧名字\n_current_user = current_user\n"
        DEPS.write_text(d, encoding="utf-8")
        print("  ✅ _current_user → web/deps.py")

    # ---------- 4) server.py 补别名导入 ----------
    anchor = "from .state import cancel_all_running as _cancel_all_running  # noqa: E402\n"
    add = ("from .deps import current_user as _current_user  # noqa: E402\n"
           "from .helpers import EDITABLE  # noqa: E402,F401\n"
           "from .helpers import MEM_SECTIONS  # noqa: E402,F401\n"
           "from .helpers import build_preview as _build_preview  # noqa: E402\n"
           "from .helpers import guess_kind as _guess_kind  # noqa: E402\n"
           "from .helpers import key_status as _key_status  # noqa: E402\n")
    if "from .helpers import build_preview" not in t:
        t = t.replace(anchor, anchor + add, 1)
    SERVER.write_text(t, encoding="utf-8")
    print("  server.py: %d → %d 行" % (orig, len(t.split("\n"))))

    # ---------- 5) 修 router 里的名字 ----------
    fixes = {
        "assets.py": [("PROJECTS /", "projects_dir() /"), ("PROJECTS.", "projects_dir().")],
        "misc.py": [("PROJECTS /", "projects_dir() /"), ("PROJECTS.", "projects_dir().")],
    }
    for fname, pairs in fixes.items():
        p = ROUTER_DIR / fname
        if not p.exists():
            continue
        s = p.read_text(encoding="utf-8")
        for a, b in pairs:
            s = s.replace(a, b)
        p.write_text(s, encoding="utf-8")

    # 统一补 Path / helpers 导入
    imports = {
        "assets.py": ["from pathlib import Path",
                      "from ..helpers import guess_kind as _guess_kind"],
        "memory.py": ["from ..helpers import MEM_SECTIONS"],
        "misc.py": ["from pathlib import Path",
                    "from ..helpers import EDITABLE",
                    "from ..helpers import build_preview as _build_preview",
                    "from ..helpers import key_status as _key_status",
                    "from .deps import current_user as _current_user"],
    }
    for fname, lines in imports.items():
        p = ROUTER_DIR / fname
        if not p.exists():
            continue
        s = p.read_text(encoding="utf-8")
        anchor = "from ..paths import projects_dir, safe_rel\n"
        add = "".join(l + "\n" for l in lines if l not in s)
        if add:
            s = s.replace(anchor, anchor + add, 1)
        p.write_text(s, encoding="utf-8")
        print("  ✅ %s 补导入" % fname)
    return 0


if __name__ == "__main__":
    sys.exit(main())
