# -*- coding: utf-8 -*-
"""修复 config.py 被破坏的部分：重新插入扩展配置。"""
import io
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\config.py'
t = io.open(P, encoding='utf-8').read()

print("=== 当前损坏区域 ===")
lines = t.split('\n')
for i in range(115, min(145, len(lines))):
    print("  %3d: %s" % (i + 1, lines[i]))

# 找到损坏块的起止
start = None
for i, line in enumerate(lines):
    if '扩展能力：3D 场景' in line:
        start = i
        break

if start is None:
    print("\n❌ 找不到损坏块起点")
    sys.exit(1)

# 找到损坏块结束（下一个正常的顶层定义）
end = None
for i in range(start, len(lines)):
    line = lines[i]
    # 正常的配置行：XXX_KEY = env("...", ...)
    if re.match(r'^[A-Z_]{3,}\s*=\s*env\(', line):
        end = i
        break

print("\n损坏块: 行 %d ~ %d" % (start + 1, (end or len(lines))))

# 正确的配置块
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

# 替换
new_lines = lines[:start] + GOOD + lines[end:]
t2 = '\n'.join(new_lines)

io.open(P, 'w', encoding='utf-8').write(t2)
print("✅ 已修复")

# 验证语法
import py_compile
try:
    py_compile.compile(P, doraise=True)
    print("✅ 语法通过")
except Exception as e:
    print("❌ 语法错误:", e)
