# -*- coding: utf-8 -*-
"""摸清 job 相关接口的返回结构，照着这个写页面。"""
import json
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
BASE = "http://127.0.0.1:8599"


def get(path):
    r = urllib.request.urlopen(BASE + path, timeout=20)
    return json.loads(r.read().decode())


# 先拿到一个任务 id
jobs = get("/api/jobs")
jlist = jobs if isinstance(jobs, list) else (jobs.get("jobs") or [])
print("任务数:", len(jlist))
if not jlist:
    sys.exit(0)

jid = jlist[0]["id"]
print("样例 job_id:", jid)
print()

for path in (
    "/api/jobs/" + jid,
    "/api/jobs/" + jid + "/progress",
    "/api/jobs/" + jid + "/progress/summary",
    "/api/jobs/queue",
    "/api/progress/all",
    "/api/logs",
):
    print("=" * 70)
    print(path)
    print("=" * 70)
    try:
        d = get(path)
        s = json.dumps(d, ensure_ascii=False, indent=2)
        print(s[:1800])
        if len(s) > 1800:
            print("... (共 %d 字符)" % len(s))
    except Exception as e:
        print("ERR:", str(e)[:200])
    print()
