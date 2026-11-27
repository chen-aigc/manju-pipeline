# -*- coding: utf-8 -*-
"""用真实行数修正架构文档。"""
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')

SRC = r'D:\deepseek文件区\manju\src\manju'
DOC = r'D:\deepseek文件区\manju\架构说明.md'

# 真实行数
MODULES = {
    "core/orchestrator.py": "core/orchestrator.py",
    "core/store.py": "core/store.py",
    "core/versioning.py": "core/versioning.py",
    "core/trash.py": "core/trash.py",
    "core/rollback_guard.py": "core/rollback_guard.py",
    "core/rollback_policy.py": "core/rollback_policy.py",
    "core/auth.py": "core/auth.py",
    "core/danger.py": "core/danger.py",
    "core/alerting.py": "core/alerting.py",
    "core/spend.py": "core/spend.py",
    "core/resources.py": "core/resources.py",
    "core/ratelimit.py": "core/ratelimit.py",
    "core/gpu.py": "core/gpu.py",
    "core/consistency.py": "core/consistency.py",
    "core/story_state.py": "core/story_state.py",
    "core/assets_mgr.py": "core/assets_mgr.py",
    "core/validate.py": "core/validate.py",
    "core/runtime.py": "core/runtime.py",
    "web/server.py": "web/server.py",
    "web/jobs.py": "web/jobs.py",
    "web/static/index.html": "web/static/index.html",
}

actual = {}
for rel in MODULES:
    path = os.path.join(SRC, rel.replace('/', os.sep))
    if os.path.exists(path):
        actual[rel] = len(open(path, encoding='utf-8').read().splitlines())

print("真实行数:")
for rel, n in actual.items():
    print("  %-32s %5d" % (rel, n))

# 修正文档
doc = io.open(DOC, encoding='utf-8').read()
orig = doc

# 表格行格式: | `core/xxx.py` | 职责 | ~1,200 |
for rel, n in actual.items():
    # 匹配 "| `path` | ... | ~数字 |"
    pat = re.compile(
        r'(\|\s*`' + re.escape(rel) + r'`\s*\|[^|]*\|\s*)~[\d,]+\s*(\|)')
    new_row = r'\g<1>%d \g<2>' % n
    doc2, cnt = pat.subn(new_row, doc)
    if cnt:
        doc = doc2

# 修正前端行数说明
doc = re.sub(r'（175 KB 单文件）', '（%d KB 单文件）'
             % (os.path.getsize(
                 os.path.join(SRC, 'web/static/index.html')) // 1024),
             doc)

io.open(DOC, 'w', encoding='utf-8').write(doc)
print()
print("文档已更新: %d -> %d 字符" % (len(orig), len(doc)))

# 验证
print()
print("=== 验证：文档里的行数表格 ===")
fixed = io.open(DOC, encoding='utf-8').read()
for line in fixed.splitlines():
    if line.startswith('| `core/') or line.startswith('| `web/'):
        print("  ", line)
