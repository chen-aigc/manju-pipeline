# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""第 7a 步（续）：把 _fmt_ts / name_quote 也抽到 web/helpers.py。

为什么：
    projects 路由用到这两个纯函数（时间格式化、URL 编码），
    它们和 _read_json / _chapter_video 一样是「公共小工具」，
    统一放 helpers.py，server.py 保留别名。

顺带修 projects.py 里的两处：
    · PROJECTS → projects_dir()
    · Path  → 补 from pathlib import Path
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.stdout.reconfigure(encoding="utf-8")

import 重构工具 as T  # noqa: E402

R = Path(r"D:\deepseek文件区\manju_refactor")
SERVER = R / "src/manju/web/server.py"
HELPERS = R / "src/manju/web/helpers.py"
PROJ = R / "src/manju/web/routers/projects.py"


def main():
    t = SERVER.read_text(encoding="utf-8")
    orig = len(t.split("\n"))

    # 1) 切两个纯函数
    t, f_ts = T.cut_function(t, "_fmt_ts")
    t, f_q = T.cut_function(t, "name_quote")
    assert f_ts and f_q, "没切到 _fmt_ts / name_quote"

    ht = HELPERS.read_text(encoding="utf-8").rstrip("\n")
    ht += ("\n\n" + f_ts.replace("def _fmt_ts(", "def fmt_ts(")
           + "\n\n" + f_q.replace("def name_quote(", "def name_quote(")
           + "\n\n# 兼容旧名字\n_fmt_ts = fmt_ts\n")
    HELPERS.write_text(ht, encoding="utf-8")
    print("  ✅ _fmt_ts / name_quote → web/helpers.py")

    # 2) server.py 别名
    anchor = "from .helpers import read_json as _read_json  # noqa: E402\n"
    add = ("from .helpers import fmt_ts as _fmt_ts  # noqa: E402\n"
           "from .helpers import name_quote  # noqa: E402,F401\n")
    if "from .helpers import fmt_ts" not in t:
        t = t.replace(anchor, anchor + add, 1)
    SERVER.write_text(t, encoding="utf-8")
    print("  server.py: %d → %d 行" % (orig, len(t.split("\n"))))

    # 3) projects.py 修名字
    pt = PROJ.read_text(encoding="utf-8")
    pt = pt.replace("relative_to(PROJECTS)", "relative_to(projects_dir())")
    if "from pathlib import Path" not in pt:
        pt = pt.replace("import json", "import json\nfrom pathlib import Path", 1)
    # _fmt_ts / name_quote 通过 helpers 导入
    if "from ..helpers import fmt_ts" not in pt:
        pt = pt.replace("from ..helpers import read_json as _read_json",
                        "from ..helpers import fmt_ts as _fmt_ts\n"
                        "from ..helpers import name_quote\n"
                        "from ..helpers import read_json as _read_json", 1)
    PROJ.write_text(pt, encoding="utf-8")
    print("  ✅ projects.py 已修：PROJECTS→projects_dir()，补 Path / _fmt_ts / name_quote")
    return 0


if __name__ == "__main__":
    sys.exit(main())
