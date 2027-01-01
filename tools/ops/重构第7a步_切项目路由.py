# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""第 7a 步：projects 剩余 14 个路由 → routers/projects.py。

为什么 projects 单独一步：
    这 14 个里有 6 个是写操作（删除项目/集、重命名、重试、上传人工素材、审计），
    还依赖 _chapter_video / JsonStore / danger 等，比 jobs 复杂。
    单独一步出问题好回滚。

搬走：
    GET    /api/projects                     项目列表
    GET    /api/projects/{name}              项目详情
    GET    /api/projects/{name}/{chapter}    单集详情
    DELETE /api/projects/{name}              删项目
    DELETE /api/projects/{name}/{chapter}    删单集
    POST   /api/projects/{name}/rename       重命名
    POST   /api/projects/{name}/{chapter}/retry       重做出错项
    POST   /api/projects/{name}/{chapter}/upload      上传人工素材
    GET    /api/projects/{name}/{chapter}/logs        日志
    GET/POST/DELETE /api/projects/{name}/{chapter}/story  剧本读/继承/重置
    GET/POST /api/projects/{name}/{chapter}/audit     审计
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.stdout.reconfigure(encoding="utf-8")

import 重构工具 as T  # noqa: E402

R = Path(r"D:\deepseek文件区\manju_refactor")
SERVER = R / "src/manju/web/server.py"
ROUTER = R / "src/manju/web/routers/projects.py"

# 公共导入块（多导一些无害，统一 noqa，避免每步手工补）
COMMON = '''from fastapi import (APIRouter, Body, File, HTTPException, Query, Request,
                     UploadFile)
from fastapi.responses import FileResponse, JSONResponse

from ... import config
from ...core import integrity
from ..helpers import chapter_video as _chapter_video
from ..helpers import read_json as _read_json
from ..paths import chapter_dir as _chapter_dir
from ..paths import proj_dir as _proj_dir
from ..paths import projects_dir, safe_rel
from ..state import manager
'''


def main():
    t = SERVER.read_text(encoding="utf-8")
    orig = len(t.split("\n"))

    t, blocks = T.cut_routes(t, ("/api/projects",))
    print("  ✅ 切到 %d 个 projects 路由" % len(blocks))

    body = "\n\n".join(T.fix_rel_imports(T.to_router(b)) for b in blocks)
    # 把残留的 PROJECTS 常量改成动态函数
    body = body.replace("PROJECTS /", "projects_dir() /")
    body = body.replace("PROJECTS.", "projects_dir().")

    header = '''# -*- coding: utf-8 -*-
"""项目与单集路由（第 7a 步，14 个）。

搬过来的：
    列表 / 详情 / 单集详情
    删除项目 / 删除单集 / 重命名
    重做出错项 / 上传人工素材
    日志 / 剧本（读·继承·重置）/ 审计（跑·读）

读的是 projects/<项目名>/chapter_XXX/ 下的 state.json、cost.json、
script.json、logs/、manual_todo/ 等文件；写操作都走 danger 确认或
原子写（core/atomic.py），这里只搬 HTTP 层。

注意：删除类接口仍受「确认 token + 回收站」保护，逻辑在 core 里没动。
"""
'''
    header += COMMON + "\nrouter = APIRouter()\n\n"

    ROUTER.write_text(header + body + "\n", encoding="utf-8")
    print("  ✅ routers/projects.py：%d 行"
          % len(ROUTER.read_text(encoding="utf-8").split("\n")))

    anchor = "app.include_router(jobs_router)\n"
    t = t.replace(anchor,
                  anchor
                  + "\n# ---- 路由：项目与单集\n"
                  + "from .routers.projects import router as projects_router  # noqa: E402\n"
                  + "app.include_router(projects_router)\n",
                  1)

    SERVER.write_text(t, encoding="utf-8")
    print("  server.py: %d → %d 行" % (orig, len(t.split("\n"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
