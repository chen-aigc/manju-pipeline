# -*- coding: utf-8 -*-
"""用 Edge headless 截图 3D 和电台页面，检查渲染。"""
import os
import subprocess
import sys
import time

sys.stdout.reconfigure(encoding='utf-8')

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
OUT = r"D:\deepseek文件区\manju\架构图\截图"
os.makedirs(OUT, exist_ok=True)

BASE = "http://127.0.0.1:8501"

# 直接用 URL hash 或 JS 切页不可行（hashchange 不一定触发）
# 改用注入 JS 的方式：先用 headless 打开首页，再执行脚本切页
# 但 Edge headless 的 --screenshot 不支持执行 JS

# 方案：加个 query 参数让前端自动切页
# 先检查前端是否支持 ?view=xxx
print("检查前端是否支持 URL 参数切页...")

# 直接测试：用 --dump-dom 看页面是否正常加载
print()
print("测试页面能否正常加载:")

proc = subprocess.run(
    [EDGE, "--headless", "--disable-gpu", "--dump-dom",
     "--virtual-time-budget=5000",
     BASE + "/"],
    capture_output=True, text=True, encoding="utf-8", errors="replace",
    timeout=60)

html = proc.stdout or ""
print("  页面长度: %d 字符" % len(html))
print("  含 view-ext3d:", "view-ext3d" in html)
print("  含 view-radio:", "view-radio" in html)
print("  含 initExt3D:", "initExt3D" in html)

# 检查是否有 JS 错误痕迹
for kw in ("Uncaught", "ReferenceError", "TypeError"):
    if kw in html:
        print("  ⚠️ 发现 %s" % kw)

print()
print("完成")
