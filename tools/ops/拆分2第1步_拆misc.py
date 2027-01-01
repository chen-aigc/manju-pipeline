# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""拆分第 1 步：misc.py（978 行 / 35 路由）→ 3 个模块。

为什么先拆它：
    misc.py 是重构后剩下的「杂物抽屉」：17 个 URL 前缀混在一个文件里，
    其中没有任何共享状态，全是 HTTP 层转发。风险最低、收益立刻可见。

分组逻辑（按「谁会改它」而不是按字母）：
    system_ops.py  设置 / 备份 / 风格 / 限流 / 统计 / 日志 / 维护 / 导出
                   —— 运维和配置类，出事时查这里
    extensions.py  3D / 电台 / 资源 / GPU
                   —— 外围扩展能力，依赖外部程序（blender/ffmpeg/显卡）
    workflow.py    批量 / 确认 / 进度 / 成本预估 / 健康修复
                   —— 跑任务时的辅助流程，和任务状态强相关
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.stdout.reconfigure(encoding="utf-8")

import 拆分工具2 as T  # noqa: E402

R = Path(r"D:\deepseek文件区\manju_split2")
SRC = R / "src/manju/web/routers"

GROUPS = {
    "system_ops": ("/api/settings", "/api/backup", "/api/style", "/api/ratelimit",
                   "/api/stats", "/api/logs", "/api/maintain", "/api/export"),
    "extensions": ("/api/3d", "/api/radio", "/api/resources", "/api/gpu"),
    "workflow": ("/api/batch", "/api/confirm", "/api/progress", "/api/estimate",
                 "/api/health"),
}

TITLES = {
    "system_ops": (
        "系统运维路由：设置 / 备份 / 风格 / 限流 / 统计 / 日志 / 维护 / 导出",
        "这些接口「出事时才看」：改配置、翻日志、看限流、做备份。\n"
        "共同点是都只读 config 或写配置文件，不碰项目数据。"),
    "extensions": (
        "扩展能力路由：3D 渲染 / 电台 / 资源扫描 / GPU 监控",
        "这一组依赖外部程序或硬件（blender、ffmpeg、显卡），\n"
        "装没装、能不能用都通过 probe 判断；不可用时返回 available=false 而不是报错。"),
    "workflow": (
        "任务辅助流程路由：批量操作 / 危险操作确认 / 进度 / 成本预估 / 健康修复",
        "这些是「跑任务时的辅助动作」：批量预览与执行、二次确认令牌、\n"
        "进度聚合、提交前估成本、修复健康检查发现的小问题。"),
}

HEAD = '''# -*- coding: utf-8 -*-
"""{title}（拆分自 misc.py，2026-12-06）。

{note}
"""
from fastapi import APIRouter, Body, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse

from ... import config
from ...core.danger import danger
from ..helpers import build_preview as _build_preview
from ..helpers import chapter_video as _chapter_video
from ..helpers import fmt_ts as _fmt_ts
from ..helpers import key_status as _key_status
from ..helpers import read_json as _read_json
from ..paths import chapter_dir as _chapter_dir
from ..paths import proj_dir as _proj_dir
from ..paths import projects_dir, safe_rel
from ..state import manager

router = APIRouter()

'''


def main():
    src = SRC / "misc.py"
    t = src.read_text(encoding="utf-8")
    orig_lines = len(t.split("\n"))

    rest, blocks = T.split_routes(t, GROUPS)
    print("  分到路由:")
    for mod, codes in blocks.items():
        print("     %-12s %2d 个" % (mod, len(codes)))

    for mod, codes in blocks.items():
        title, note = TITLES[mod]
        body = "\n\n".join(T.fix_rel_imports(c) for c in codes)
        p = SRC / ("%s.py" % mod)
        p.write_text(HEAD.format(title=title, note=note) + body + "\n", encoding="utf-8")
        print("  ✅ %-16s %3d 行" % (p.name, len(p.read_text(encoding="utf-8").split("\n"))))

    # misc.py 里剩下的东西（非目标前缀的路由 + 辅助函数）保留
    remaining_routes = T.collect_routes(rest)
    print()
    print("  misc.py 剩余路由: %d 个 %s"
          % (len(remaining_routes), [r[0] for r in remaining_routes][:6]))
    src.write_text(rest, encoding="utf-8")
    print("  misc.py: %d → %d 行" % (orig_lines, len(rest.split("\n"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
