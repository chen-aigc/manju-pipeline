# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""按磁盘实际情况同步「目录结构 / 模块数 / 行数」类文档数字。

为什么需要这个：
    拆文件会同时改动三处文档数字（架构设计的模块表、开发规范的模块数、
    README 的目录树），手改必漏。文档一致性测试会立刻报红，但报红之后
    还得自己找是哪几处 —— 这个脚本把「现算 + 回写」一次做完。

同步内容：
    · docs/开发规范.md    「现有 N 个 routers 模块」
    · docs/架构设计.md    routers 模块表（模块 / 行数 / 路由数）
    · docs/重构计划.md    同上（历史计划里的表也保留准确）
    · README.md           目录树里的 routers 模块数、server.py 行数
    · 各文档里的 server.py 行数
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju_split2")
WEB = R / "src/manju/web"
ROUTERS = WEB / "routers"


def stats():
    modules = []
    total_routes = 0
    for p in sorted(ROUTERS.glob("*.py")):
        if p.name == "__init__.py":
            continue
        t = p.read_text(encoding="utf-8")
        n_routes = t.count("@router.")
        total_routes += n_routes
        modules.append((p.stem, len(t.split("\n")), n_routes))
    server_lines = len((WEB / "server.py").read_text(encoding="utf-8").split("\n"))
    return modules, server_lines, total_routes


def table(modules) -> str:
    rows = ["| 模块 | 行数 | 路由 |", "|---|---|---|"]
    for name, lines, routes in modules:
        rows.append("| `routers/%s.py` | %d | %d |" % (name, lines, routes))
    return "\n".join(rows)


def replace_table(t: str, modules) -> str:
    """把文档里已有的 routers 模块表整段替换（保留表头前的文字）。"""
    m = re.search(
        r"\| 模块 \| 行数 \| 路由 \|\n\|---\|---\|---\|\n(?:\| `routers/[^\n]*\n)+",
        t)
    if m:
        return t[:m.start()] + table(modules) + "\n" + t[m.end():]
    return t


def main():
    modules, server_lines, total_routes = stats()
    print("  routers: %d 个模块 / %d 个路由 / server.py %d 行"
          % (len(modules), total_routes, server_lines))
    for name, lines, routes in modules:
        print("     %-14s %4d 行  %2d 路由" % (name, lines, routes))

    changed = []

    # 开发规范：现有 N 个
    p = R / "docs/开发规范.md"
    if p.exists():
        t = p.read_text(encoding="utf-8")
        t2 = re.sub(r"现有\s*\d+\s*个", "现有 %d 个" % len(modules), t)
        if t2 != t:
            p.write_text(t2, encoding="utf-8")
            changed.append("开发规范.md 模块数")

    # 架构设计 / 重构计划：模块表 + server 行数
    for rel in ("docs/架构设计.md", "docs/重构计划.md"):
        p = R / rel
        if not p.exists():
            continue
        t = p.read_text(encoding="utf-8")
        before = t
        t = replace_table(t, modules)
        t = re.sub(r"server\.py[（(]\s*\d[\d,]*\s*行", "server.py（%d 行" % server_lines, t)
        t = re.sub(r"web/server\.py \(\d[\d,]* 行\)", "web/server.py (%d 行)" % server_lines, t)
        t = re.sub(r"├── server\.py\s+\d+ 行", "├── server.py       %d 行" % server_lines, t)
        if t != before:
            p.write_text(t, encoding="utf-8")
            changed.append(rel)

    # README：目录树里的数量 + server 行数
    p = R / "README.md"
    if p.exists():
        t = p.read_text(encoding="utf-8")
        before = t
        t = re.sub(r"routers/\s+\d+\s+个?模块", "routers/ %d 个模块" % len(modules), t)
        t = re.sub(r"routers/\s+\d+\s+文件", "routers/ %d 文件" % len(modules), t)
        t = re.sub(r"server\.py\s+\d+\s+行", "server.py %d 行" % server_lines, t)
        t = re.sub(r"routers/ 12 文件", "routers/ %d 文件" % len(modules), t)
        if t != before:
            p.write_text(t, encoding="utf-8")
            changed.append("README.md")

    # AGENTS.md 里的用例数/模块数不涉及 routers，跳过
    print()
    if changed:
        print("  已更新: %s" % ", ".join(changed))
    else:
        print("  文档已是最新")
    return 0


if __name__ == "__main__":
    sys.exit(main())
