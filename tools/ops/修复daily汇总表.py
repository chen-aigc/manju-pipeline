# -*- coding: utf-8 -*-
"""修 daily 汇总表：按 calls 明细重算（daily 被历史测试污染过）。

发现过程（2026-12-06 装 MySQL 时对账发现）：
    MySQL 里按天看：2026-01-01 有 9 次调用、¥2000.10；
    但 calls 明细里根本没有这一天。
    查 SQLite 也发现 daily 合计 ¥2017.26，而 calls 合计只有 ¥16.76。

原因：
    daily 是「写入时累加」的汇总表（INSERT ... ON CONFLICT DO UPDATE）。
    历史上某次测试直接往真实库 record() 了假数据（金额巨大、日期是 2026-01-01），
    测试清掉了 calls 却没清 daily —— 累加型汇总表一旦写脏，删明细也降不回来。

修法：
    以 calls 明细为准，重算 daily 的每一天（calls / cost_micro / tokens），
    再删掉 calls 里不存在的那几天。这是「明细是事实源，汇总是派生」的正确关系。
"""
import sqlite3
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

DB = Path(r"D:\deepseek文件区\manju\projects\.usage.db")


def main():
    con = sqlite3.connect(str(DB))
    print("  修前:")
    for r in con.execute("SELECT day, calls, cost_micro FROM daily ORDER BY day"):
        print("     %s  %4d 次  ¥%.2f" % (r[0], r[1], (r[2] or 0) / 1e6))

    con.execute("DELETE FROM daily")
    con.execute(
        "INSERT INTO daily (day, calls, cost_micro, tokens) "
        "SELECT substr(ts,1,10) AS d, COUNT(*), SUM(cost_micro), "
        "       SUM(tokens_total) "
        "FROM calls GROUP BY d")
    con.commit()

    print("  修后（按 calls 重算）:")
    for r in con.execute("SELECT day, calls, cost_micro FROM daily ORDER BY day"):
        print("     %s  %4d 次  ¥%.2f" % (r[0], r[1], (r[2] or 0) / 1e6))

    n_calls, cost_calls = con.execute(
        "SELECT COUNT(*), COALESCE(SUM(cost_micro),0) FROM calls").fetchone()
    n_daily, cost_daily = con.execute(
        "SELECT COALESCE(SUM(calls),0), COALESCE(SUM(cost_micro),0) FROM daily").fetchone()
    con.close()

    ok = (n_calls == n_daily) and (cost_calls == cost_daily)
    print()
    print("  calls: %d 行 / ¥%.2f" % (n_calls, cost_calls / 1e6))
    print("  daily: %d 次 / ¥%.2f" % (n_daily, cost_daily / 1e6))
    print("  %s" % ("✅ 两边一致" if ok else "❌ 仍不一致"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
