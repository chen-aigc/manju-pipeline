# -*- coding: utf-8 -*-
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")

r = urllib.request.urlopen(
    "http://127.0.0.1:8599/static/app/js/views/home.js", timeout=10)
body = r.read().decode("utf-8")

print("=== 完整 home.js（服务器实际返回的）===")
print("大小: %.1f KB  行数: %d" % (len(body) / 1024, len(body.split(chr(10)))))
print()

# 找任务表格调用
i = body.find("任务（")
if i > 0:
    print("=== 从「任务（」开始 ===")
    print(body[i - 200:i + 900])
else:
    print("找不到「任务（」")
