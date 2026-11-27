# -*- coding: utf-8 -*-
"""精确修复 config.py：删掉损坏块，插入正确配置。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\config.py'
lines = io.open(P, encoding='utf-8').read().split('\n')

# 找损坏块的起点和终点
start = end = None
for i, line in enumerate(lines):
    if '扩展能力：3D 场景' in line:
        start = i
    if start is not None and 'MEMORY_PROVIDER' in line:
        end = i
        break

print("损坏块: 行 %d ~ %d" % (start + 1, end + 1))
print()
print("将删除:")
for i in range(start, end):
    print("  %3d: %s" % (i + 1, lines[i]))
print()
print("保留:")
print("  %3d: %s" % (end + 1, lines[end]))

GOOD = [
    '# ---- 扩展能力：3D 场景 ----',
    'SCENE3D_PROVIDER = env("SCENE3D_PROVIDER", "placeholder")',
    'SCENE3D_FALLBACK = env("SCENE3D_FALLBACK", "placeholder")',
    'BLENDER_EXE = env("BLENDER_EXE", "")',
    '',
    '# ---- 扩展能力：电台 ----',
    'RADIO_PROVIDER = env("RADIO_PROVIDER", "simple")',
    'RADIO_FALLBACK = env("RADIO_FALLBACK", "manual")',
    '',
    '# ---- 外部工具 ----',
    'FFMPEG_EXE = env("FFMPEG_EXE", "")',
    'FFPROBE_EXE = env("FFPROBE_EXE", "")',
    '',
]

new_lines = lines[:start] + GOOD + lines[end:]
io.open(P, 'w', encoding='utf-8').write('\n'.join(new_lines))
print()
print("✅ 已修复")

import py_compile
try:
    py_compile.compile(P, doraise=True)
    print("✅ 语法通过")
except Exception as e:
    print("❌", e)
