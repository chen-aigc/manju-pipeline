# -*- coding: utf-8 -*-
"""把架构设计里「分组」表的端点数改成实测值（原来那组数字是拆前估的，合计只有 99）。

做法：
    以 openapi 的 paths 为准，按前缀归到业务域，数一遍写回表格。
    （拆前写的是「项目 12 / 任务 14 / 素材 18 …」，合计 99，与 139 对不上。）
"""
import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju")
sys.path.insert(0, str(R / "src"))

GROUPS = [
    ("项目与单集", ("/api/projects",), "`/api/projects/*`"),
    ("任务与进度", ("/api/jobs", "/api/progress"), "`/api/jobs/*`、`/api/progress`"),
    ("素材与人工", ("/api/assets", "/api/manual", "/api/pack"), "`/api/assets/*`、`/api/manual/*`"),
    ("版本与快照", ("/api/versions", "/api/snapshots"), "`/api/versions/*`、`/api/snapshots/*`"),
    ("回滚与回收站", ("/api/rollback", "/api/trash"), "`/api/rollback/*`、`/api/trash/*`"),
    ("审核与体检", ("/api/review", "/api/statecheck", "/api/audit"), "`/api/review/*`、`/api/statecheck/*`"),
    ("安全", ("/api/auth", "/api/users"), "`/api/auth/*`、`/api/users/*`"),
    ("账本与告警", ("/api/spend", "/api/usage", "/api/alerts"), "`/api/spend`、`/api/usage/*`、`/api/alerts/*`"),
    ("扩展（3D/电台/批量/确认）",
     ("/api/3d", "/api/radio", "/api/batch", "/api/confirm"), "`/api/3d/*`、`/api/radio/*`"),
    ("系统", ("/api/health", "/api/settings", "/api/backup", "/api/stats"), "`/api/health`、`/api/settings`"),
]


def main():
    from manju.web.server import app  # noqa: WPS433

    paths = app.openapi()["paths"]
    total = sum(len(v) for v in paths.values())

    # 分域统计（按操作数）
    rows = []
    covered = set()
    for name, prefixes, rep in GROUPS:
        n = 0
        for p, ops in paths.items():
            if any(p.startswith(pre) for pre in prefixes):
                n += len(ops)
                covered.add(p)
        rows.append((name, n, rep))

    rest = sum(len(ops) for p, ops in paths.items() if p not in covered)
    if rest:
        rows.append(("其他", rest, "`/api/style`、`/api/export`、`/media` 等"))

    table = "\n".join("| %s | %d | %s |" % r for r in rows)
    print("  各域操作数合计: %d（总 %d）" % (sum(r[1] for r in rows), total))

    doc = R / "docs" / "架构设计.md"
    t = doc.read_text(encoding="utf-8")

    old_block = re.search(
        r"\*\*分组：\*\*\n\n\| 组 \| 端点数 \| 代表 \|\n\|---\|---|---\|\n(?:\|.*\n)+",
        t)
    if not old_block:
        print("  ⚠️ 没找到旧分组表")
        return 0

    new_block = ("**按业务域分组（数自 openapi，合计 %d 个操作）：**\n\n"
                 "| 组 | 端点数 | 代表 |\n|---|---|---|\n%s\n" % (total, table))
    t = t[:old_block.start()] + new_block + t[old_block.end():]
    doc.write_text(t, encoding="utf-8")
    print("  ✅ 架构设计.md 分组表已按实测更新")
    for r in rows:
        print("    %-24s %3d  %s" % (r[0], r[1], r[2]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
