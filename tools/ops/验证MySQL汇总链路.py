# -*- coding: utf-8 -*-
"""验证 MySQL 汇总链路：模拟另一台机器上报 → 检查写进 MySQL。

测试数据用 node='test-node-ops' + 固定 remote_id，
验完会提示用 root 账号清掉（应用账号故意没有 DELETE 权限）。
"""
import json
import sys
import urllib.error
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")

BASE = "http://127.0.0.1:8501"

# 上报要带 X-Report-Key（中心机器 .env 里的 SPEND_REPORT_KEY）
import os
from pathlib import Path as _P

def _report_key() -> str:
    env = _P(r"D:\deepseek文件区\manju\.env")
    for line in env.read_text(encoding="utf-8").split("\n"):
        if line.startswith("SPEND_REPORT_KEY="):
            return line.split("=", 1)[1].strip()
    return os.environ.get("SPEND_REPORT_KEY", "")

KEY = _report_key()
RECORD = {
    "node": "test-node-ops",
    "remote_id": "verify-20261206-001",
    "ts": "2026-12-06T01:30:00",
    "stage": "image",
    "provider": "doubao",
    "model": "doubao-seedream",
    "images": 2,
    "cost_micro": 400000,
    "status": "ok",
    "elapsed": 12.5,
}


def main():
    body = json.dumps({"records": [RECORD]}).encode("utf-8")
    req = urllib.request.Request(
        BASE + "/api/usage/report", data=body,
        headers={"Content-Type": "application/json", "X-Report-Key": KEY}, method="POST")
    try:
        r = urllib.request.urlopen(req, timeout=15)
        print("  上报结果: %s" % r.read().decode())
    except urllib.error.HTTPError as e:
        print("  HTTP %d: %s" % (e.code, e.read()[:300].decode()))
        return 1

    # 再查一次（幂等验证：重发应 skipped）
    req2 = urllib.request.Request(
        BASE + "/api/usage/report", data=body,
        headers={"Content-Type": "application/json", "X-Report-Key": KEY}, method="POST")
    print("  重发一次（验证去重）: %s"
          % urllib.request.urlopen(req2, timeout=15).read().decode())

    # 查 MySQL
    sys.path.insert(0, r"D:\deepseek文件区\manju\src")
    from manju import config
    import pymysql
    con = pymysql.connect(host=config.USAGE_MYSQL_HOST, port=int(config.USAGE_MYSQL_PORT),
                          user=config.USAGE_MYSQL_USER, password=config.USAGE_MYSQL_PASSWORD,
                          database=config.USAGE_MYSQL_DB, charset="utf8mb4")
    with con.cursor() as c:
        c.execute("SELECT node, remote_id, stage, cost_micro, ts FROM calls "
                  "WHERE node='test-node-ops'")
        rows = c.fetchall()
        c.execute("SELECT COUNT(*), SUM(cost_micro) FROM calls")
        total = c.fetchone()
        c.execute("SELECT node, COUNT(*) FROM calls GROUP BY node")
        by_node = c.fetchall()
    con.close()

    print()
    print("  MySQL 里的测试行: %s" % (rows if rows else "❌ 没有（镜像没生效）"))
    print("  MySQL 总计: %d 行 / ¥%.2f" % (total[0], int(total[1] or 0) / 1e6))
    print("  按节点: %s" % dict(by_node))
    return 0 if rows else 1


if __name__ == "__main__":
    sys.exit(main())
