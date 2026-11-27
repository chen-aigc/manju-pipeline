# -*- coding: utf-8 -*-
"""清理安全测试烧钱时产生的残留。

清两样：
    1. projects/X/  —— 那 117 个文件、72.5 MB 是测试触发的真实出图
    2. _jobs.json 里 6 个「X 第1集」任务 —— 全是测试产生的假任务

原则：
    · 不直接删，移到 _trash（和系统自己的回收站逻辑一致，可恢复）
    · 只动 project=X 的东西，不碰「断剑月白」
"""
import json
import shutil
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\deepseek文件区\manju")
PROJ = ROOT / "projects"
TRASH = PROJ / "_trash"

# ---------- 1. 移走 projects/X ----------
print("=== 1. projects/X ===")
X = PROJ / "X"
if X.exists():
    n_files = len(list(X.rglob("*")))
    sz = sum(f.stat().st_size for f in X.rglob("*") if f.is_file())
    print("  找到: %d 个条目, %.1f MB" % (n_files, sz / 1e6))

    stamp = time.strftime("%Y%m%d_%H%M%S")
    dst = TRASH / ("%s_costfix_安全测试残留X" % stamp)
    TRASH.mkdir(parents=True, exist_ok=True)
    shutil.move(str(X), str(dst))
    print("  ✅ 已移到回收站: %s" % dst.name)
else:
    print("  ✅ 不存在，无需处理")

# ---------- 2. 清任务 ----------
print()
print("=== 2. _jobs.json ===")
JF = PROJ / "_jobs.json"
raw = JF.read_text(encoding="utf-8")
data = json.loads(raw)
is_list = isinstance(data, list)
jobs = data if is_list else data.get("jobs", [])

print("  清理前: %d 个任务" % len(jobs))
before = len(jobs)

kept = [j for j in jobs if (j.get("project") or "") != "X"]
removed = [j for j in jobs if (j.get("project") or "") == "X"]

for j in removed:
    print("    删除: %-12s %-14s %s" % (j.get("id"), j.get("status"),
                                       j.get("title")))

# 备份
bak = JF.with_suffix(".json.costfix_bak")
shutil.copy2(str(JF), str(bak))
print("  已备份: %s" % bak.name)

if is_list:
    new_data = kept
else:
    data["jobs"] = kept
    new_data = data

JF.write_text(json.dumps(new_data, ensure_ascii=False, indent=2),
              encoding="utf-8")
print("  清理后: %d 个任务（删了 %d 个）" % (len(kept), len(removed)))

# ---------- 3. 复查 ----------
print()
print("=== 3. 复查 ===")
print("  projects/X 还在吗:", (PROJ / "X").exists())
d2 = json.loads(JF.read_text(encoding="utf-8"))
j2 = d2 if isinstance(d2, list) else d2.get("jobs", [])
for j in j2:
    print("    保留: %-12s %-8s %s" % (j.get("id"), j.get("status"),
                                       j.get("title")))
