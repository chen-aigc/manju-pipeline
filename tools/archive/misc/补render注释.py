# -*- coding: utf-8 -*-
"""给 17 个页面的 render() 补注释 —— 用文件头部的第一句话。

为什么不统一写「渲染页面」：
    那是废话，每个 render 都渲染页面。
    每个文件顶部都已经写了「这一页是干什么的」，把那一句提炼出来
    放在 render 上面，看代码时不用往回翻。
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

JS = Path(r"D:\deepseek文件区\manju\src\manju\web\static\app\js")
VIEWS = JS / "views"

print("=" * 70)
print("给页面 render() 补注释")
print("=" * 70)

done = 0
skip = 0

for f in sorted(VIEWS.glob("*.js")):
    lines = f.read_text(encoding="utf-8").split("\n")

    # 1. 从文件头部的说明块里提炼一句
    head = "\n".join(lines[:20])
    m = re.search(r"/\*\*\s*\n\s*\*\s*(.+)", head)
    title = ""
    if m:
        title = m.group(1).strip()
        # 去掉末尾的标点
        title = title.rstrip("。.！!？?")
    if not title:
        title = f.stem

    # 2. 找 export async function render
    target = None
    for i, ln in enumerate(lines):
        if re.match(r"^export\s+(?:async\s+)?function\s+render\s*\(", ln):
            target = i
            break
    if target is None:
        print("  ⚠️ %s 没有 render" % f.name)
        continue

    # 3. 已经有紧邻注释就跳过
    prev = lines[target - 1].strip() if target > 0 else ""
    if prev.startswith("//") or prev.startswith("*") or prev.startswith("/*"):
        skip += 1
        continue

    note = "渲染%s页：" % title if not title.startswith(("渲染", "页面")) else title
    # 避免出现「渲染渲染」
    if note.startswith("渲染渲染"):
        note = note[2:]

    lines.insert(target, "// %s" % note)
    f.write_text("\n".join(lines), encoding="utf-8")
    done += 1
    print("  ✅ %-16s %s" % (f.name, note))

print()
print("  补了 %d 个，跳过 %d 个" % (done, skip))

# 语法检查
import subprocess
bad = []
for f in sorted(VIEWS.glob("*.js")):
    r = subprocess.run(["node", "--check", str(f)], capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        bad.append((f.name, (r.stderr or "")[:150]))
if bad:
    for name, err in bad:
        print("  ❌ %s: %s" % (name, err))
else:
    print("  ✅ 18 个视图语法全部通过")
