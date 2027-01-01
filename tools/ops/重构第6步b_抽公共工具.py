# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""第 6 步（续）：把 _chapter_video / _read_json 抽到 web/helpers.py。

为什么现在才抽：
    jobs 路由要用到这两个函数，但它们属于「纯工具」，
    在 server.py 里被 5 处和 21 处引用，不该跟着某个 router 走。
    抽到 web/helpers.py 之后，server.py 与 routers 都 import 同一份，
    行为不变（保留 server 里的同名别名，外部脚本不断）。

搬走：
    _CHAPTER_VIDEO_CANDIDATES  （成片候选名单常量）
    _chapter_video(d, name, num) → helpers.chapter_video
    _read_json(path, default)    → helpers.read_json
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.stdout.reconfigure(encoding="utf-8")

import 重构工具 as T  # noqa: E402

R = Path(r"D:\deepseek文件区\manju_refactor")
SERVER = R / "src/manju/web/server.py"
HELPERS = R / "src/manju/web/helpers.py"
JOBS = R / "src/manju/web/routers/jobs.py"


def main():
    t = SERVER.read_text(encoding="utf-8")
    orig = len(t.split("\n"))

    # 1) 切 _read_json 与 _chapter_video
    t, f_read = T.cut_function(t, "_read_json")
    t, f_video = T.cut_function(t, "_chapter_video")
    assert f_read and f_video, "工具函数没切到"

    # 2) 切候选名单常量（赋值语句，用行匹配）
    lines = t.split("\n")
    start = next(i for i, l in enumerate(lines) if l.startswith("_CHAPTER_VIDEO_CANDIDATES"))
    # 往上吃掉上面紧邻的注释块
    while start > 0 and lines[start - 1].lstrip().startswith("#"):
        start -= 1
    end = next(i for i in range(start, len(lines)) if lines[i].rstrip().endswith(")"))
    cand = "\n".join(lines[start:end + 1])
    t = "\n".join(lines[:start] + lines[end + 1:])
    print("  ✅ 切出成片候选常量（%d 行）" % len(cand.split("\n")))

    HELPERS.write_text(
        '''# -*- coding: utf-8 -*-
"""路由共用的小工具（无状态）。

为什么单独一层：
    jobs 路由要用「找成片」「读 JSON」，但这些在 server.py 里
    被 20+ 处引用，属于公共设施，不该挂在某个 router 下。
    放这里之后 server.py 和 routers 引用同一份实现，行为不变。

放什么：
    · 纯函数：给输入算输出，不读写全局状态
不放什么：
    · 需要 manager / 路径单例的东西（那些在 state.py / paths.py）
"""
import json
from pathlib import Path


''' + cand + "\n\n" + f_read.replace("def _read_json(", "def read_json(")
        + "\n\n" + f_video.replace("def _chapter_video(", "def chapter_video(")
        + "\n\n# 兼容旧名字\n_read_json = read_json\n_chapter_video = chapter_video\n",
        encoding="utf-8")
    print("  ✅ web/helpers.py：%d 行"
          % len(HELPERS.read_text(encoding="utf-8").split("\n")))

    # 3) server.py 接入别名
    anchor = "from .state import cancel_all_running as _cancel_all_running  # noqa: E402\n"
    add = ("from .helpers import chapter_video as _chapter_video  # noqa: E402\n"
           "from .helpers import read_json as _read_json  # noqa: E402\n")
    t = t.replace(anchor, anchor + add, 1)
    SERVER.write_text(t, encoding="utf-8")
    print("  server.py: %d → %d 行" % (orig, len(t.split("\n"))))

    # 4) jobs.py 补导入 / 改 PROJECTS
    jt = JOBS.read_text(encoding="utf-8")
    jt = jt.replace("from ..state import manager",
                    "from ... import config\n"
                    "from ..helpers import chapter_video as _chapter_video\n"
                    "from ..helpers import read_json as _read_json\n"
                    "from ..paths import projects_dir\n"
                    "from ..state import manager", 1)
    jt = jt.replace("PROJECTS /", "projects_dir() /")
    JOBS.write_text(jt, encoding="utf-8")
    print("  ✅ jobs.py 已补导入、PROJECTS → projects_dir()")
    return 0


if __name__ == "__main__":
    sys.exit(main())
