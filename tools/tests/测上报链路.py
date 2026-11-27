# -*- coding: utf-8 -*-
"""端到端验证：模拟一台子机器往中心上报。

关键点：子机器必须用**独立的数据库文件**，否则「本地记一次 + 上报进中心」
会被算成两笔，看起来像重复记账——上一版测试就是栽在这。

这里直接覆盖 usage_db 的 _DB_PATH / _CONN，让子机器的本地账本落到临时目录。
"""
import json
import os
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

CENTER = "http://127.0.0.1:8501"
TMP = Path(tempfile.mkdtemp(prefix="manju_sub_"))

sys.path.insert(0, r"D:\deepseek文件区\manju\src")

from manju import config
from manju.core import usage_db

# ---- 手工把这个进程伪装成「子机器 B」----
usage_db._DB_PATH = TMP / ".usage.db"      # 本地账本放临时目录
usage_db._CONN = None                      # 断开已缓存的连接
config.SPEND_REPORT_URL = CENTER
config.SPEND_NODE_NAME = "模拟子机器B"

print("=" * 66)
print("子机器模拟")
print("=" * 66)
print("  本地账本:", usage_db._db_path())
print("  上报地址:", usage_db.report_url())
print("  节点名  :", usage_db.node_name())
print("  上报启用:", usage_db.report_enabled())
print()


def center_stats():
    d = json.loads(urllib.request.urlopen(
        CENTER + "/api/usage", timeout=10).read())
    return (d.get("stats") or {})


before = center_stats()
bt = before.get("total") or {}
print("中心上报前: %d 次  ¥%.4f" % (bt.get("calls", 0), bt.get("cost_yuan", 0)))
print()

# ---- 子机器记两笔 ----
usage_db.record(
    stage="image", provider="doubao", model="seedream-test",
    project="子机测试", chapter=1, shot=1,
    images=1, cost_micro=200000, status="ok", elapsed=15.2,
)
usage_db.record(
    stage="video", provider="jimeng", model="seedance-test",
    project="子机测试", chapter=1, shot=1,
    seconds=4, cost_micro=4020000, status="ok", elapsed=80.5,
)
print("子机器本地记了 2 笔")
print("  本地库行数:",
      __import__("sqlite3").connect(str(usage_db._db_path()))
      .execute("SELECT COUNT(*) FROM calls").fetchone()[0])

# 等上报队列清空
for i in range(30):
    time.sleep(0.5)
    if usage_db.pending_reports() == 0 and i > 2:
        break
print("  上报队列剩余:", usage_db.pending_reports())

after = center_stats()
at = after.get("total") or {}
print()
print("中心上报后: %d 次  ¥%.4f" % (at.get("calls", 0), at.get("cost_yuan", 0)))

dc = at.get("calls", 0) - bt.get("calls", 0)
dm = round(at.get("cost_yuan", 0) - bt.get("cost_yuan", 0), 4)

print()
print("=" * 66)
if dc == 2 and abs(dm - 4.22) < 0.001:
    print("✅ 端到端上报正确：中心多了 %d 条，金额 +¥%.4f" % (dc, dm))
else:
    print("❌ 异常：多了 %d 条，金额 +¥%.4f（期望 2 条 +¥4.22）" % (dc, dm))

print()
print("中心的 by_node:")
for n in (after.get("by_node") or []):
    print("  %-20s %2d 次  ¥%8.4f" % (n["node"], n["n"], n["cost_yuan"]))

print()
print("子机器本地账本（应该只有自己那 2 条，没有中心的）：")
import sqlite3
c = sqlite3.connect(str(usage_db._db_path()))
for r in c.execute("SELECT ts, stage, provider, cost_micro, node FROM calls"):
    print("  ", r)
