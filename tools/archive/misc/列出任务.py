# -*- coding: utf-8 -*-
"""列出所有任务，看看哪些是测试垃圾。"""
import json
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")

r = urllib.request.urlopen("http://127.0.0.1:8599/api/jobs", timeout=15)
j = json.loads(r.read().decode())
lst = j if isinstance(j, list) else (j.get("jobs") or [])

print("共 %d 条任务" % len(lst))
print()
print("%-12s %-28s %-8s %-9s %-9s %-20s" % (
    "ID", "标题", "阶段", "状态", "进度", "创建时间"))
print("-" * 95)

for t in lst:
    prog = t.get("progress") or {}
    print("%-12s %-28s %-8s %-9s %-9s %-20s" % (
        str(t.get("id"))[:12],
        str(t.get("title"))[:26],
        str(t.get("stage"))[:8],
        str(t.get("status"))[:9],
        "%s/%s" % (prog.get("done", "?"), prog.get("total", "?")),
        str(t.get("created_at"))[:19],
    ))

print()
print("=== 项目分布 ===")
from collections import Counter
c = Counter(str(t.get("project")) for t in lst)
for name, n in c.most_common():
    print("  %-30s %d 条" % (name, n))
