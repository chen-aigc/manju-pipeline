# -*- coding: utf-8 -*-
"""统计漫剧系统的真实架构数据（用于简历，必须准确）。"""
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')

SRC = r'D:\deepseek文件区\manju\src\manju'
WEB_HTML = r'D:\deepseek文件区\manju\src\manju\web\static\index.html'

print("=" * 74)
print("漫剧系统架构数据统计")
print("=" * 74)
print()

# ---------- 1. 代码规模 ----------
print("1. 代码规模")
total_lines = 0
total_files = 0
by_dir = {}

for root, dirs, files in os.walk(SRC):
    for f in files:
        if not f.endswith('.py'):
            continue
        p = os.path.join(root, f)
        try:
            n = len(open(p, encoding='utf-8').read().splitlines())
        except Exception:
            continue
        rel = os.path.relpath(root, SRC)
        top = rel.split(os.sep)[0] if rel != '.' else '(root)'
        by_dir[top] = by_dir.get(top, 0) + n
        total_lines += n
        total_files += 1

for k in sorted(by_dir, key=lambda x: -by_dir[x]):
    print("   %-16s %6d 行" % (k, by_dir[k]))
print("   %-16s %6d 行  (%d 个 .py 文件)" % ("合计", total_lines, total_files))

# 前端
if os.path.exists(WEB_HTML):
    html = open(WEB_HTML, encoding='utf-8').read()
    scripts = re.findall(r'<script[^>]*>(.*?)</script>', html, re.S)
    js_lines = sum(len(s.splitlines()) for s in scripts)
    print("   %-16s %6d 行  (单页应用 %d KB)"
          % ("前端 HTML/JS", js_lines, len(html) // 1024))

print()

# ---------- 2. 插件系统 ----------
print("2. 插件系统")
plugin_dir = os.path.join(SRC, 'plugins')
if os.path.isdir(plugin_dir):
    kinds = {}
    for sub in sorted(os.listdir(plugin_dir)):
        subpath = os.path.join(plugin_dir, sub)
        if not os.path.isdir(subpath):
            continue
        plugins = [f[:-3] for f in os.listdir(subpath)
                   if f.endswith('.py') and f != '__init__.py']
        if plugins:
            kinds[sub] = plugins
    total_plugins = 0
    for k, v in kinds.items():
        print("   %-10s %2d 个: %s" % (k, len(v), ", ".join(v[:8])
                                       + ("..." if len(v) > 8 else "")))
        total_plugins += len(v)
    print("   %-10s %2d 个插件，%d 类" % ("合计", total_plugins, len(kinds)))

print()

# ---------- 3. API 与页面 ----------
print("3. Web 层")
try:
    sys.path.insert(0, r'D:\deepseek文件区\manju\src')
    import manju.web.server as srv
    routes = [r for r in srv.app.routes if hasattr(r, 'path')]
    api = [r for r in routes if r.path.startswith('/api')]
    print("   API 端点: %d 个" % len(api))
    # 危险操作类型
    from manju.core.danger import OPS
    print("   危险操作确认类型: %d 类" % len(OPS))
    from manju.core.auth import PERMISSIONS, ROLES
    print("   角色: %d 个 (%s)" % (len(ROLES), ", ".join(ROLES)))
    print("   权限点: %d 个" % len(PERMISSIONS))
except Exception as e:
    print("   统计失败:", e)

if os.path.exists(WEB_HTML):
    html = open(WEB_HTML, encoding='utf-8').read()
    views = re.findall(r'data-view="(\w+)"', html)
    print("   前端页面: %d 个" % len(views))

print()

# ---------- 4. 核心模块 ----------
print("4. core 模块（按职责）")
core_dir = os.path.join(SRC, 'core')
groups = {
    "编排与状态": ["orchestrator", "state", "progress", "runtime", "store"],
    "持久化与安全": ["versioning", "trash", "rollback_guard",
                   "rollback_policy", "atomic", "integrity"],
    "鉴权与确认": ["auth", "danger"],
    "资源与成本": ["spend", "resources", "gpu", "ratelimit"],
    "质量保障": ["consistency", "story_state", "story_hooks", "assets_mgr"],
    "可观测": ["alerting", "logging"],
}
for g, mods in groups.items():
    found = [m for m in mods
             if os.path.exists(os.path.join(core_dir, m + ".py"))]
    print("   %-14s %s" % (g, "  ".join(found)))

print()

# ---------- 5. 测试脚本 ----------
print("5. 测试脚本")
tools = r'D:\deepseek文件区\manju\tools'
if os.path.isdir(tools):
    tests = [f for f in os.listdir(tools)
             if f.endswith('.py') and ('测' in f or 'test' in f.lower())]
    print("   测试脚本: %d 个" % len(tests))
    for t in sorted(tests)[:12]:
        print("      -", t)
