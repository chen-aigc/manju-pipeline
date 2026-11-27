# -*- coding: utf-8 -*-
"""核对架构文档里的模块行数。"""
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')

SRC = r'D:\deepseek文件区\manju\src\manju'

# 文档声明的（约数）
CLAIMED = {
    "core/orchestrator.py": 1200,
    "core/store.py": 330,
    "core/versioning.py": 570,
    "core/trash.py": 340,
    "core/rollback_guard.py": 400,
    "core/rollback_policy.py": 230,
    "core/auth.py": 640,
    "core/danger.py": 390,
    "core/alerting.py": 420,
    "core/spend.py": 300,
    "core/resources.py": 570,
    "core/ratelimit.py": 300,
    "core/gpu.py": 250,
    "core/consistency.py": 400,
    "core/story_state.py": 350,
    "core/assets_mgr.py": 450,
    "core/validate.py": 150,
    "core/runtime.py": 110,
    "web/server.py": 2400,
    "web/jobs.py": 480,
    "web/static/index.html": 3600,
}

print("=" * 72)
print("%-32s %8s %8s %s" % ("模块", "实际", "文档写", "结论"))
print("=" * 72)

bad = 0
for rel, claimed in CLAIMED.items():
    path = os.path.join(SRC, rel.replace('/', os.sep))
    if not os.path.exists(path):
        print("%-32s %8s %8s ❌ 文件不存在" % (rel, "-", claimed))
        bad += 1
        continue
    try:
        n = len(open(path, encoding='utf-8').read().splitlines())
    except Exception:
        n = 0
    # 允许 ±20% 的误差
    diff = abs(n - claimed) / max(claimed, 1)
    ok = diff <= 0.20
    if not ok:
        bad += 1
    print("%-32s %8d %8d %s" % (rel, n, claimed,
                                "✅" if ok else "❌ 偏差 %.0f%%" % (diff * 100)))

print("=" * 72)
print("问题数:", bad)
