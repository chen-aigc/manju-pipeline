# -*- coding: utf-8 -*-
"""检查可用的绘图方案。"""
import importlib
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')

print("=== 1. 已安装的 Python 绘图库 ===")
libs = ['graphviz', 'pygraphviz', 'pydot', 'matplotlib', 'plotly',
        'diagrams', 'PIL', 'cairosvg', 'svgwrite']
for m in libs:
    try:
        mod = importlib.import_module(m)
        v = getattr(mod, '__version__', '?')
        print("  %-14s OK  %s" % (m, v))
    except ImportError:
        print("  %-14s --" % m)

print()
print("=== 2. 系统可执行文件 ===")
for exe in ['dot', 'neato', 'mmdc', 'plantuml', 'wkhtmltoimage']:
    p = shutil.which(exe)
    print("  %-14s %s" % (exe, p or '--'))

print()
print("=== 3. Node 环境 ===")
import subprocess
try:
    r = subprocess.run(['node', '--version'], capture_output=True,
                       text=True, timeout=10)
    print("  node:", r.stdout.strip())
    r2 = subprocess.run(['npm', '--version'], capture_output=True,
                        text=True, timeout=10, shell=True)
    print("  npm:", r2.stdout.strip())
except Exception as e:
    print("  node 不可用:", e)
