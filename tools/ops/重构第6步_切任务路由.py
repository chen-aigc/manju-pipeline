# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""第 6 步：jobs 路由 → routers/jobs.py（10 个）。

为什么把 jobs 和 projects 拆成两步：
    jobs 组虽然涉及写操作（提交任务/取消/删除），但它的边界很干净 ——
    全部围绕 JobManager（已在 state.py，单例）。
    projects 组还要动 _chapter_video / _read_json / 导出等一堆 helper，
    混在一起做，出问题不好回滚。

搬迁范围：
    GET    /api/jobs                     任务列表
    POST   /api/jobs                     提交任务
    GET    /api/jobs/queue               队列
    GET    /api/jobs/{id}                详情
    DELETE /api/jobs/{id}                删除
    POST   /api/jobs/{id}/cancel         取消
    POST   /api/jobs/{id}/priority       调优先级
    POST   /api/jobs/concurrency         调并发
    GET    /api/jobs/{id}/progress       进度
    GET    /api/jobs/{id}/progress/summary 进度汇总
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.stdout.reconfigure(encoding="utf-8")

import 重构工具 as T  # noqa: E402

R = Path(r"D:\deepseek文件区\manju_refactor")
SERVER = R / "src/manju/web/server.py"
ROUTER = R / "src/manju/web/routers/jobs.py"


def main():
    t = SERVER.read_text(encoding="utf-8")
    orig = len(t.split("\n"))

    t, blocks = T.cut_routes(t, ("/api/jobs", "/api/jobs/"))
    print("  ✅ 切到 %d 个 jobs 路由" % len(blocks))

    body = "\n\n".join(T.fix_rel_imports(T.to_router(b)) for b in blocks)

    header = '''# -*- coding: utf-8 -*-
"""任务路由（第 6 步）：提交 / 查询 / 取消 / 优先级 / 并发 / 进度。

搬过来的 10 个：
    GET    /api/jobs                      任务列表
    POST   /api/jobs                      提交任务
    GET    /api/jobs/queue                队列
    GET    /api/jobs/{id}                 详情
    DELETE /api/jobs/{id}                 删除
    POST   /api/jobs/{id}/cancel          取消
    POST   /api/jobs/{id}/priority        调优先级
    POST   /api/jobs/concurrency          调并发
    GET    /api/jobs/{id}/progress        进度
    GET    /api/jobs/{id}/progress/summary 进度汇总

依赖：
    state.manager  —— 全局唯一的 JobManager（提交/查询/取消都走它）
    core.runtime   —— 运行中任务登记（进度用）

为什么这组能先拆：
    边界干净：全部围绕 JobManager，不碰 projects 目录的增删改。
    写接口仍需人工过一遍：提交任务会真的起线程，测试用 mock provider 跑得很快。
"""
from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import JSONResponse

from ..state import manager

router = APIRouter()

'''

    ROUTER.write_text(header + body + "\n", encoding="utf-8")
    print("  ✅ routers/jobs.py：%d 行"
          % len(ROUTER.read_text(encoding="utf-8").split("\n")))

    anchor = "app.include_router(versions_router)\n"
    t = t.replace(anchor,
                  anchor
                  + "\n# ---- 路由：任务\n"
                  + "from .routers.jobs import router as jobs_router  # noqa: E402\n"
                  + "app.include_router(jobs_router)\n",
                  1)

    SERVER.write_text(t, encoding="utf-8")
    print("  server.py: %d → %d 行" % (orig, len(t.split("\n"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
