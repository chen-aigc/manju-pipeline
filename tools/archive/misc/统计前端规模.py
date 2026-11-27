# -*- coding: utf-8 -*-
"""统计前端 JS 的规模，用来估算重写工作量。"""
import re
import sys
from pathlib import Path

p = Path(sys.argv[1] if len(sys.argv) > 1 else
         r"D:\deepseek文件区\manju\src\manju\web\static\index.html")
t = p.read_text(encoding="utf-8")
m = re.search(r"<script[^>]*>(.*?)</script>", t, re.S)
js = m.group(1) if m else ""

print("JS 行数: %d" % len(js.split("\n")))
print("JS 大小: %.1f KB" % (len(js) / 1024))
print()

funcs = re.findall(r"^\s*(?:async\s+)?function\s+(\w+)", js, re.M)
print("函数数量: %d" % len(funcs))
print("  前 20 个:", ", ".join(funcs[:20]))
print()

apis = re.findall(r"""fetch\(\s*[`'"](/api/[^`'"$]*)""", js)
print("fetch 调用: %d 处" % len(apis))
uniq = sorted(set(a.split("?")[0] for a in apis))
print("不同端点: %d 个" % len(uniq))
for u in uniq[:30]:
    print("   ", u)

# 页面数
views = re.findall(r'id="view-(\w+)"', t)
print()
print("页面数: %d" % len(views))
print("  ", ", ".join(views))

# 事件绑定
ons = re.findall(r"\.onclick\s*=", js)
print()
print("onclick 绑定: %d 处" % len(ons))
adds = re.findall(r"addEventListener\(", js)
print("addEventListener: %d 处" % len(adds))
