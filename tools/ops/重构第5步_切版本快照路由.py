# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""第 5 步（重做版）：版本/快照路由 → routers/versions.py，用 AST 精确定位。

上一版为什么失败：
    用正则找「函数结束位置」，而 _chapter_dir 后面跟的是注释 + 模块级常量，
    不是 def/@app/class，正则的 lookahead 匹配不到 → 整步中断（好在没写坏文件）。
    改用 ast 的 end_lineno 之后没有这个盲区。

本步搬走：
    12 个路由（/api/versions/* 与 /api/snapshots/*）
    _proj_dir / _chapter_dir          → web/paths.py（30+ 处共用，属路径函数）
    _cancel_all_running               → web/state.py（要 manager，属状态函数）
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.stdout.reconfigure(encoding="utf-8")

import 重构工具 as T  # noqa: E402

R = Path(r"D:\deepseek文件区\manju_refactor")
SERVER = R / "src/manju/web/server.py"
PATHS = R / "src/manju/web/paths.py"
STATE = R / "src/manju/web/state.py"
ROUTER = R / "src/manju/web/routers/versions.py"


def main():
    t = SERVER.read_text(encoding="utf-8")
    orig = len(t.split("\n"))

    # ---------- 1) 路径函数 → paths.py ----------
    t, f_proj = T.cut_function(t, "_proj_dir")
    t, f_chap = T.cut_function(t, "_chapter_dir")
    assert f_proj and f_chap, "路径函数没切到"
    paths_t = PATHS.read_text(encoding="utf-8").rstrip("\n")
    paths_t += (
        "\n\n# ---------------------------------------------------------------- 项目路径\n"
        "# 从 server.py 搬来（第 5 步）：30+ 个路由共用，放这里避免各 router 重复实现。\n"
        + f_proj.replace("def _proj_dir(", "def proj_dir(")
        + "\n\n"
        + f_chap.replace("def _chapter_dir(", "def chapter_dir(")
        + "\n\n# 兼容旧名字（server.py 与部分脚本还在用带下划线的）\n"
          "_proj_dir = proj_dir\n_chapter_dir = chapter_dir\n"
    )
    PATHS.write_text(paths_t, encoding="utf-8")
    print("  ✅ _proj_dir / _chapter_dir → web/paths.py")

    # ---------- 2) 取消任务函数 → state.py ----------
    t, f_cancel = T.cut_function(t, "_cancel_all_running")
    assert f_cancel, "_cancel_all_running 没切到"
    state_t = STATE.read_text(encoding="utf-8").rstrip("\n")
    state_t += "\n\n" + f_cancel.replace("def _cancel_all_running(",
                                         "def cancel_all_running(") + "\n"
    STATE.write_text(state_t, encoding="utf-8")
    print("  ✅ _cancel_all_running → web/state.py")

    # ---------- 3) 切路由 ----------
    t, blocks = T.cut_routes(t, ("/api/versions", "/api/snapshots"))
    print("  ✅ 切到 %d 个路由块" % len(blocks))

    body = "\n\n".join(T.fix_rel_imports(T.to_router(b)) for b in blocks)

    header = '''# -*- coding: utf-8 -*-
"""版本与快照路由（第 5 步，12 个路由）。

搬过来的：
    /api/versions/{name}/{chapter}                      版本总览
    /api/versions/{name}/{chapter}/script               剧本版本：读 / 归档
    /api/versions/{name}/{chapter}/script/{id}          读某个版本
    /api/versions/{name}/{chapter}/script/{a}/diff/{b}  两版对比
    /api/versions/{name}/{chapter}/script/{id}/rollback 回滚到某版
    /api/versions/{name}/{chapter}/shots/{shot_id}      镜头变体：列出 / 选中
    /api/snapshots/{name}                               项目快照：列 / 建
    /api/snapshots/{name}/{dir}/restore|delete          恢复 / 删除

依赖：
    core/versioning.py   VersionManager   剧本版本 + 镜头变体
    core/snapshots.py    ProjectSnapshots 整项目快照
    paths.proj_dir / chapter_dir          路径（从 server.py 搬来的）
    state.cancel_all_running              回滚/恢复前先停任务，避免边写边读

为什么不改逻辑：
    回滚有多重校验（版本 / 完整性 / 内容 / 运行态），那套在 core 里；
    这里只搬 HTTP 层。tests/test_versioning.py 11 个用例盯着版本部分。
"""
from fastapi import APIRouter, Body, HTTPException

from ...core.snapshots import ProjectSnapshots
from ...core.versioning import VersionManager
from ..paths import chapter_dir, proj_dir
from ..state import cancel_all_running

router = APIRouter()

'''

    ROUTER.write_text(header + body + "\n", encoding="utf-8")
    print("  ✅ routers/versions.py：%d 行"
          % len(ROUTER.read_text(encoding="utf-8").split("\n")))

    # ---------- 4) server.py 接入 ----------
    anchor = "from .deps import client_token as _client_token  # noqa: E402\n"
    add = ("from .paths import proj_dir as _proj_dir  # noqa: E402\n"
           "from .paths import chapter_dir as _chapter_dir  # noqa: E402\n"
           "from .state import cancel_all_running as _cancel_all_running  # noqa: E402\n")
    if "_proj_dir" not in t:
        t = t.replace(anchor, anchor + add, 1)

    anchor2 = "app.include_router(ledger_router)\n"
    t = t.replace(anchor2,
                  anchor2
                  + "\n# ---- 路由：版本与快照\n"
                  + "from .routers.versions import router as versions_router  # noqa: E402\n"
                  + "app.include_router(versions_router)\n",
                  1)

    SERVER.write_text(t, encoding="utf-8")
    print("  server.py: %d → %d 行" % (orig, len(t.split("\n"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
