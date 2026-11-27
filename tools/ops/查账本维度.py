# -*- coding: utf-8 -*-
"""查 usage.db 能不能独立支撑「按任务/按镜头」的统计。"""
import sqlite3
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

c = sqlite3.connect(r"D:\deepseek文件区\manju\projects\.usage.db")
c.row_factory = sqlite3.Row

print("=" * 66)
print("usage.db 的聚合维度可用性")
print("=" * 66)

r = c.execute("""
    SELECT COUNT(*) AS n,
           SUM(CASE WHEN job_id != '' THEN 1 ELSE 0 END) AS with_job,
           SUM(CASE WHEN shot IS NOT NULL THEN 1 ELSE 0 END) AS with_shot
    FROM calls
""").fetchone()
n = r["n"] or 1
print("  总记录: %d" % r["n"])
print("  有 job_id: %d (%.0f%%)" % (r["with_job"], r["with_job"] / n * 100))
print("  有 shot:   %d (%.0f%%)" % (r["with_shot"], r["with_shot"] / n * 100))

print()
print("=== 按 job_id 分组 ===")
rows = c.execute("""
    SELECT job_id, COUNT(*) AS n, SUM(cost_micro) AS cost
    FROM calls WHERE job_id != ''
    GROUP BY job_id ORDER BY cost DESC LIMIT 8
""").fetchall()
if not rows:
    print("  （一条都没有）")
for row in rows:
    print("  %-14s %3d 次  ¥%.4f" % (row["job_id"], row["n"],
                                     (row["cost"] or 0) / 1e6))

print()
print("=== 按 job_id + shot 分组（前 8）===")
rows = c.execute("""
    SELECT job_id, shot, COUNT(*) AS n, SUM(cost_micro) AS cost
    FROM calls WHERE job_id != '' AND shot IS NOT NULL
    GROUP BY job_id, shot ORDER BY cost DESC LIMIT 8
""").fetchall()
if not rows:
    print("  （一条都没有）")
for row in rows:
    print("  %-14s shot %-3s  %3d 次  ¥%.4f"
          % (row["job_id"], row["shot"], row["n"], (row["cost"] or 0) / 1e6))

print()
print("=== 按 stage 分组 ===")
for row in c.execute("""
    SELECT stage, COUNT(*) AS n, SUM(cost_micro) AS cost
    FROM calls GROUP BY stage ORDER BY cost DESC LIMIT 10
"""):
    print("  %-12s %3d 次  ¥%.4f" % (row["stage"], row["n"],
                                     (row["cost"] or 0) / 1e6))

print()
print("=== 按 job_id + stage 分组（job_summary 需要的）===")
rows = c.execute("""
    SELECT job_id, stage, SUM(cost_micro) AS cost
    FROM calls WHERE job_id != ''
    GROUP BY job_id, stage ORDER BY job_id LIMIT 10
""").fetchall()
for row in rows:
    print("  %-14s %-8s ¥%.4f" % (row["job_id"], row["stage"],
                                  (row["cost"] or 0) / 1e6))

c.close()
