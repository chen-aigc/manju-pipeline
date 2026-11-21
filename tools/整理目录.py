# -*- coding: utf-8 -*-
"""整理 manju 目录。

策略：
    1. 23 个 .md → docs/
    2. 150+ 个 _ 开头目录 → _archive/experiments/
    3. 38 个 _ 开头 .py → _archive/scripts/
    4. 归档目录里加 README 说明

不删除任何东西。
"""
import shutil
import sys
from datetime import datetime
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

BASE = Path(r'D:\deepseek文件区\manju')

DOCS = BASE / 'docs'
ARCH = BASE / '_archive'
ARCH_EXP = ARCH / 'experiments'
ARCH_SCR = ARCH / 'scripts'

for d in (DOCS, ARCH, ARCH_EXP, ARCH_SCR):
    d.mkdir(parents=True, exist_ok=True)

# 保留在根目录的 md
KEEP_MD = {'README.md'}

# 保留在根目录的 py
KEEP_PY = {'启动.py', '停止.py', '安装.py', '打包迁移.py'}

moved_md = []
moved_dir = []
moved_py = []
skipped = []

# ============================================================
# 1. md 文件 → docs/
# ============================================================
print('=' * 60)
print('[1] 整理 Markdown 文档 → docs/')
print('=' * 60)

for f in sorted(BASE.glob('*.md')):
    if f.name in KEEP_MD:
        continue
    dst = DOCS / f.name
    if dst.exists():
        skipped.append('docs/%s 已存在' % f.name)
        continue
    shutil.move(str(f), str(dst))
    moved_md.append(f.name)

print('  移动 %d 个文件' % len(moved_md))
for n in moved_md[:10]:
    print('    %s' % n)
if len(moved_md) > 10:
    print('    ... 共 %d 个' % len(moved_md))

# ============================================================
# 2. _ 开头目录 → _archive/experiments/
# ============================================================
print()
print('=' * 60)
print('[2] 整理实验目录 → _archive/experiments/')
print('=' * 60)

# 不动的目录
SKIP_DIRS = {'_archive', '__pycache__', '.venv', '.cache', '.git'}

for d in sorted(BASE.iterdir()):
    if not d.is_dir():
        continue
    if not d.name.startswith('_'):
        continue
    if d.name in SKIP_DIRS:
        continue

    dst = ARCH_EXP / d.name
    if dst.exists():
        skipped.append('archive/%s 已存在' % d.name)
        continue
    try:
        shutil.move(str(d), str(dst))
        moved_dir.append(d.name)
    except Exception as exc:  # noqa: BLE001
        skipped.append('%s 移动失败：%s' % (d.name, str(exc)[:60]))

print('  移动 %d 个目录' % len(moved_dir))

# ============================================================
# 3. _ 开头 py → _archive/scripts/
# ============================================================
print()
print('=' * 60)
print('[3] 整理一次性脚本 → _archive/scripts/')
print('=' * 60)

for f in sorted(BASE.glob('_*.py')):
    dst = ARCH_SCR / f.name
    if dst.exists():
        skipped.append('scripts/%s 已存在' % f.name)
        continue
    shutil.move(str(f), str(dst))
    moved_py.append(f.name)

print('  移动 %d 个脚本' % len(moved_py))

# ============================================================
# 4. 写归档说明
# ============================================================
ARCH_README = f'''# 归档目录

这个目录存放开发过程中的实验产物和一次性脚本。

**整理时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}**

## 结构

```
_archive/
├── experiments/    {len(moved_dir)} 个实验目录（出图测试、模型对比、抽帧预览等）
└── scripts/        {len(moved_py)} 个一次性脚本（调试、试用、生成工具）
```

## 说明

这些东西**不是项目的一部分**，是过程中的产物：

- `experiments/`：各种出图/出视频实验的输出（SDXL 测试、IPAdapter 测试、风格对比、抽帧预览）
- `scripts/`：调试脚本、试用脚本、一次性生成工具

**规则：**

1. 这里的东西可以随时删（不影响 `src/`、`projects/` 的运行）
2. 如果某个实验有价值，把结论写进 `docs/` 或 `src/`，原始产物留在这里
3. 新的一次性实验也放这里，不要放根目录

## 占用的空间

这些目录加起来约 2.4 GB。如果磁盘紧张，整个 `_archive/` 可以删掉。
'''

(ARCH / 'README.md').write_text(ARCH_README, encoding='utf-8')

# ============================================================
# 5. 写 docs 索引
# ============================================================
DOCS_INDEX = '''# 文档索引

## 当前有用的

| 文档 | 内容 |
|---|---|
| [架构设计.md](架构设计.md) | 三层架构 + 每个决策的原因 |
| [实测边界.md](实测边界.md) | 10 条模型硬限制与应对 |
| [管线能力清单.md](管线能力清单.md) | 所有插件与端点列表 |
| [扩展开发指南.md](扩展开发指南.md) | 怎么写新插件 |
| [使用说明.md](使用说明.md) | 日常操作与页面说明 |
| [使用手册.md](使用手册.md) | 完整使用手册 |
| [安装说明.md](安装说明.md) | 安装、迁移、常见问题 |
| [迁移指南.md](迁移指南.md) | 换机器怎么迁 |

## 项目内容

| 文档 | 内容 |
|---|---|
| [剧本_第一章.md](剧本_第一章.md) | 《断剑月白》第一章剧本 |
| [即梦提示词包_雪夜入门.md](即梦提示词包_雪夜入门.md) | 提示词模板 |
| [雪夜入门_剪辑清单.md](雪夜入门_剪辑清单.md) | 剪辑交付清单 |

## 历史记录（看做过什么、改过什么）

| 文档 | 内容 |
|---|---|
| [改造记录.md](改造记录.md) | 第一轮改造 |
| [改造记录-第二轮.md](改造记录-第二轮.md) | 第二轮 |
| [改造记录-第三轮.md](改造记录-第三轮.md) | 第三轮 |
| [开发进度.md](开发进度.md) | 进度记录 |
| [技术路线复盘.md](技术路线复盘.md) | 走过的弯路 |
| [重构需求清单.md](重构需求清单.md) | 待重构项 |
| [AIGC管线架构_v0.1.md](AIGC管线架构_v0.1.md) | 早期架构设计 |

## 其他

| 文档 | 内容 |
|---|---|
| [待办_画面问题.md](待办_画面问题.md) | 画面待修复项 |
| [明天用方舟.md](明天用方舟.md) | 方舟接入笔记 |
| [架构说明.md](架构说明.md) | 早期架构说明 |
| [银狐入侵事件_汇总报告.md](银狐入侵事件_汇总报告.md) | 安全事件记录（与本项目无关，历史归档） |
'''

(DOCS / 'README.md').write_text(DOCS_INDEX, encoding='utf-8')

# ============================================================
# 6. 报告
# ============================================================
print()
print('=' * 60)
print('整理完成')
print('=' * 60)
print('  md → docs/:            %d 个' % len(moved_md))
print('  目录 → _archive/exp/:  %d 个' % len(moved_dir))
print('  脚本 → _archive/scr/:  %d 个' % len(moved_py))
if skipped:
    print('  跳过:                  %d 个' % len(skipped))
    for s in skipped[:5]:
        print('    %s' % s)

print()
print('=' * 60)
print('整理后根目录')
print('=' * 60)
for f in sorted(BASE.iterdir()):
    if f.is_dir():
        print('  [DIR ] %s' % f.name)
    else:
        print('  [FILE] %s' % f.name)
