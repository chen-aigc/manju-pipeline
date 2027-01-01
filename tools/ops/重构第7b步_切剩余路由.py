# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""第 7b 步：把剩余路由按业务域拆成 4 个模块。

分组（按 URL 前缀，边界清楚）：
    routers/assets.py    /api/assets  素材库
                         /api/manual  人工素材待认领
                         /api/pack    素材包导出/下载
    共 13 个

    routers/history.py   /api/trash     回收站
                         /api/rollback  回滚
                         /api/review    审核
                         /api/statecheck 状态体检
    共 15 个

    routers/memory.py    /api/memory    记忆库
    共 6 个

    routers/misc.py      其余：settings / backup / style / ratelimit /
                         gpu / resources / radio / 3d / batch / confirm /
                         stats / progress / estimate / maintain / export /
                         logs / health(fix)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.stdout.reconfigure(encoding="utf-8")

import 重构工具 as T  # noqa: E402

R = Path(r"D:\deepseek文件区\manju_refactor")
SERVER = R / "src/manju/web/server.py"
ROUTER_DIR = R / "src/manju/web/routers"

COMMON = '''from fastapi import (APIRouter, Body, File, HTTPException, Query, Request,
                     UploadFile)
from fastapi.responses import FileResponse, JSONResponse

from ... import config
from ...core.danger import danger
from ..helpers import chapter_video as _chapter_video
from ..helpers import fmt_ts as _fmt_ts
from ..helpers import name_quote  # noqa: F401
from ..helpers import read_json as _read_json
from ..paths import chapter_dir as _chapter_dir
from ..paths import proj_dir as _proj_dir
from ..paths import projects_dir, safe_rel
from ..state import manager
'''

GROUPS = {
    "assets": {
        "prefixes": ("/api/assets", "/api/manual", "/api/pack"),
        "title": "素材相关路由：素材库 / 人工素材待认领 / 素材包导出",
        "note": ("素材库读的是 chapter 目录下的 images/、videos/；\n"
                 "人工素材走「扫描 → 待认领 → 归位」三步，认不出进待确认队列。\n"
                 "剪映包导出把 40 镜按镜号归档成 5 个子目录 + 时间轴 + SRT。"),
    },
    "history": {
        "prefixes": ("/api/trash", "/api/rollback", "/api/review", "/api/statecheck"),
        "title": "历史与质量路由：回收站 / 回滚 / 审核 / 状态体检",
        "note": ("回收站是软删除（可还原/彻底删/按天清）；\n"
                 "回滚有六重前置校验，四种策略（阻断/等待/取消/强制）；\n"
                 "审核是人工过片子的队列；状态体检查 state.json 是否漂移。\n"
                 "这些逻辑都在 core 里，这里只搬 HTTP 层。"),
    },
    "memory": {
        "prefixes": ("/api/memory",),
        "title": "记忆库路由：读/写记忆、角色与道具增删",
        "note": ("记忆分文本/时序/视觉/校验四层，落盘在 memory.json；\n"
                 "这里的接口给界面做增删改，冲突检测在 core/memory 里。"),
    },
    "misc": {
        "prefixes": ("/api/settings", "/api/backup", "/api/style", "/api/ratelimit",
                     "/api/gpu", "/api/resources", "/api/radio", "/api/3d",
                     "/api/batch", "/api/confirm", "/api/stats", "/api/progress",
                     "/api/estimate", "/api/maintain", "/api/export", "/api/logs",
                     "/api/health"),
        "title": "杂项路由：设置 / 备份 / 风格 / 限流 / GPU / 资源 / 电台 / 3D / 批量 / 确认 / 统计 / 日志",
        "note": ("按前缀划分后剩下的都在这里：设置读写、备份、调色风格、\n"
                 "限流状态、GPU 监控、资源扫描清理、电台与 3D 扩展、\n"
                 "批量操作、危险操作确认令牌、全局统计、审计日志等。\n"
                 "它们是「外围能力」，业务耦合最浅，所以放最后拆。"),
    },
}

ORDER = ["assets", "history", "memory", "misc"]


def main():
    t = SERVER.read_text(encoding="utf-8")
    orig = len(t.split("\n"))
    report = []

    for name in ORDER:
        cfg = GROUPS[name]
        t, blocks = T.cut_routes(t, cfg["prefixes"])
        body = "\n\n".join(T.fix_rel_imports(T.to_router(b)) for b in blocks)
        body = body.replace("PROJECTS /", "projects_dir() /")
        body = body.replace("PROJECTS.", "projects_dir().")

        header = ('# -*- coding: utf-8 -*-\n'
                  '"""%s（第 7b 步，%d 个）。\n\n%s\n"""\n'
                  % (cfg["title"], len(blocks), cfg["note"]))
        header += COMMON + "\nrouter = APIRouter()\n\n"

        p = ROUTER_DIR / ("%s.py" % name)
        p.write_text(header + body + "\n", encoding="utf-8")
        report.append((name, len(blocks), len(p.read_text(encoding="utf-8").split("\n"))))
        print("  ✅ routers/%-9s %2d 路由 / %3d 行" % (name + ".py", len(blocks),
                                                    report[-1][2]))

        anchor = "app.include_router(projects_router)\n"
        if anchor in t:
            t = t.replace(anchor, anchor
                          + "\n# ---- 路由：%s\n" % cfg["title"].split("：")[0]
                          + "from .routers.%s import router as %s_router  # noqa: E402\n"
                            % (name, name)
                          + "app.include_router(%s_router)\n" % name, 1)

    SERVER.write_text(t, encoding="utf-8")
    print()
    print("  server.py: %d → %d 行" % (orig, len(t.split("\n"))))
    print("  剩余 @app 装饰器: %d" % t.count("@app."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
