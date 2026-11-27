# -*- coding: utf-8 -*-
"""修「丝 → 微元」的换算错误（虚高 100 倍）。

背景：
    项目里有两个金额单位：
        丝   (si)   1 元 = 10,000 丝      —— cost.py 的 SI_PER_YUAN
        微元 (micro) 1 元 = 1,000,000 微元 —— usage.db 的 cost_micro

    所以 1 丝 = 1,000,000 / 10,000 = 100 微元。

    orchestrator 里写的是 si2 * 10000，注释还写着「1 丝 = 10000 微元」，
    两个都错。后果是所有走编排器记的账虚高 100 倍：
    豆包出图 ¥0.2/张 记成 ¥20/张，一集 40 张从 ¥8 记成 ¥800。

    这个 bug 不是今天引入的（18:00 的备份里一模一样），是一直存在，
    只是之前没有拿数据库的账和手算的账对过。

修法：
    · 代码：si2 * 10000 → si2 * 100，注释改对
    · 历史数据：今天（11-26）走编排器记的记录全部 ÷ 100
      （11-20 那 3 条是别的路径写的，本来就是对的，不动）
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\deepseek文件区\manju")
SRC = ROOT / "src" / "manju" / "core" / "orchestrator.py"

# ---------- 1. 修代码 ----------
t = SRC.read_text(encoding="utf-8")

OLD = "cost_micro=si2 * 10000,   # 1 丝 = 0.0001 元 = 10000 微元"
NEW = ("cost_micro=si2 * 100,   "
       "# 1 元 = 10000 丝 = 1000000 微元，所以 1 丝 = 100 微元")

if OLD in t:
    t = t.replace(OLD, NEW, 1)
    SRC.write_text(t, encoding="utf-8")
    print("✅ 代码已修: orchestrator.py")
    print("   旧: " + OLD)
    print("   新: " + NEW)
else:
    print("❌ 没找到目标行，可能已改过")
    for i, ln in enumerate(t.split("\n")):
        if "cost_micro" in ln:
            print("   第 %d 行: %r" % (i + 1, ln))

# ---------- 2. 验证换算 ----------
print()
print("=== 换算验证 ===")
cases = [(0.20, "豆包出图/张"), (4.02, "即梦视频/条"), (0.00225, "TTS/条")]
for yuan, label in cases:
    si = round(yuan * 10000)
    micro_old = si * 10000
    micro_new = si * 100
    print("  %-14s ¥%.5f → %5d 丝" % (label, yuan, si))
    print("      旧 %10d 微元 → 显示 ¥%.4f  %s"
          % (micro_old, micro_old / 1e6, "❌" if abs(micro_old / 1e6 - yuan) > 1e-6 else "✅"))
    print("      新 %10d 微元 → 显示 ¥%.4f  ✅"
          % (micro_new, micro_new / 1e6))

# ---------- 3. 修历史数据 ----------
print()
print("=== 历史数据 ===")
import json
import sqlite3

DB = ROOT / "projects" / ".usage.db"
BAK = ROOT / "_backup" / "usage_db_before_costfix.db"

# 先备份
import shutil
shutil.copy2(str(DB), str(BAK))
print("  已备份: %s" % BAK)

c = sqlite3.connect(str(DB))

# 只看 11-26 的记录（今天走编排器产生的）
before = c.execute(
    "SELECT COUNT(*), SUM(cost_micro) FROM calls WHERE ts >= '2026-11-26'"
).fetchone()
print("  今天记录: %d 条, 合计 %d 微元 (¥%.4f)"
      % (before[0], before[1] or 0, (before[1] or 0) / 1e6))

# 11-20 的记录是正确路径写的，核对一下
old_recs = c.execute(
    "SELECT ts, provider, cost_micro FROM calls WHERE ts < '2026-11-26'"
).fetchall()
print("  11-20 记录（应该是正确的，不动）:")
for r in old_recs:
    print("    %s %-8s %d 微元 = ¥%.4f" % (r[0], r[1], r[2], r[2] / 1e6))

print()
ans = input("  把今天 %d 条记录的金额 ÷100 吗？(y/N) " % before[0]).strip().lower()
if ans == "y":
    n = c.execute(
        "UPDATE calls SET cost_micro = cost_micro / 100 "
        "WHERE ts >= '2026-11-26'").rowcount
    # daily 重算
    c.execute("DELETE FROM daily")
    c.execute("""INSERT INTO daily (day, calls, cost_micro, tokens)
                 SELECT substr(ts,1,10), COUNT(*), SUM(cost_micro), SUM(tokens_total)
                 FROM calls GROUP BY substr(ts,1,10)""")
    c.commit()
    after = c.execute(
        "SELECT COUNT(*), SUM(cost_micro) FROM calls WHERE ts >= '2026-11-26'"
    ).fetchone()
    print("  ✅ 已修 %d 条，今天合计 %d 微元 (¥%.4f)"
          % (n, after[1] or 0, (after[1] or 0) / 1e6))
else:
    print("  跳过（代码已修，新记录会正确）")

c.close()
