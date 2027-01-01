# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""收尾修 3：把 routers 里指向 manju 顶层模块的「两点导入」全部改成三点。

哪些要改：
    server.py 在 web/ 下时写 `from .. import memory` = manju.memory
    （manju/memory.py 是顶层模块）。
    搬进 web/routers/ 之后，`from .. import memory` = manju.web.memory —— 不存在。
    → 要 `from ... import memory`。

同理要修的还有：
    `from ..core` / `from ..plugins` 之类已在前面修过，
    但「from .. import X」这种写法（X 是顶层模块名）漏了。

做法：
    扫每个 router，凡是 `from .. import <名字>` 且 <名字> 是 manju 下的顶层模块
    （src/manju/<名字>.py 或 src/manju/<名字>/ 存在），改成三个点。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju_refactor")
SRC = R / "src" / "manju"
ROUTERS = SRC / "web" / "routers"

# manju 下的顶层模块名
top_level = set()
for p in SRC.iterdir():
    if p.suffix == ".py" and p.stem not in ("__init__",):
        top_level.add(p.stem)
    elif p.is_dir() and (p / "__init__.py").exists():
        top_level.add(p.name)

print("  manju 顶层模块: %s" % ", ".join(sorted(top_level)))
print()

fixed = 0
for p in sorted(ROUTERS.glob("*.py")):
    t = p.read_text(encoding="utf-8")
    orig = t
    for mod in sorted(top_level):
        old = "from .. import %s" % mod
        new = "from ... import %s" % mod
        if old in t:
            t = t.replace(old, new)
    if t != orig:
        p.write_text(t, encoding="utf-8")
        n = sum(1 for a, b in zip(orig.split("\n"), t.split("\n")) if a != b)
        print("  ✅ %-14s 修 %d 行" % (p.name, n))
        fixed += n
print("  合计 %d 行" % fixed)

# 回读：还有没有 from .. import <top_level>
print()
bad = []
for p in sorted(ROUTERS.glob("*.py")):
    for i, l in enumerate(p.read_text(encoding="utf-8").split("\n"), 1):
        for mod in top_level:
            if l.strip() == "from .. import %s" % mod:
                bad.append((p.name, i, l.strip()))
if bad:
    for b in bad:
        print("  ⚠️ %s:%d %s" % b)
else:
    print("  ✅ 没有残留的两点顶层导入")
