# -*- coding: utf-8 -*-
"""攻击模拟：验证上报接口的字段清洗真的挡得住。

模拟四种恶意上报：
    1. 负数金额        cost_micro: -999999999999
    2. 巨额金额        cost_micro: 9_999_999_999_999
    3. 超长文本        error: "A"*10_000_000
    4. 超长 node       node: "B"*1_000_000

每种都打一次，然后查数据库里实际存进去的是什么。
"""
import json
import sys
import urllib.error
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
BASE = "http://127.0.0.1:8501"
KEY = "harden-test-key-xyz"

# 先临时配 key（测试用）
import os
os.environ["SPEND_REPORT_KEY"] = KEY


def call(path, method="GET", body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    h = {"Content-Type": "application/json"}
    h.update(headers or {})
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers=h)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        return e.code, {"raw": e.read().decode("utf-8", "replace")[:300]}
    except Exception as e:  # noqa: BLE001
        return 0, {"err": repr(e)[:150]}


print("=" * 70)
print("上报接口攻击模拟")
print("=" * 70)

# 检查 key 是否已配（服务端读的是 .env，这里先确认）
st, settings = call("/api/settings")
print("\n服务端是否配了 key:", "是" if settings else "?")

cases = [
    ("负数金额", {"records": [{
        "node": "__evil__", "remote_id": "atk-neg",
        "stage": "image", "cost_micro": -999999999999,
        "ts": "2026-01-01T00:00:00"}]}),
    ("巨额金额", {"records": [{
        "node": "__evil__", "remote_id": "atk-huge",
        "stage": "image", "cost_micro": 9_999_999_999_999,
        "ts": "2026-01-01T00:00:00"}]}),
    ("超长 error", {"records": [{
        "node": "__evil__", "remote_id": "atk-longerr",
        "stage": "image", "cost_micro": 100,
        "error": "A" * 10_000_000,
        "ts": "2026-01-01T00:00:00"}]}),
    ("超长 node", {"records": [{
        "node": "B" * 1_000_000, "remote_id": "atk-longnode",
        "stage": "image", "cost_micro": 100,
        "ts": "2026-01-01T00:00:00"}]}),
]

for label, body in cases:
    st, resp = call("/api/usage/report", "POST", body,
                    {"X-Report-Key": KEY})
    print("\n[%s]" % label)
    print("  请求体大小: %d 字节" % len(json.dumps(body)))
    print("  HTTP %s  %s" % (st, json.dumps(resp, ensure_ascii=False)[:200]
                             if isinstance(resp, dict) else str(resp)[:200]))

# 查数据库实际存了什么
print()
print("=" * 70)
print("数据库里实际存的值")
print("=" * 70)
import sqlite3
c = sqlite3.connect(r"D:\deepseek文件区\manju\projects\.usage.db")
c.row_factory = sqlite3.Row
rows = c.execute("""
    SELECT node, remote_id, cost_micro, length(error) AS err_len
    FROM calls WHERE node LIKE '__evil__' OR node LIKE 'BBB%'
""").fetchall()
if not rows:
    print("  ⚠️ 没有写入任何记录（可能 key 没配好被拒了）")
for r in rows:
    print("  node=%-30r rid=%-14s cost_micro=%-14s err_len=%s"
          % (r["node"][:30], r["remote_id"], r["cost_micro"], r["err_len"]))

# 清理
print()
print("清理测试记录…")
n = c.execute("DELETE FROM calls WHERE node LIKE '__evil__' OR node LIKE 'BBB%'").rowcount
c.commit()
print("  删除 %d 条" % n)
c.close()
