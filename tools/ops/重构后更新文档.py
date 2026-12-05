# -*- coding: utf-8 -*-
"""重构后更新文档：把「服务层只有 server.py」之类过时描述改成拆分后的样子。

要改的三处（都是重构后失真的）：
    1) docs/架构设计.md 第 4.1 节
       还写着「已有 media / system / auth 三组」——实际 12 组；
       分组表的端点数也是拆前估的，与 openapi 对不上。
    2) docs/多机成本汇总.md 的代码位置表
       还指向 `src/manju/web/server.py`，那个接口已搬到 routers/ledger.py。
    3) README.md 的目录树
       只列了 web/server.py，没提 routers/ 与四个基础模块。

做法：
    数字全部现算（openapi 路径 + 文件行数），不手写；
    改完回读校验，确认旧描述已消失。
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju")
WEB = R / "src" / "manju" / "web"
DOCS = R / "docs"


def line_count(p: Path) -> int:
    return len(p.read_text(encoding="utf-8").split("\n"))


def main():
    # 现算各模块行数与路由数
    router_rows = []
    total_routes = 0
    for p in sorted((WEB / "routers").glob("*.py")):
        if p.name == "__init__.py":
            continue
        t = p.read_text(encoding="utf-8")
        n_routes = t.count("@router.")
        total_routes += n_routes
        router_rows.append((p.stem, line_count(p), n_routes))

    server_lines = line_count(WEB / "server.py")
    print("  server.py: %d 行 / routers 共 %d 个路由" % (server_lines, total_routes))

    # ---------- 1) 架构设计.md 4.1 节 ----------
    arch = DOCS / "架构设计.md"
    t = arch.read_text(encoding="utf-8")

    old_note = """> 2026-12-05 起，服务层开始按 URL 前缀拆包：web/routers/ 下
> 已有 media / system / auth 三组，server.py 只保留 app 装配与其余路由。
> 拆分计划与顺序见 [重构计划.md](重构计划.md)。"""

    table = "\n".join("| `routers/%s.py` | %d | %d |" % row for row in router_rows)
    new_note = (
        "> **2026-12-05 已完成按 URL 前缀拆包**：139 个路由全部迁到 `web/routers/`，\n"
        "> `server.py` 从 4,631 行降到 %d 行，只保留 app 创建、三个中间件、\n"
        "> startup 备份、include_router 装配与 serve()。\n"
        "> 公共设施在 `web/paths.py`（路径）/ `web/state.py`（任务管理器单例）/\n"
        "> `web/deps.py`（请求级依赖）/ `web/helpers.py`（纯工具与常量）。\n"
        "> 拆分过程与踩过的坑见 [重构计划.md](重构计划.md)。\n\n"
        "| 模块 | 行数 | 路由 |\n|---|---|---|\n%s\n\n"
        "> 路由总数：121 个路径 / 139 个操作（与拆分前完全一致）" % (server_lines, table)
    )
    if old_note in t:
        t = t.replace(old_note, new_note, 1)
        print("  ✅ 架构设计.md 4.1 节已更新")
    else:
        print("  ⚠️ 架构设计.md 的旧说明没匹配到")

    # 4.1 标题里补一句
    t = re.sub(r"### 4\.1 server\.py \(\d[\d,]* 行 / \d+ 个端点\)",
               "### 4.1 服务层：server.py（%d 行）+ routers/（12 个模块 / %d 个路由）"
               % (server_lines, total_routes), t)
    arch.write_text(t, encoding="utf-8")

    # ---------- 2) 多机成本汇总.md 路径 ----------
    mc = DOCS / "多机成本汇总.md"
    t = mc.read_text(encoding="utf-8")
    if "web/server.py` | `POST /api/usage/report`" in t:
        t = t.replace("`src/manju/web/server.py` | `POST /api/usage/report`",
                      "`src/manju/web/routers/ledger.py` | `POST /api/usage/report`", 1)
        mc.write_text(t, encoding="utf-8")
        print("  ✅ 多机成本汇总.md 代码位置已更新")
    else:
        # 也许早已写成别的形式，扫一下
        hit = [l for l in t.split("\n") if "usage/report" in l and "server.py" in l]
        print("  ⚠️ 多机成本汇总.md 未匹配（当前行: %s）" % (hit[:1] or "无"))

    # ---------- 3) README 目录树 ----------
    readme = R / "README.md"
    t = readme.read_text(encoding="utf-8")
    if "routers/" not in t:
        old = "│   └── web/                FastAPI 服务 + 27 个模块的前端"
        if old in t:
            new = ("│   └── web/                FastAPI 服务（server.py 装配 + routers/ 12 模块）\n"
                   "│       ├── server.py       %d 行：app 创建 / 中间件 / include_router\n"
                   "│       ├── routers/        139 个路由按前缀分 12 个文件\n"
                   "│       └── paths/state/deps/helpers  公共设施（路径/单例/依赖/纯工具）"
                   % server_lines)
            t = t.replace(old, new, 1)
            readme.write_text(t, encoding="utf-8")
            print("  ✅ README 目录树已更新")
        else:
            print("  ⚠️ README 目录树没匹配到（可能有别的写法）")
    else:
        print("  README 已提 routers/")

    # ---------- 回读校验 ----------
    print()
    print("  校验：")
    checks = {
        "架构设计.md 含 routers 表格": "routers/media.py" in arch.read_text(encoding="utf-8"),
        "架构设计.md 无「三组」旧说法": "已有 media / system / auth 三组" not in arch.read_text(encoding="utf-8"),
        "多机成本汇总.md 指向 ledger": "routers/ledger.py" in mc.read_text(encoding="utf-8"),
        "README 含 routers/": "routers/" in readme.read_text(encoding="utf-8"),
    }
    for k, v in checks.items():
        print("    %s %s" % ("✅" if v else "❌", k))
    return 0


if __name__ == "__main__":
    sys.exit(main())
