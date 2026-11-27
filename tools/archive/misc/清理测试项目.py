# -*- coding: utf-8 -*-
"""清理测试垃圾项目（走回收站，可撤销）。"""
import shutil
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

from manju.core.trash import trash

PROJECTS = Path(r'D:\deepseek文件区\manju\projects')

# 要保留的
KEEP = {"断剑月白"}

# 要删除的（所有测试垃圾）
to_delete = []
for d in sorted(PROJECTS.iterdir()):
    if not d.is_dir():
        continue
    if d.name.startswith('_'):
        continue        # _trash / _spend.json 等系统目录
    if d.name in KEEP:
        continue
    to_delete.append(d)

print("=" * 70)
print("准备删除 %d 个测试项目" % len(to_delete))
print("=" * 70)
print()

total = 0
for d in to_delete:
    sz = sum(f.stat().st_size for f in d.rglob('*') if f.is_file())
    total += sz
    print("  %-24s %6.1f MB" % (d.name, sz / 1024 / 1024))

print()
print("合计: %.1f MB" % (total / 1024 / 1024))
print()

# 移入回收站
tid = trash.move(to_delete, op="test-cleanup",
                 user="admin", note="清理测试垃圾项目")

if tid:
    print("✅ 已移入回收站")
    print("   回收站 ID: %s" % tid)
    print()
    print("   7 天内可还原：")
    print("   python -c \"import sys;sys.path.insert(0,'src');"
          "from manju.core.trash import trash;print(trash.restore('%s'))\"" % tid)
else:
    print("❌ 移入回收站失败")

print()
print("=" * 70)
print("剩余项目")
print("=" * 70)
for d in sorted(PROJECTS.iterdir()):
    if d.is_dir() and not d.name.startswith('_'):
        sz = sum(f.stat().st_size for f in d.rglob('*') if f.is_file())
        print("  %-24s %6.1f MB" % (d.name, sz / 1024 / 1024))
