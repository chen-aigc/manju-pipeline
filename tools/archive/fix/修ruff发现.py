# -*- coding: utf-8 -*-
"""修 ruff 扫出来的两个真 bug。

1. server.py:2949-2966 —— 一段孤立的死代码
   位置在 export_project_info 的 return 之后，内容是 retry_failed 的旧副本。
   它永远不会执行，但里面用了未定义的 chapter；而且说明之前某次编辑把
   函数体粘错了位置。删掉。

2. server.py:2685 —— snapshots_restore 里用了不存在的 chapter
   函数签名是 (name, snapshot_dir, payload)，没有 chapter。
   一调这个接口就 NameError → 500。chapter 应该从 payload 里取。
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\src\manju\web\server.py")
t = P.read_text(encoding="utf-8")
lines = t.split("\n")

# ---------- 1. 删死代码 ----------
# 定位：export_project_info 的 return 结束的 } 之后，到 retry_failed 的 @app 之前
start = None
end = None
for i, ln in enumerate(lines):
    if ln.strip() == '"""把出错项的状态清掉，重新跑一轮（只补缺的）。"""' and start is None:
        start = i
    if start is not None and ln.startswith('@app.post("/api/projects/{name}/{chapter}/retry")'):
        end = i
        break

if start is not None and end is not None:
    dead = lines[start:end]
    print("=== 1. 死代码 ===")
    print("  位于第 %d ~ %d 行，共 %d 行" % (start + 1, end, len(dead)))
    print("  内容预览:")
    for ln in dead[:4]:
        print("    " + ln[:70])
    print("    ...")

    # 确认这段确实在 return 之后（前一个非空行是 }）
    k = start - 1
    while k >= 0 and not lines[k].strip():
        k -= 1
    print("  上一行: %r" % lines[k].strip()[:60])

    # 删除（连带后面的空行处理：保留两个空行分隔）
    del lines[start:end]
    print("  ✅ 已删除")
else:
    print("=== 1. 死代码 ===")
    print("  ⚠️ 没定位到（可能已修）")

# ---------- 2. 修 snapshots_restore 的 chapter ----------
t2 = "\n".join(lines)
OLD2 = """    ps = ProjectSnapshots(_proj_dir(name))
    manifest = ps.get(snapshot_dir)
    ch_dir = _chapter_dir(name, chapter) if isinstance(chapter, int) else None"""
NEW2 = """    ps = ProjectSnapshots(_proj_dir(name))
    manifest = ps.get(snapshot_dir)
    # 这个接口的路径里没有 {chapter}，chapter 只能从请求体里拿。
    # 之前这里直接用了一个不存在的 chapter 变量，一调就 NameError → 500。
    chapter = (payload or {}).get("chapter")
    ch_dir = _chapter_dir(name, chapter) if isinstance(chapter, int) else None"""

print()
print("=== 2. snapshots_restore ===")
if OLD2 in t2:
    t2 = t2.replace(OLD2, NEW2, 1)
    print("  ✅ 已修：chapter 从 payload 取")
else:
    print("  ⚠️ 没匹配到")

P.write_text(t2, encoding="utf-8")
print()
print("  文件: %d 行（原 %d 行）" % (t2.count("\n") + 1, t.count("\n") + 1))
