# -*- coding: utf-8 -*-
"""测试并发竞争和异常恢复。"""
import json
import sys
import threading
import time
import urllib.error
import urllib.request

sys.stdout.reconfigure(encoding='utf-8')

BASE = "http://127.0.0.1:8501"
TOK = None


def http(method, path, data=None, timeout=30):
    h = {"Content-Type": "application/json"}
    body = json.dumps(data, ensure_ascii=False).encode("utf-8") if data else None
    if TOK:
        h["Authorization"] = "Bearer " + TOK
    req = urllib.request.Request(BASE + path, data=body, method=method,
                                 headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:300]
    except Exception as e:
        return 0, repr(e)


def test_concurrent_reads():
    """并发读同一接口。"""
    print("=" * 66)
    print("测试 8a：并发读（20 线程同时读 /api/projects）")
    print("=" * 66)

    results = []
    lock = threading.Lock()

    def worker():
        st, _ = http("GET", "/api/projects", timeout=10)
        with lock:
            results.append(st)

    ths = [threading.Thread(target=worker) for _ in range(20)]
    t0 = time.time()
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    elapsed = time.time() - t0

    from collections import Counter
    c = Counter(results)
    print("  耗时 %.2f 秒" % elapsed)
    print("  结果分布:", dict(c))
    if c.get(200, 0) == 20:
        print("  ✅ 全部成功")
    else:
        print("  ❌ 有失败: %s" % dict(c))


def test_concurrent_writes():
    """并发写同一资源（测试竞态）。"""
    print()
    print("=" * 66)
    print("测试 8b：并发写（10 线程同时改告警配置）")
    print("=" * 66)

    results = []
    lock = threading.Lock()

    def worker(i):
        st, _ = http("POST", "/api/alerts/config",
                     {"min_level": ["info", "warn", "error"][i % 3]},
                     timeout=10)
        with lock:
            results.append(st)

    ths = [threading.Thread(target=worker, args=(i,)) for i in range(10)]
    for t in ths:
        t.start()
    for t in ths:
        t.join()

    from collections import Counter
    c = Counter(results)
    print("  结果分布:", dict(c))
    if c.get(200, 0) == 10:
        print("  ✅ 全部成功（无竞态错误）")
    else:
        print("  ⚠️ 部分失败: %s" % dict(c))


def test_concurrent_task_submit():
    """并发提交任务。"""
    print()
    print("=" * 66)
    print("测试 8c：并发提交（5 线程同时提交任务）")
    print("=" * 66)

    results = []
    lock = threading.Lock()

    def worker(i):
        st, body = http("POST", "/api/jobs",
                        {"project": "ConcurrentTest%d" % i,
                         "chapter": 1, "target_shots": 1,
                         "stages": ["nonexistent"]},
                        timeout=15)
        with lock:
            results.append((st, body[:60]))

    ths = [threading.Thread(target=worker, args=(i,)) for i in range(5)]
    for t in ths:
        t.start()
    for t in ths:
        t.join()

    from collections import Counter
    c = Counter(r[0] for r in results)
    print("  结果分布:", dict(c))
    if c.get(200, 0) == 5:
        print("  ✅ 全部提交成功")
    else:
        print("  ⚠️ 部分失败")
        for r in results:
            if r[0] != 200:
                print("    %s: %s" % r)


def test_bad_input():
    """非法输入测试。"""
    print()
    print("=" * 66)
    print("测试 8d：非法输入")
    print("=" * 66)

    cases = [
        ("空 JSON", "POST", "/api/jobs", {}),
        ("缺字段", "POST", "/api/jobs", {"project": ""}),
        ("非法项目名", "POST", "/api/jobs", {"project": "a/b"}),
        ("超长集数", "POST", "/api/jobs",
         {"project": "X", "chapter": 1, "count": 999}),
        ("非法优先级", "POST", "/api/jobs",
         {"project": "X", "priority": "invalid"}),
        ("不存在的项目", "GET", "/api/projects/NOTEXIST", None),
        ("不存在的集", "GET", "/api/projects/NOTEXIST/99", None),
        ("非法版本", "POST", "/api/rollback/check",
         {"kind": "unknown"}),
    ]

    for name, method, path, data in cases:
        st, body = http(method, path, data, timeout=10)
        # 400/404/409/422 都是合理拒绝
        ok = st in (400, 404, 409, 422)
        mark = "✅" if ok else ("⚠️" if st == 200 else "❌")
        print("  %s %-16s %s %s" % (mark, name, st, body[:60].replace("\n", " ")))


def test_restart_recovery():
    """检查重启后的状态恢复。"""
    print()
    print("=" * 66)
    print("测试 8e：重启恢复（stale 任务处理）")
    print("=" * 66)

    st, body = http("GET", "/api/jobs?limit=50")
    if st != 200:
        print("  获取任务失败")
        return
    jobs = json.loads(body)
    from collections import Counter
    c = Counter(j.get("status") for j in jobs)
    print("  任务状态分布:", dict(c))
    stale = [j for j in jobs if j.get("status") == "stale"]
    if stale:
        print("  ✅ 发现 %d 个 stale 任务（重启后被标记）" % len(stale))
        for j in stale[:3]:
            print("    %s: %s" % (j["project"], j.get("error", "")[:40]))
    else:
        print("  （没有 stale 任务）")


def main():
    global TOK
    st, body = http("POST", "/api/auth/login",
                    {"username": "admin", "password": "_3faij-45Ks3L63-9h"})
    if st != 200:
        print("登录失败：", st, body)
        return
    TOK = json.loads(body)["token"]

    test_concurrent_reads()
    test_concurrent_writes()
    test_concurrent_task_submit()
    test_bad_input()
    test_restart_recovery()


if __name__ == "__main__":
    main()
