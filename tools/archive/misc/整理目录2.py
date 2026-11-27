# -*- coding: utf-8 -*-
"""第二轮整理：清理根目录剩余的散落文件。"""
import shutil
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

BASE = Path(r'D:\deepseek文件区\manju')
ARCH = BASE / '_archive'
ARCH_MISC = ARCH / 'misc'
ARCH_MEDIA = ARCH / 'media'
ARCH_MISC.mkdir(parents=True, exist_ok=True)
ARCH_MEDIA.mkdir(parents=True, exist_ok=True)

moved = []
media_ext = {'.png', '.jpg', '.jpeg', '.mp4', '.mov', '.mp3', '.wav', '.zip'}

# ============================================================
# 1. 根目录 _ 开头的散文件 → _archive/misc/ 或 media/
# ============================================================
print('=' * 60)
print('[1] 清理根目录 _ 开头的散文件')
print('=' * 60)

for f in sorted(BASE.iterdir()):
    if not f.is_file():
        continue
    if not f.name.startswith('_'):
        continue
    target = ARCH_MEDIA if f.suffix.lower() in media_ext else ARCH_MISC
    dst = target / f.name
    if dst.exists():
        continue
    shutil.move(str(f), str(dst))
    moved.append(f.name)

print('  移动 %d 个文件' % len(moved))
for n in moved[:15]:
    print('    %s' % n)
if len(moved) > 15:
    print('    ... 共 %d 个' % len(moved))

# ============================================================
# 2. 输出目录归到 output/
# ============================================================
print()
print('=' * 60)
print('[2] 输出目录 → output/')
print('=' * 60)

OUTPUT = BASE / 'output'
OUTPUT.mkdir(exist_ok=True)

# 这些是产出物，移到 output/
OUTPUT_DIRS = [
    '动漫测试', '风格测试', '风格剧情测试', '国漫_新管线',
    '验证_新管线', '字幕输出', '成片交付', '成品',
    '配音导出', '架构图', '雪夜入门_成片素材',
]

out_moved = []
for name in OUTPUT_DIRS:
    d = BASE / name
    if not d.exists() or not d.is_dir():
        continue
    dst = OUTPUT / name
    if dst.exists():
        continue
    shutil.move(str(d), str(dst))
    out_moved.append(name)

print('  移动 %d 个目录' % len(out_moved))
for n in out_moved:
    print('    %s' % n)

# ============================================================
# 3. 散落的媒体文件和工具文件
# ============================================================
print()
print('=' * 60)
print('[3] 其他散落文件')
print('=' * 60)

# 根目录的单文件媒体 → output/
MEDIA_FILES = [
    '断剑月白_配音.zip', '雪夜·门前_10秒.mp4', '雪夜序章_15秒_终版.mp4',
]
mf = []
for name in MEDIA_FILES:
    f = BASE / name
    if f.exists():
        dst = OUTPUT / name
        if not dst.exists():
            shutil.move(str(f), str(dst))
            mf.append(name)
print('  媒体文件 → output/: %d 个' % len(mf))
for n in mf:
    print('    %s' % n)

# docx/bat → docs/ 或 tools/
DOC_FILES = ['漫剧工厂-使用手册.docx', '银狐入侵事件_汇总报告.docx']
df = []
for name in DOC_FILES:
    f = BASE / name
    if f.exists():
        dst = BASE / 'docs' / name
        if not dst.exists():
            shutil.move(str(f), str(dst))
            df.append(name)
print('  文档 → docs/: %d 个' % len(df))
for n in df:
    print('    %s' % n)

BAT_FILES = ['鉴权开关.bat']
bf = []
for name in BAT_FILES:
    f = BASE / name
    if f.exists():
        dst = BASE / 'tools' / name
        if not dst.exists():
            shutil.move(str(f), str(dst))
            bf.append(name)
print('  脚本 → tools/: %d 个' % len(bf))

# 根目录的 .py 工具脚本 → tools/
ROOT_PY = ['人工基线.py', '测方舟.py', '清项目.py', '鉴权开关.py']
rf = []
for name in ROOT_PY:
    f = BASE / name
    if f.exists():
        dst = BASE / 'tools' / name
        if not dst.exists():
            shutil.move(str(f), str(dst))
            rf.append(name)
print('  Python 工具 → tools/: %d 个' % len(rf))
for n in rf:
    print('    %s' % n)

# ============================================================
# 4. 报告
# ============================================================
print()
print('=' * 60)
print('整理后根目录')
print('=' * 60)
for f in sorted(BASE.iterdir()):
    if f.name in ('.venv', '.git', '.cache', '__pycache__'):
        continue
    t = '[DIR ]' if f.is_dir() else '[FILE]'
    print('  %s %s' % (t, f.name))
