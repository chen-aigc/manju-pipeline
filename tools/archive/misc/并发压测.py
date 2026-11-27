# -*- coding: utf-8 -*-
"""并发压测：同时打各个接口，看会不会出 500 或数据异常。

为什么要压：
    单线程顺序调用永远暴露不出竞态。
    真正的问题是「A 在遍历注册表，B 在重建」「两个请求同时读改写同一个 json」
    这类只在并发下才出现的 —— 顺序测试永远测不出来。

压测组合：
    1. 只读接口并发（health / plugins / stats / projects / usage / audit）
       —— 验证全局注册表、缓存、数据库连接的线程安全
    2. 混入写操作（提交任务、取消）
       —— 验证文件锁、JSON 存储的并发
    3. 同一个接口短时间内打 100 次
       —— 验证限流不会误伤、连接池不复用出问题
"""
import json
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8")
BASE = "http://127.0.0.1:8501"

results = Counter()
errors = []
lock = threading.Lock()


def call(path, method="GET", body=None, timeout=25):
    # 注意：不要在���里再 quote 一次。
    # READ_PATHS 里的中文已经 quote 过了，再编码会把 %E6 变成 %25E6 → 404。
    url = BASE + path
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        url, data=data, method=method,
        headers={"Content-Type": "application/json"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            dt = time.time() - t0
            with lock:
                results["%s %d" % (method, r.status)] += 1
            return r.status, raw, dt
    except urllib.error.HTTPError as e:
        dt = time.time() - t0
        raw = e.read()
        with lock:
            results["%s %d" % (method, e.code)] += 1
            if e.code >= 500:
                errors.append((path, e.code, raw[:200].decode("utf-8", "replace")))
        return e.code, raw, dt
    except Exception as e:  # noqa: BLE001
        with lock:
            results["EXC"] += 1
            errors.append((path, "EXC", repr(e)[:150]))
        return 0, b"", time.time() - t0


NAME = urllib.parse.quote("断剑月白", safe="")

# 只读接口
READ_PATHS = [
    "/api/health",
    "/api/stats",
    "/api/projects",
    "/api/plugins",
    "/api/capabilities",
    "/api/usage",
    "/api/spend",
    "/api/resources",
    "/api/trash",
    "/api/users",
    "/api/settings",
    "/api/style",
    "/api/gpu",
    "/api/alerts",
    "/api/3d/scenes",
    "/api/radio/schema",
    "/api/radio/providers",
    "/api/jobs",
    "/api/jobs/queue",
    "/api/projects/%s/1" % NAME,
    "/api/projects/%s/1/story" % NAME,
    "/api/audit/%s/1" % NAME,
    "/api/logs/%s" % NAME,
    "/api/memory/%s" % NAME,
    "/api/assets/%s/1" % NAME,
    "/api/versions/%s/1" % NAME,
    "/api/snapshots/%s" % NAME,
]


def worker(paths, rounds, tag):
    for _ in range(rounds):
        for p in paths:
            call(p)


# 先等一会儿，确保上一次测试的限流窗口已过
print("（等待 65 秒让限流窗口过期…）")
time.sleep(65)

print("=" * 72)
print("1. 只读接口并发（10 线程 × 每线程跑 2 轮全部接口）")
print("=" * 72)
t0 = time.time()
threads = [threading.Thread(target=worker, args=(READ_PATHS, 2, "r%d" % i))
           for i in range(10)]
for t in threads:
    t.start()
for t in threads:
    t.join()
dt = time.time() - t0
total = sum(results.values())
print("  总请求: %d  耗时 %.1fs  平均 %.0f req/s" % (total, dt, total / dt))
for k, v in sorted(results.items()):
    print("    %-10s %d" % (k, v))

print()
print("=" * 72)
print("2. 同一接口连打（plugins × 100，验证注册表）")
print("=" * 72)
before = sum(results.values())
threads = [threading.Thread(target=lambda: [call("/api/plugins") for _ in range(20)])
           for _ in range(5)]
for t in threads:
    t.start()
for t in threads:
    t.join()
print("  发出 100 次，结果分布:")
for k, v in sorted(results.items()):
    print("    %-10s %d" % (k, v))

print()
print("=" * 72)
print("3. 并发写（提交 + 取消 5 个任务）")
print("=" * 72)
job_ids = []


def submit_one(i):
    st, raw, _ = call("/api/jobs", "POST",
                      {"project": "__conc_test_%d__" % i, "chapter": 1,
                       "target_shots": 1})
    if st == 200:
        try:
            jid = json.loads(raw).get("id")
            if jid:
                with lock:
                    job_ids.append(jid)
        except Exception:  # noqa: BLE001
            pass


threads = [threading.Thread(target=submit_one, args=(i,)) for i in range(5)]
for t in threads:
    t.start()
for t in threads:
    t.join()
print("  创建成功: %d 个" % len(job_ids))

# 立刻全取消
for jid in job_ids:
    call("/api/jobs/%s/cancel" % jid, "POST", {})


print()
print("=" * 72)
print("4. 并发读同一个 JSON（memory × 60）")
print("=" * 72)
threads = [threading.Thread(
    target=lambda: [call("/api/memory/%s" % NAME) for _ in range(12)])
    for _ in range(5)]
for t in threads:
    t.start()
for t in threads:
    t.join()

print()
print("=" * 72)
print("汇总")
print("=" * 72)
for k, v in sorted(results.items()):
    print("  %-12s %d" % (k, v))
print()
if errors:
    print("❌ 发现问题 %d 个：" % len(errors))
    for p, code, msg in errors[:10]:
        print("  %s → %s  %s" % (p, code, msg))
else:
    print("✅ 没有 5xx、没有异常")
