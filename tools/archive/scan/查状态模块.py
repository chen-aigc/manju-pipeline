# -*- coding: utf-8 -*-
"""检查状态模块的持久化 + 缓存策略。"""
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')

BASE = r'D:\deepseek文件区\manju\src\manju'

TARGETS = [
    ("core/auth.py", "auth", "_users.json"),
    ("core/alerting.py", "alerts", "_alerts.json"),
    ("core/spend.py", "spend", "_spend.json"),
    ("core/resources.py", "resources", "_resources.json"),
    ("core/trash.py", "trash", "_trash/"),
    ("core/rollback_policy.py", "policy", "_rollback_policy.json"),
    ("core/versioning.py", "versions", "各集目录"),
    ("web/jobs.py", "manager", "_jobs.json"),
]

print("=" * 76)
print("状态模块缓存策略审查")
print("=" * 76)
print()

for rel, name, store in TARGETS:
    path = os.path.join(BASE, rel)
    if not os.path.exists(path):
        print("  %-24s （文件不存在）" % rel)
        continue
    src = open(path, encoding='utf-8').read()
    lines = len(src.splitlines())

    # 检测模式
    has_load = bool(re.search(r'def _?load\w*\(', src))
    has_save = bool(re.search(r'def _?(save|_save\w*)\w*\(', src))
    load_called_at_init = bool(re.search(r'__init__[^}]*?_?load\w*\(\)',
                                        src, re.S))
    has_lock = 'Lock()' in src or 'RLock()' in src

    # 检测是否每次都读文件
    reads_always = bool(re.search(r'def \w+\([^)]*\):\s*\n(?:.*\n)*?\s*'
                                 r'json\.loads\([^)]*read_text', src))

    print("  %-24s (%s)" % (rel, name))
    print("    %4d 行  store=%-22s lock=%s" % (lines, store, has_lock))
    print("      _load: %-5s  _save: %-5s  init 时加载: %-5s"
          % (has_load, has_save, load_called_at_init))
    print("      每次读文件: %s" % ("是" if reads_always else "否（缓存）"))
    print()
