# -*- coding: utf-8 -*-
"""补记：把今天 A/B 验证直接调插件花的 ¥2.08 写进成本账本。

为什么要补：
    记账发生在编排层 Orchestrator._record()，插件本身不记账
    （这样设计是对的，避免同一笔钱记两次）。
    但今天验证视频提示词时，我是直接调 JimengVideo.generate() 跑的 A/B，
    绕过了编排层 —— 于是这 ¥2.08 没进账本。

    账本的价值就是「真实花费可查」。漏记测试花的钱，会让账本失真，
    面试时说「实付 ¥14.67」也站不住。所以补上。
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, r"D:\deepseek文件区\manju\src")

from manju.core import usage_db  # noqa: E402

# 两条各 4 秒 × 0.26 元/秒 = ¥1.04
CALLS = [
    dict(stage="video", provider="jimeng",
         model="doubao-seedance-2-0-mini-260615",
         project="断剑月白", chapter=1, shot=18,
         seconds=4.0, cost_micro=1_040_000, cost_source="unit_price",
         status="ok", elapsed=95.5,
         error="A/B 验证：旧提示词（image_prompt_en）"),
    dict(stage="video", provider="jimeng",
         model="doubao-seedance-2-0-mini-260615",
         project="断剑月白", chapter=1, shot=18,
         seconds=4.0, cost_micro=1_040_000, cost_source="unit_price",
         status="ok", elapsed=105.7,
         error="A/B 验证：新提示词（build_video_prompt）"),
]


def main():
    total = 0
    for c in CALLS:
        usage_db.record(**c)
        total += c["cost_micro"]
        print("  ✅ 已记 ¥%.2f  %s" % (c["cost_micro"] / 1_000_000,
                                      c["error"][:40]))
    print()
    print("  合计补记 ¥%.2f" % (total / 1_000_000))

    # 复查
    import sqlite3
    from pathlib import Path

    db = Path(r"D:\deepseek文件区\manju\projects\.usage.db")
    con = sqlite3.connect(str(db))
    cur = con.cursor()
    real = ("doubao", "jimeng", "deepseek", "ark", "comfyui")
    tot = 0
    print()
    print("  账本复查：")
    for prov, n, cost in cur.execute(
            "SELECT provider, COUNT(*), SUM(cost_micro) FROM calls "
            "GROUP BY provider ORDER BY 3 DESC").fetchall():
        if prov in real:
            tot += cost or 0
            print("    %-12s %4d 次  %7.2f 元" % (prov, n, (cost or 0) / 1e6))
    print("    %-12s %4s  %7.2f 元" % ("合计", "", tot / 1e6))
    print("    最后一条: %s" % cur.execute("SELECT MAX(ts) FROM calls").fetchone()[0])
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
