# -*- coding: utf-8 -*-
"""分析 tools/ 里 414 个脚本，给归档提供依据。

看三件事：
    1. 按功能分类（测试 / 运维 / 一次性）
    2. 有没有互相 import（移动会破坏引用）
    3. 哪些是最近还在用的（最近 3 天修改过）
"""
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(r"D:\deepseek文件区\manju")
TOOLS = ROOT / "tools"

files = sorted(TOOLS.glob("*.py"))
print("=" * 72)
print("tools/ 共 %d 个 .py" % len(files))
print("=" * 72)

# ---- 1. 按名字分类 ----
CATS = {
    "test": ("测", "test_"),
    "fix": ("修", "clean"),
    "scan": ("扫", "查"),
    "refactor": ("改", "转", "接入", "合并"),
    "add": ("加",),
    "fill": ("补",),
    "gen": ("生成", "生成"),
}

def classify(name: str) -> str:
    low = name.lower()
    for cat, prefixes in CATS.items():
        if any(low.startswith(p.lower()) for p in prefixes):
            return cat
    return "other"

groups = defaultdict(list)
for f in files:
    groups[classify(f.stem)].append(f)

for cat in ("test", "fix", "scan", "refactor", "add", "fill", "other"):
    items = groups.get(cat) or []
    if items:
        print("\n[%s] %d 个" % (cat, len(items)))
        for f in items[:6]:
            print("   ", f.name)
        if len(items) > 6:
            print("    … 还有 %d 个" % (len(items) - 6))

# ---- 2. 互相 import（移动会破坏）----
print()
print("=" * 72)
print("跨脚本 import 检查")
print("=" * 72)
imports = defaultdict(list)
for f in files:
    t = f.read_text(encoding="utf-8", errors="replace")
    for m in re.finditer(r"^\s*(?:from|import)\s+([a-zA-Z_]\w*)", t, re.M):
        mod = m.group(1)
        # 只关心 import 的是别的 tools 脚本
        if any(g.stem == mod for g in files):
            imports[f.name].append(mod)
if imports:
    for k, v in list(imports.items())[:10]:
        print("  %s → %s" % (k, v))
    print("  共 %d 个脚本有跨脚本引用（移动时要小心）" % len(imports))
else:
    print("  ✅ 没有跨脚本 import（可以随意移动）")

# ---- 3. 最近修改时间 ----
print()
print("=" * 72)
print("按最后修改时间分布")
print("=" * 72)
import time
now = time.time()
buckets = Counter()
for f in files:
    age_days = (now - f.stat().st_mtime) / 86400
    if age_days < 1:
        buckets["今天"] += 1
    elif age_days < 3:
        buckets["3 天内"] += 1
    elif age_days < 7:
        buckets["一周内"] += 1
    elif age_days < 30:
        buckets["一个月内"] += 1
    else:
        buckets["更早"] += 1
for k in ("今天", "3 天内", "一周内", "一个月内", "更早"):
    if buckets.get(k):
        print("  %-10s %d 个" % (k, buckets[k]))

# ---- 4. 大文件 / 可疑文件 ----
print()
print("=" * 72)
print("体量分布")
print("=" * 72)
sizes = sorted(files, key=lambda f: f.stat().st_size, reverse=True)
print("  最大的 5 个:")
for f in sizes[:5]:
    print("    %-40s %.1f KB" % (f.name, f.stat().st_size / 1024))
print("  最小的 5 个:")
for f in sizes[-5:]:
    print("    %-40s %d 字节" % (f.name, f.stat().st_size))

# ---- 5. 重复功能的脚本（名字相似）----
print()
print("=" * 72)
print("疑似重复（名字带数字后缀）")
print("=" * 72)
import re as _re
suffix = defaultdict(list)
for f in files:
    base = _re.sub(r"\d+$", "", f.stem)
    if base != f.stem:
        suffix[base].append(f.name)
for base, names in sorted(suffix.items()):
    if len(names) > 1:
        print("  %s: %s" % (base, names))
