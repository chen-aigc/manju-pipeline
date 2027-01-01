# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""重构进度核查：路由数 / 行数 / 是否还有重复定义。

为什么用脚本而不是一次性命令：
    每次拆完一个 router 都要核同一批指标，
    写成脚本后可以反复跑，避免手工 grep 漏项。
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(r"D:\deepseek文件区\manju_refactor\src\manju\web")


def main():
    server = (BASE / "server.py").read_text(encoding="utf-8")
    lines = len(server.split("\n"))

    print("  server.py: %d 行" % lines)
    print("  路由装饰器（@app.*）: %d" % len(re.findall(r"@app\.(get|post|put|delete|patch)", server)))
    print("  include_router 调用: %d" % server.count("include_router"))

    stale = {
        "def _safe_rel": len(re.findall(r"^def _safe_rel", server, re.M)),
        "THUMB_CACHE": server.count("THUMB_CACHE"),
        "_thumb_for": server.count("_thumb_for"),
    }
    for k, v in stale.items():
        print("  残留 %-16s %d" % (k, v))

    print()
    print("  routers/ 目录:")
    rdir = BASE / "routers"
    if rdir.exists():
        for p in sorted(rdir.glob("*.py")):
            t = p.read_text(encoding="utf-8")
            n_routes = len(re.findall(r"@router\.(get|post|put|delete|patch)", t))
            print("    %-18s %3d 行  %2d 个路由" % (p.name, len(t.split("\n")), n_routes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
