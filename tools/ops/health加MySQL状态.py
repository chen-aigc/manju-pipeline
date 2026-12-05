# -*- coding: utf-8 -*-
"""把 MySQL 汇总镜像的状态挂到 /api/health 上。

为什么放 health：
    中心库连不上时，用户第一反应是看「服务健康吗」。
    让 /api/health 直接回 {"usage_mysql": {"enabled": true, "ok": true, "rows": N}}
    比让人去翻日志快得多；没开镜像时只回 enabled:false，界面不显示这块。
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\src\manju\web\routers\system.py")


def main():
    t = P.read_text(encoding="utf-8")
    if "_usage_mysql_status" in t:
        print("  已加过")
        return 0

    # 找 health() 的 return 块起点
    m = re.search(r"\n    return \{\n", t)
    if not m:
        raise SystemExit("找不到 health() 的 return")
    t = t[:m.end()] + '        "usage_mysql": _usage_mysql_status(),\n' + t[m.end():]

    helper = '''

def _usage_mysql_status():
    """MySQL 汇总镜像状态（没开镜像就只回 enabled: False）。"""
    try:
        from ...core import usage_db
        return usage_db.mysql_health()
    except Exception:  # noqa: BLE001
        return {"enabled": False}
'''
    t = t.rstrip() + "\n" + helper
    P.write_text(t, encoding="utf-8")
    print("  ✅ /api/health 加了 usage_mysql 字段")
    return 0


if __name__ == "__main__":
    sys.exit(main())
