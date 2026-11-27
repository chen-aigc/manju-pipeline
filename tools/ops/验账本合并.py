# -*- coding: utf-8 -*-
"""验证账本合并：跑一次空跑任务，确认只写 usage.db、不写 spend.json。"""
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
BASE = "http://127.0.0.1:8501"
ROOT = Path(r"D:\deepseek文件区\manju")
SPEND_JSON = ROOT / "projects" / "_spend.json"


def call(path, method="GET", body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        return e.code, {"raw": e.read().decode("utf-8", "replace")[:200]}


print("=" * 68)
print("账本合并验证")
print("=" * 68)

# 1. 记录改造前状态
before_saved = None
if SPEND_JSON.exists():
    d = json.loads(SPEND_JSON.read_text(encoding="utf-8"))
    before_saved = d.get("saved_at")
    before_jobs = len(d.get("jobs") or {})
    print("\n1. 改造前 spend.json:")
    print("   saved_at =", before_saved)
    print("   jobs     =", before_jobs, "个")

st, usage = call("/api/usage")
total0 = (usage.get("stats") or {}).get("total", {}).get("calls", 0)
st, spend_api = call("/api/spend")
print("   usage.db calls =", total0)
print("   /api/spend 累计 =", (spend_api.get("daily") or {}).get("total"))

# 2. 跑一个空跑任务（0 成本，但会走完整的 _record 路径）
print("\n2. 提交空跑任务（1 镜，会走 _record → usage_db）")
st, job = call("/api/jobs", "POST", {
    "project": "__ledger_test__", "chapter": 1, "target_shots": 1,
    "providers": {"script": "mock", "image": "placeholder", "video": "null",
                  "tts": "mock", "bgm": "none", "edit": "rhythm"},
})
if st != 200:
    print("   ❌ 提交失败:", st, job)
    sys.exit(1)
jid = job["id"]
print("   任务:", jid)

# 等跑完
for _ in range(90):
    time.sleep(2)
    st, d = call("/api/jobs/%s" % jid)
    if d.get("status") in ("done", "failed", "cancelled"):
        print("   状态:", d.get("status"), " 耗时:", d.get("elapsed"))
        break

# 3. 检查 spend.json 有没有被写
print("\n3. 跑完之后 spend.json:")
if SPEND_JSON.exists():
    d = json.loads(SPEND_JSON.read_text(encoding="utf-8"))
    after_saved = d.get("saved_at")
    after_jobs = len(d.get("jobs") or {})
    print("   saved_at =", after_saved)
    print("   jobs     =", after_jobs, "个")
    if after_saved == before_saved and after_jobs == before_jobs:
        print("   ✅ 没被写入（账本已合并到 usage.db）")
    else:
        print("   ❌ 还在写 spend.json！")
else:
    print("   文件不存在 ✅")

# 4. usage.db 有新记录吗
st, usage2 = call("/api/usage")
total1 = (usage2.get("stats") or {}).get("total", {}).get("calls", 0)
print("\n4. usage.db:")
print("   calls: %d → %d（+%d）" % (total0, total1, total1 - total0))

# 5. 新任务的统计能查到吗
st, js = call("/api/spend")
jobs = js.get("jobs") or []
found = next((j for j in jobs if j.get("job_id") == jid), None)
print("\n5. /api/spend 的任务列表:")
print("   共 %d 个任务" % len(jobs))
if found:
    print("   ✅ 找到新任务:", json.dumps(found, ensure_ascii=False)[:150])
else:
    print("   ⚠️ 新任务不在列表里（空跑 0 成本，可能被过滤掉了）")

# 6. 清理
print("\n6. 清理测试任务")
call("/api/jobs/%s/cancel" % jid, "POST", {})
st, _ = call("/api/jobs/%s" % jid, "DELETE")
print("   删除任务 HTTP %d" % st)

import shutil
p = ROOT / "projects" / "__ledger_test__"
if p.exists():
    trash = ROOT / "projects" / "_trash" / (time.strftime("%Y%m%d_%H%M%S") + "___ledger_test__")
    try:
        shutil.move(str(p), str(trash))
        print("   移走测试项目目录")
    except Exception as exc:  # noqa: BLE001
        print("   移走失败:", exc)
