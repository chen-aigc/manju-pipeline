# -*- coding: utf-8 -*-
"""导出完整剧本为可读文本。"""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

P = Path(r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\script.json')
d = json.loads(P.read_text(encoding='utf-8'))
shots = d.get('shots') or []

OUT = Path(r'D:\deepseek文件区\manju\剧本_第一章.md')

lines = []
lines.append("# %s" % d.get('title', '未命名'))
lines.append("")
lines.append("共 %d 镜" % len(shots))
lines.append("")
lines.append("---")
lines.append("")

for s in shots:
    idx = s.get('index')
    scene = s.get('scene', '')
    stype = s.get('shot_type', '')
    chars = s.get('characters') or []
    narr = (s.get('narration') or '').strip()
    ip = (s.get('image_prompt') or '').strip()
    dialogues = s.get('dialogues') or []

    lines.append("## 镜 %02d" % idx)
    lines.append("")
    lines.append("**%s · %s**　｜　%s"
                 % (stype, scene, '/'.join(chars) if chars else '空镜'))
    lines.append("")

    if narr:
        lines.append("> 旁白：%s" % narr)
        lines.append("")

    for dl in dialogues:
        role = dl.get('role', '?')
        text = (dl.get('text') or '').strip()
        if text:
            lines.append("**%s**：%s" % (role, text))
            lines.append("")

    if ip:
        lines.append("*画面*：%s" % ip)
        lines.append("")

    lines.append("---")
    lines.append("")

OUT.write_text("\n".join(lines), encoding='utf-8')
print("已导出:", OUT)
print("行数:", len(lines))
print()

# 同时打印到控制台
for s in shots:
    idx = s.get('index')
    scene = s.get('scene', '')
    stype = s.get('shot_type', '')
    chars = s.get('characters') or []
    narr = (s.get('narration') or '').strip()
    ip = (s.get('image_prompt') or '').strip()
    dialogues = s.get('dialogues') or []

    print("─" * 76)
    print("镜 %02d  【%s · %s】  %s"
          % (idx, stype, scene, '/'.join(chars) if chars else '空镜'))
    print("─" * 76)
    if narr:
        print("  旁白：%s" % narr)
    for dl in dialogues:
        role = dl.get('role', '?')
        text = (dl.get('text') or '').strip()
        if text:
            print("  %s：%s" % (role, text))
    if ip:
        print("  画面：%s" % ip)
    print()
