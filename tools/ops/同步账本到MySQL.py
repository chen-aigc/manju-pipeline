# -*- coding: utf-8 -*-
"""把本机 SQLite 账本的历史数据导入 MySQL（幂等，可重复跑）。

为什么要迁：
    MySQL 是「汇总视图」，如果只有新账没有旧账，看板一上来就是空的，
    也没法验证迁移逻辑对不对。

幂等怎么保证：
    用 (node, remote_id) 唯一键 + INSERT IGNORE。
    历史行没有 remote_id，按规则补成 `sqlite-<原 id>`，重复跑不会插两遍。

node 怎么填：
    SQLite 里本机行 node=''（表示「本机」）；
    MySQL 里填真实主机名，这样多机汇总时能区分「这台」和「别的机器」。
"""
import sqlite3
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju")
sys.path.insert(0, str(R / "src"))

SQLITE = R / "projects" / ".usage.db"


def main():
    from manju.core import usage_db

    node = usage_db.node_name()
    print("  本机节点名: %r" % node)

    # 读 SQLite
    con = sqlite3.connect(str(SQLITE))
    con.row_factory = sqlite3.Row
    rows = con.execute("SELECT * FROM calls ORDER BY id").fetchall()
    daily = con.execute("SELECT * FROM daily").fetchall()
    con.close()
    print("  SQLite: calls %d 行 / daily %d 行" % (len(rows), len(daily)))

    import pymysql
    from manju import config

    my = pymysql.connect(host=config.USAGE_MYSQL_HOST,
                         port=int(config.USAGE_MYSQL_PORT),
                         user=config.USAGE_MYSQL_USER,
                         password=config.USAGE_MYSQL_PASSWORD,
                         database=config.USAGE_MYSQL_DB,
                         charset="utf8mb4", autocommit=False)

    cols = ("ts", "day", "job_id", "project", "chapter", "shot", "stage",
            "provider", "model", "tokens_in", "tokens_out", "tokens_total",
            "images", "seconds", "chars", "cost_micro", "cost_source",
            "status", "elapsed", "error", "node", "remote_id")
    sql = ("INSERT IGNORE INTO calls (%s) VALUES (%s)"
           % (",".join("`%s`" % c for c in cols),
              ",".join(["%s"] * len(cols))))

    inserted = 0
    with my.cursor() as cur:
        for r in rows:
            ts = r["ts"] or ""
            vals = (ts, ts[:10], r["job_id"] or "", r["project"] or "",
                    r["chapter"], r["shot"], r["stage"] or "",
                    r["provider"] or "", r["model"] or "",
                    r["tokens_in"] or 0, r["tokens_out"] or 0,
                    r["tokens_total"] or 0, r["images"] or 0,
                    r["seconds"] or 0.0, r["chars"] or 0,
                    r["cost_micro"] or 0, r["cost_source"] or "",
                    r["status"] or "ok", r["elapsed"] or 0.0,
                    (r["error"] or "")[:500],
                    node, "sqlite-%d" % r["id"])
            inserted += cur.execute(sql, vals)

        # daily 汇总：用 upsert 写「绝对值」，避免重复累加。
        # 为什么不用 DELETE 重建：应用账号只有 SELECT/INSERT/UPDATE（故意不给删权限，
        # 防止误删账本）；upsert 在只有这三个权限时也能工作。
        for d in daily:
            cur.execute(
                "INSERT INTO daily (day, calls, cost_micro, tokens) "
                "VALUES (%s,%s,%s,%s) "
                "ON DUPLICATE KEY UPDATE calls=VALUES(calls), "
                "cost_micro=VALUES(cost_micro), tokens=VALUES(tokens)",
                (d["day"], d["calls"], d["cost_micro"], d["tokens"]))
        my.commit()

    with my.cursor() as cur:
        cur.execute("SELECT COUNT(*), SUM(cost_micro) FROM calls")
        n, total = cur.fetchone()
        cur.execute("SELECT COUNT(*) FROM daily")
        nd = cur.fetchone()[0]
        cur.execute("SELECT node, COUNT(*) FROM calls GROUP BY node")
        by_node = cur.fetchall()
    my.close()

    print()
    print("  ✅ 导入完成")
    print("     MySQL calls: %d 行（本次新插 %d）" % (n, inserted))
    print("     MySQL daily: %d 行" % nd)
    total = int(total or 0)  # MySQL 的 SUM() 返回 Decimal，先转 int
    print("     总成本: ¥%.2f" % (total / 1e6))
    print("     按节点: %s" % dict(by_node))

    # 校验：SQLite 与 MySQL 的总额必须一致
    sc = sqlite3.connect(str(SQLITE))
    s_total = sc.execute("SELECT COALESCE(SUM(cost_micro),0), COUNT(*) FROM calls").fetchone()
    sc.close()
    print()
    print("  对账校验：")
    print("     SQLite: %d 行 / ¥%.2f" % (s_total[1], s_total[0] / 1e6))
    print("     MySQL : %d 行 / ¥%.2f" % (n, int(total or 0) / 1e6))
    ok = (s_total[1] == n) and (s_total[0] == int(total or 0))
    print("     %s" % ("✅ 一致" if ok else "❌ 不一致，需要排查"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
