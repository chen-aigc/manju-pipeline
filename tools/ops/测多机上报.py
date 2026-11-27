# -*- coding: utf-8 -*-
"""多机成本上报：真 HTTP 端到端测试。

场景：
    A（主机器，:8501）在跑，记总账。
    这个脚本扮演 B（子机器）：
        · 用独立的 .usage.db（不污染主库）
        · 设置 SPEND_REPORT_URL / SPEND_NODE_NAME / SPEND_REPORT_KEY
        · 记 2 笔账，后台上报线程会把记录 POST 给 A
    然后检查 A 的库里有没有收到、node 字段对不对、重复上报会不会重复入账。

为什么这次更可信：
    之前只测了函数调用。这次是真的走 HTTP 打到 A 的 /api/usage/report，
    和另一台机器报上来的路径完全一样（唯一区别是同一台物理机）。
"""
import json
import os
import shutil
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\deepseek文件区\manju")
A = "http://127.0.0.1:8501"
KEY = "test-key-xyz"  # 必须和 .env 里的 SPEND_REPORT_KEY 一致
NODE = "__test_node_B__"

TMP = Path(tempfile.mkdtemp(prefix="manju_multinode_"))
DB = TMP / "nodeB.usage.db"


def call(path, method="GET", body=None, headers=None, timeout=20):
    url = A + path
    data = json.dumps(body).encode() if body is not None else None
    h = {"Content-Type": "application/json"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "replace")
            try:
                return r.status, json.loads(raw)
            except Exception:  # noqa: BLE001
                return r.status, raw
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:300]
    except Exception as e:  # noqa: BLE001
        return 0, repr(e)[:150]


def usage_snapshot():
    st, d = call("/api/usage")
    if st == 200 and isinstance(d, dict):
        return d.get("stats") or {}
    return {}


print("=" * 70)
print("多机成本上报：真 HTTP 端到端")
print("=" * 70)

# ---- 0. A 必须在线 ----
st, _ = call("/api/health", timeout=5)
if st != 200:
    print("❌ 主服务 A 没在线（%s），先启动它" % A)
    sys.exit(1)
print("\n0. A 在线 ✅")

before = usage_snapshot()
tot0 = (before.get("total") or {}).get("calls", 0)
by_node0 = before.get("by_node") or []
print("   上报前：总 calls=%d，节点数=%d" % (tot0, len(by_node0)))

# ---- 1. 设置环境变量 + 导入（顺序很重要：config 在 import 时读环境变量）----
print("\n1. 扮演子机器 B（独立库 + 指向 A 的上报地址）")
os.environ["SPEND_REPORT_URL"] = A + "/api/usage/report"
os.environ["SPEND_NODE_NAME"] = NODE
os.environ["SPEND_REPORT_KEY"] = KEY

sys.path.insert(0, str(ROOT / "src"))
from manju import config                            # noqa: E402
from manju.core import usage_db                     # noqa: E402

print("   config.SPEND_REPORT_URL  =", config.SPEND_REPORT_URL)
print("   config.SPEND_NODE_NAME   =", config.SPEND_NODE_NAME)
print("   config.SPEND_REPORT_KEY  =", (config.SPEND_REPORT_KEY[:6] + "…")
      if config.SPEND_REPORT_KEY else "(空)")

# 换成独立的库，避免污染主库
usage_db._DB_PATH = DB
usage_db._CONN = None
usage_db._QUEUE.clear() if hasattr(usage_db, "_QUEUE") else None
print("   B 的库:", DB)

# ---- 2. 记 2 笔账 ----
print("\n2. B 记 2 笔账（每笔 ¥0.20）")
for i in range(2):
    # record() 没有 detail 参数，用 error 字段写个标记方便在库里认出来
    usage_db.record(stage="image", provider="doubao", status="ok",
                    cost_micro=200000, elapsed=1.0, images=1,
                    error="multinode test %d" % i)
print("   ✅ 已记账")

print("   等上报线程发出（最多 20 秒）…")
sent = False
for _ in range(20):
    time.sleep(1)
    after = usage_snapshot()
    by_node = after.get("by_node") or {}
    n = next((int(x.get("n", 0)) for x in by_node
              if x.get("node") == NODE), 0)
    if n >= 2:
        sent = True
        break

after = usage_snapshot()
tot1 = (after.get("total") or {}).get("calls", 0)
by_node = after.get("by_node") or []
n = next((int(x.get("n", 0)) for x in by_node if x.get("node") == NODE), 0)

print("\n3. 检查 A 的账")
print("   总 calls: %d → %d（+%d）" % (tot0, tot1, tot1 - tot0))
print("   A 上看到的节点:", [x.get("node") for x in by_node][:6])
print("   %s 的记录数: %s" % (NODE, n))
if sent:
    print("   ✅ A 收到了 B 上报的 2 条记录，node 字段正确")
else:
    print("   ⚠️ 没等到上报成功（可能后台线程还没跑，或上报接口认证失败）")

# ---- 4. 去重测试 ----
print("\n4. 重复上报同一批（验证 (node, remote_id) 去重）")
payload = {"records": [
    {"stage": "image", "provider": "doubao", "status": "ok",
     "cost_micro": 100000, "elapsed": 1.0,
     "ts": "2026-01-01T00:00:00", "node": NODE,
     "remote_id": "dedup-test-1", "detail": "dedup"},
    {"stage": "image", "provider": "doubao", "status": "ok",
     "cost_micro": 100000, "elapsed": 1.0,
     "ts": "2026-01-01T00:00:00", "node": NODE,
     "remote_id": "dedup-test-1", "detail": "dedup"},
]}
hdr = {"X-Report-Key": KEY}
b0 = (usage_snapshot().get("total") or {}).get("calls", 0)
for i in range(2):
    st, resp = call("/api/usage/report", "POST", payload, hdr)
    print("   第 %d 次: HTTP %s  %s" % (
        i + 1, st,
        json.dumps(resp, ensure_ascii=False)[:140]
        if isinstance(resp, dict) else str(resp)[:140]))
b1 = (usage_snapshot().get("total") or {}).get("calls", 0)
print("   calls: %d → %d（+%d）" % (b0, b1, b1 - b0))
if b1 - b0 <= 1:
    print("   ✅ 去重生效：相同 remote_id 只入账一次")
else:
    print("   ❌ 去重失效：入账了 %d 条" % (b1 - b0))

# ---- 5. 错误 key 拒绝 ----
print("\n5. 错误的上报密钥应该被拒")
st, resp = call("/api/usage/report", "POST", payload,
                {"X-Report-Key": "wrong-key"})
print("   HTTP %s %s" % (st, str(resp)[:100]))
if st in (401, 403):
    print("   ✅ 正确拒绝")
else:
    print("   ⚠️ 没拒绝（可能 A 没设 SPEND_REPORT_KEY）")

shutil.rmtree(TMP, ignore_errors=True)
print("\n临时文件已清理")
