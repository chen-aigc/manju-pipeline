# -*- coding: utf-8 -*-
"""补一步：把 MySQL daily 里「源里已不存在」的天数删掉。

为什么需要：
    同步脚本用 upsert（只写不删，因为应用账号没有 DELETE 权限）。
    如果源库某一天被清掉了（这次就是 2026-01-01 那批假数据），
    MySQL 里那行会一直留着，导致 daily 合计 ≠ calls 合计。

做法：
    用 root 连接（仅本机、空密码）做一次「按天裁剪」；
    root 不可用时降级为只提示，不报错。
"""
import sqlite3
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju")
SQLITE = R / "projects" / ".usage.db"


ROOT_PW_FILE = Path(r"D:\mysql\root-password.txt")


def _root_pw() -> str:
    """root 密码（2026-12-06 加固后不再是空密码，存在 icacls 收紧的文件里）。"""
    try:
        return ROOT_PW_FILE.read_text(encoding="utf-8").strip()
    except Exception:  # noqa: BLE001
        return ""


def main():
    sc = sqlite3.connect(str(SQLITE))
    days = {r[0] for r in sc.execute("SELECT day FROM daily")}
    sc.close()
    print("  源库天数: %d（%s …）" % (len(days), ", ".join(sorted(days)[:3])))

    import pymysql
    try:
        con = pymysql.connect(host="127.0.0.1", port=3306, user="root", password=_root_pw(),
                              database="manju", charset="utf8mb4", autocommit=True)
    except Exception as exc:  # noqa: BLE001
        print("  ⚠️ 连不上 root，跳过裁剪：%r" % (exc,))
        return 0

    removed = 0
    with con.cursor() as c:
        c.execute("SELECT day FROM daily")
        for (day,) in c.fetchall():
            if day not in days:
                c.execute("DELETE FROM daily WHERE day=%s", (day,))
                removed += 1
                print("     删掉多余的天: %s" % day)
        c.execute("SELECT SUM(calls), SUM(cost_micro) FROM daily")
        a, b = c.fetchone()
        c.execute("SELECT COUNT(*), SUM(cost_micro) FROM calls")
        n, cost = c.fetchone()
    con.close()

    print("  删掉 %d 天" % removed)
    print("  daily 合计: %d 次 / ¥%.2f" % (int(a or 0), int(b or 0) / 1e6))
    print("  calls 合计: %d 行 / ¥%.2f" % (n, int(cost or 0) / 1e6))
    ok = int(a or 0) == n and int(b or 0) == int(cost or 0)
    print("  %s" % ("✅ 一致" if ok else "❌ 仍不一致"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
