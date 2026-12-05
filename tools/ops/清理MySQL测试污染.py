# -*- coding: utf-8 -*-
"""清理 MySQL 里被测试污染的行（跑 pytest 时 .env 的 USAGE_MYSQL=1 生效了）。

为什么会被污染：
    config 会读 .env，本机 .env 里写了 USAGE_MYSQL=1。
    pytest 的 conftest 只把「数据目录」指到临时目录，
    但 MySQL 镜像走的是真实库 → 测试造的账全进了 manju.calls。
    （这也正好证明镜像链路是通的，只是数据是假的。）

怎么清（比按 id 猜更稳）：
    以 SQLite 的 850 条真账为准，把 (ts, project, stage, cost_micro) 做成集合，
    MySQL 里凡是不在这个集合里的行都删掉。删完再核对行数与总额。

顺带修 conftest：加一个 autouse fixture 强制关掉镜像，
以后跑测试绝不会再写真实 MySQL。
"""
import sqlite3
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju")
SQLITE = R / "projects" / ".usage.db"
CONFTEST = R / "tests" / "conftest.py"

FIXTURE = '''
@pytest.fixture(autouse=True)
def _disable_mysql_mirror(monkeypatch):
    """测试期间强制关掉 MySQL 镜像。

    为什么必须加（2026-12-06）：
        本机 .env 里 USAGE_MYSQL=1（这台是汇总中心），
        而 pytest 只把 SQLite 指到临时目录 —— 镜像仍然连真实 MySQL，
        跑一次测试就往总账里灌了 107 条假数据。
        这里显式关掉，保证测试永远只碰临时 SQLite。
    """
    from manju import config
    from manju.core import usage_db

    monkeypatch.setattr(config, "USAGE_MYSQL", False, raising=False)
    monkeypatch.setattr(usage_db, "_MYSQL_CONN", None, raising=False)
    monkeypatch.setattr(usage_db, "_MYSQL_FAILED", False, raising=False)
'''


def main():
    # ---------- 1) 以 SQLite 为准清理 MySQL ----------
    con = sqlite3.connect(str(SQLITE))
    real = {(r[0], r[1], r[2], r[3]) for r in con.execute(
        "SELECT ts, project, stage, cost_micro FROM calls")}
    n_sqlite, cost_sqlite = con.execute(
        "SELECT COUNT(*), COALESCE(SUM(cost_micro),0) FROM calls").fetchone()
    con.close()
    print("  SQLite 真账: %d 行 / ¥%.2f" % (n_sqlite, cost_sqlite / 1e6))

    import pymysql
    my = pymysql.connect(host="127.0.0.1", port=3306, user="root", password="",
                         database="manju", charset="utf8mb4", autocommit=False)
    deleted = 0
    with my.cursor() as cur:
        cur.execute("SELECT id, ts, project, stage, cost_micro FROM calls")
        rows = cur.fetchall()
        for rid, ts, project, stage, cost in rows:
            if (ts, project or "", stage or "", cost) not in real:
                cur.execute("DELETE FROM calls WHERE id=%s", (rid,))
                deleted += 1
        # daily 表按 SQLite 重建（绝对值）
        sc = sqlite3.connect(str(SQLITE))
        daily = sc.execute("SELECT day, calls, cost_micro, tokens FROM daily").fetchall()
        sc.close()
        for d in daily:
            cur.execute(
                "INSERT INTO daily (day, calls, cost_micro, tokens) VALUES (%s,%s,%s,%s) "
                "ON DUPLICATE KEY UPDATE calls=VALUES(calls), "
                "cost_micro=VALUES(cost_micro), tokens=VALUES(tokens)", d)
        my.commit()
        cur.execute("SELECT COUNT(*), COALESCE(SUM(cost_micro),0) FROM calls")
        n, cost = cur.fetchone()
        cur.execute("SELECT node, COUNT(*) FROM calls GROUP BY node")
        by_node = cur.fetchall()
    my.close()

    print("  删掉污染行: %d" % deleted)
    print("  MySQL 现有: %d 行 / ¥%.2f" % (n, int(cost) / 1e6))
    print("  按节点: %s" % dict(by_node))
    ok = (n == n_sqlite) and (int(cost) == cost_sqlite)
    print("  %s" % ("✅ 与 SQLite 完全一致" if ok else "❌ 仍不一致"))

    # ---------- 2) 修 conftest ----------
    ct = CONFTEST.read_text(encoding="utf-8")
    if "_disable_mysql_mirror" in ct:
        print("  conftest 已有关闭镜像的 fixture")
    else:
        CONFTEST.write_text(ct.rstrip() + "\n" + FIXTURE, encoding="utf-8")
        print("  ✅ tests/conftest.py 加了 autouse fixture（测试永不写真实 MySQL）")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
