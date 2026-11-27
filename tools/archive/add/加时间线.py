# -*- coding: utf-8 -*-
"""在复盘开头加「一个月」的时间线。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

P = Path(r'D:\deepseek文件区\求职材料\07_项目复盘_完整版.md')
t = P.read_text(encoding='utf-8')

OLD = '''**作者：chen-aigc**
**时间：2026 年 11 月**
**项目规模：28,014 行 Python，97 个文件，128 个 REST 端点**
**代码：https://github.com/chen-aigc/manju-pipeline（MIT 开源）**'''

NEW = '''**作者：chen-aigc**
**时间：2026 年 10 月 - 11 月**
**项目规模：28,014 行 Python，97 个文件，128 个 REST 端点**
**代码：https://github.com/chen-aigc/manju-pipeline（MIT 开源）**

> **从零到跑通完整一集，用了一个月。**
>
> 2026 年 10 月开始动手，11 月跑出 85 秒成片、21 镜素材、完整素材包。
> 这一个月里改过三轮架构、撞了 10 个模型层面的坑、返工过两次核心模块。
> 这份文档记录的就是这个过程——包括所有做错的地方。'''

if OLD in t:
    t = t.replace(OLD, NEW, 1)
    P.write_text(t, encoding='utf-8')
    print('✅ 已加时间线')
    print()
    # 显示开头
    print('=== 开头 20 行 ===')
    for i, ln in enumerate(t.split(chr(10))[:20], 1):
        print('%2d| %s' % (i, ln))
else:
    print('⚠️ 没匹配')
