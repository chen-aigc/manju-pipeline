# -*- coding: utf-8 -*-
"""修 render() 注释的格式瑕疵。

上一步自动生成时，把文件头部第一行「素材页：每一镜的...」直接套进
「渲染%s页：」模板，结果变成：
    渲染素材页：每一镜的图片 / 视频 / 音频在不在…页：
                                                      ^^^ 重复

这里把已经生成的注释重写成干净的版本：
    渲染素材页：每一镜的图片 / 视频 / 音频在不在、有几版、能不能换
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

VIEWS = Path(r"D:\deepseek文件区\manju\src\manju\web\static\app\js\views")

print("=" * 70)
print("修正 render() 注释")
print("=" * 70)

fixed = 0
for f in sorted(VIEWS.glob("*.js")):
    lines = f.read_text(encoding="utf-8").split("\n")

    # 找 export function render 和它上面那行注释
    target = None
    for i, ln in enumerate(lines):
        if re.match(r"^export\s+(?:async\s+)?function\s+render\s*\(", ln):
            target = i
            break
    if target is None:
        continue

    prev_idx = target - 1
    if prev_idx < 0:
        continue
    prev = lines[prev_idx]
    if not prev.strip().startswith("//"):
        continue

    # 从文件头部说明里拿第一句（去掉结尾的标点）
    head = "\n".join(lines[:25])
    m = re.search(r"/\*\*\s*\n\s*\*\s*(.+)", head)
    if not m:
        continue
    title = m.group(1).strip().rstrip("。.！!？?：:")

    new_line = "// 渲染 %s" % title
    if new_line != prev:
        lines[prev_idx] = new_line
        f.write_text("\n".join(lines), encoding="utf-8")
        fixed += 1
        print("  ✅ %-16s %s" % (f.name, new_line))

print()
print("  修正了 %d 个" % fixed)

# 语法检查
import subprocess
bad = []
for f in sorted(VIEWS.glob("*.js")):
    r = subprocess.run(["node", "--check", str(f)], capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        bad.append(f.name)
print("  ✅ 18 个视图语法全部通过" if not bad else "  ❌ 失败: %s" % bad)
