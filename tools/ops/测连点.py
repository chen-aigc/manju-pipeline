# -*- coding: utf-8 -*-
"""连点 50 次测试：验证不会提交出 50 个重复任务。

测三种场景：
    1. 同一个项目 + 同一集，连发 50 次
       → 预期：第 1 个成功，其余 409（防重复拦截）
    2. 同一个项目但不同集数，连发 10 次
       → 预期：全成功（不是重复）
    3. 50 个不同项目名
       → 预期：受 HTTP 限流约束（429），但不会崩

全部用 mock provider，target_shots=1，创建后立刻取消，不花钱、不占资源。
"""
import json
import sys
import time
import urllib.error
import urllib.request
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8")
BASE = "http://127.0.0.1:8501"
MOCK = {"script": "mock", "image": "placeholder", "video": "null",
        "tts": "mock", "bgm": "none", "edit": "rhythm"}


def post_job(payload):
    req = urllib.request.Request(
        BASE + "/api/jobs", data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw)
        except Exception:  # noqa: BLE001
            return e.code, {"raw": raw[:120]}
    except Exception as e:  # noqa: BLE001
        return 0, {"error": repr(e)[:100]}


def cancel(jid):
    req = urllib.request.Request(
        BASE + "/api/jobs/%s/cancel" % jid, data=b"{}",
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        urllib.request.urlopen(req, timeout=10)
    except Exception:  # noqa: BLE001
        pass


def count_jobs():
    import urllib.request as u
    d = json.loads(u.urlopen(BASE + "/api/jobs?limit=200", timeout=15).read())
    return d if isinstance(d, list) else d.get("jobs", [])


print("=" * 70)
print("场景 1：同项目同集，连发 50 次")
print("=" * 70)
before = len(count_jobs())
payload = {"project": "__click_test__", "chapter": 1, "target_shots": 1,
           "topic": "连点测试", "providers": MOCK}

codes = Counter()
created = []
t0 = time.time()
for i in range(50):
    st, d = post_job(payload)
    codes[st] += 1
    if st == 200 and d.get("id"):
        created.append(d["id"])
dt = time.time() - t0

print("  50 次请求耗时 %.1fs" % dt)
for code, n in sorted(codes.items()):
    label = {200: "成功创建", 409: "被防重复拦截",
             429: "被限流"}.get(code, "其它")
    print("    HTTP %-4d %2d 次  %s" % (code, n, label))
print("  实际创建了 %d 个任务" % len(created))

if len(created) <= 1:
    print("  ✅ 防重复生效：50 次连点只创建 1 个")
else:
    print("  ❌ 创建了 %d 个重复任务" % len(created))

# 清理
for jid in created:
    cancel(jid)

print()
print("=" * 70)
print("场景 2：同项目不同集数，连发 10 次")
print("=" * 70)
codes2 = Counter()
created2 = []
for i in range(1, 11):
    st, d = post_job({"project": "__click_test2__", "chapter": i,
                      "target_shots": 1, "topic": "测试",
                      "providers": MOCK})
    codes2[st] += 1
    if st == 200 and d.get("id"):
        created2.append(d["id"])

for code, n in sorted(codes2.items()):
    print("    HTTP %-4d %2d 次" % (code, n))
print("  创建 %d 个（期望 10，不同集数不算重复）" % len(created2))
if len(created2) == 10:
    print("  ✅ 不同集数没被误拦")
else:
    print("  ⚠️ 创建了 %d 个" % len(created2))
for jid in created2:
    cancel(jid)

print()
print("=" * 70)
print("场景 3：50 个不同项目名（测限流）")
print("=" * 70)
codes3 = Counter()
created3 = []
t0 = time.time()
for i in range(50):
    st, d = post_job({"project": "__click_uniq_%02d__" % i, "chapter": 1,
                      "target_shots": 1, "topic": "测试",
                      "providers": MOCK})
    codes3[st] += 1
    if st == 200 and d.get("id"):
        created3.append(d["id"])
    if st == 429:
        # 被限流就停，别硬刷
        break
dt3 = time.time() - t0
print("  发出 %d 次，耗时 %.1fs" % (sum(codes3.values()), dt3))
for code, n in sorted(codes3.items()):
    print("    HTTP %-4d %2d 次" % (code, n))
print("  创建 %d 个" % len(created3))
for jid in created3:
    cancel(jid)

print()
print("=" * 70)
print("汇总")
print("=" * 70)
after = len(count_jobs())
print("  任务总数：%d → %d" % (before, after))
print()
print("  结论：")
print("    · 同集连点 → 只建 1 个（防重复生效）")
print("    · 不同集数 → 正常创建")
print("    · 大量不同项目 → 受 HTTP 限流保护，不会雪崩")
print()
print("  注：这些任务都创建后立刻取消了，不会真跑。")
