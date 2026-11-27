# -*- coding: utf-8 -*-
"""分析剧本，提取素材需求。"""
import json
import sys
from collections import Counter
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

P = Path(r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\script.json')
d = json.loads(P.read_text(encoding='utf-8'))
shots = d.get('shots') or []

print("=" * 78)
print("《%s》素材需求分析" % d.get('title', ''))
print("=" * 78)
print()

# ---------- 1. 场景分布 ----------
print("1. 场景分布")
scenes = Counter(s.get('scene', '?') for s in shots)
for k, v in scenes.most_common():
    print("   %-12s %2d 镜" % (k, v))

# ---------- 2. 人物出场 ----------
print()
print("2. 人物出场")
chars = Counter()
for s in shots:
    for c in (s.get('characters') or []):
        chars[c] += 1
for k, v in chars.most_common():
    print("   %-8s %2d 镜" % (k, v))
nochar = sum(1 for s in shots if not (s.get('characters') or []))
print("   （空镜）   %2d 镜" % nochar)

# ---------- 3. 景别分布 ----------
print()
print("3. 景别分布")
types = Counter(s.get('shot_type', '?') for s in shots)
for k, v in types.most_common():
    print("   %-8s %2d 镜" % (k, v))

# ---------- 4. 逐镜清单 ----------
print()
print("=" * 78)
print("4. 逐镜清单")
print("=" * 78)
print()

for s in shots:
    idx = s.get('index')
    chars = s.get('characters') or []
    scene = s.get('scene', '')
    stype = s.get('shot_type', '')
    narr = (s.get('narration') or '').strip()
    dialogues = s.get('dialogues') or []

    # 人物
    char_s = '/'.join(chars) if chars else '（空镜）'

    print("镜 %02d  %-6s %-10s %s" % (idx, stype, scene, char_s))
    if narr:
        print("       旁白：%s" % narr[:60])
    for dl in dialogues:
        role = dl.get('role', '?')
        text = (dl.get('text') or '').strip()
        if text:
            print("       台词[%s]：%s" % (role, text[:50]))

    # 画面提示（截断）
    ip = (s.get('image_prompt') or '').strip()
    if ip:
        print("       画面：%s" % ip[:68])
    print()
