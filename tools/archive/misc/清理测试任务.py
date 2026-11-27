# -*- coding: utf-8 -*-
"""清理测试任务，保留指定项目的任务。

为什么不直接删 jobs 目录：
    任务记录可能在 jobs.py 的内存里也有一份，
    直接删文件会导致「文件没了但内存里还有」，刷新又冒出来。
    先看 jobs.py 提供了什么接口，再决定走哪条路。
"""
import json
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")

BASE = "http://127.0.0.1:8599"
KEEP = {"断剑月白"}


def jobs():
    r = urllib.request.urlopen(BASE + "/api/jobs", timeout=15)
    j = json.loads(r.read().decode())
    return j if isinstance(j, list) else (j.get("jobs") or [])


def try_delete(job_id):
    """试几种可能的删除接口。"""
    for method, path in (
        ("DELETE", "/api/jobs/" + job_id),
    ):
        try:
            req = urllib.request.Request(BASE + path, method=method)
            r = urllib.request.urlopen(req, timeout=10)
            return True, "HTTP %d" % r.status
        except Exception as e:
            last = str(e)[:80]
    return False, last


def main(dry=True):
    lst = jobs()
    targets = [t for t in lst if str(t.get("project")) not in KEEP]
    print("共 %d 条，要清 %d 条，保留 %d 条" % (
        len(lst), len(targets), len(lst) - len(targets)))
    print()

    if dry:
        print("=== 试运行，不删除。先测一个接口能不能用 ===")
        if targets:
            ok, msg = try_delete(targets[-1]["id"])
            print("  测试删除 %s → %s (%s)" % (targets[-1]["id"][:12], ok, msg))
            if ok:
                print("  接口可用，可以正式删")
            else:
                print("  接口不可用，需要换方式")
        return

    ok_n = 0
    for t in targets:
        ok, msg = try_delete(t["id"])
        if ok:
            ok_n += 1
        else:
            print("  ❌ %s (%s): %s" % (t["id"][:12], t.get("title", "")[:20], msg))
    print("\n删除成功 %d / %d" % (ok_n, len(targets)))


if __name__ == "__main__":
    main(dry=("--dry" in sys.argv))
