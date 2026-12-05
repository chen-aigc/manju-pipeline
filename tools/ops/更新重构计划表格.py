# -*- coding: utf-8 -*-
"""把 docs/重构计划.md 表格里的行数/路由数按实际重新统计。"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju")
DOC = R / "docs" / "重构计划.md"


def main():
    rows = {}
    for p in sorted((R / "src/manju/web/routers").glob("*.py")):
        t = p.read_text(encoding="utf-8")
        rows[p.name] = (len(t.split("\n")), t.count("@router."))

    t = DOC.read_text(encoding="utf-8")

    def repl(m):
        name = m.group(1)
        if name in rows:
            n, r = rows[name]
            return "| `routers/%s` | %d | %d |" % (name, n, r)
        return m.group(0)

    t2 = re.sub(r"\| `routers/([a-z_]+\.py)` \| \d+ \| \d+ \|", repl, t)
    if t2 != t:
        DOC.write_text(t2, encoding="utf-8")
        print("  ✅ 表格已按实际更新")
    else:
        print("  表格无需更新")

    for fn, (n, r) in rows.items():
        print("    %-20s %4d 行 %2d 路由" % (fn, n, r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
