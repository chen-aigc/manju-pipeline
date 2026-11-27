# -*- coding: utf-8 -*-
"""修复 monitor.js 里 bar 名字冲突。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

p = Path(r"D:\deepseek文件区\manju\src\manju\web\static\app\js\views\monitor.js")
t = p.read_text(encoding="utf-8")

t = t.replace(
    "const bar = el('div', { class: 'panel' });",
    "const barPanel = el('div', { class: 'panel' });")
t = t.replace("    bar,\n", "    barPanel,\n")
t = t.replace("function bar(pct, color) {", "function progressBar(pct, color) {")
t = t.replace("        bar(gpu.mem_pct,", "        progressBar(gpu.mem_pct,")

p.write_text(t, encoding="utf-8")

print("已改名")
for kw in ("barPanel", "progressBar", "const bar "):
    print("  %-14s %d 处" % (kw, t.count(kw)))
