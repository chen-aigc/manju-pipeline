# -*- coding: utf-8 -*-
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")

r = urllib.request.urlopen(
    "http://127.0.0.1:8599/static/app/js/views/home.js", timeout=10)
body = r.read().decode("utf-8")
print("服务器上的 home.js: %.1f KB" % (len(body) / 1024))
print()

for kw in ("阶段", "statusText", "providers", "key: 'stage'"):
    print("  %-16s %s" % (kw, "OK" if kw in body else "MISSING"))

print()
i = body.find("body.push(table(")
if i > 0:
    print("=== table 调用 ===")
    print(body[i:i + 700])
