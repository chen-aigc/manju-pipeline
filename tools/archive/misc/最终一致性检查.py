# -*- coding: utf-8 -*-
"""最终检查：简历 + 架构文档 的所有数字与代码一致。"""
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

from docx import Document

RESUME = r'D:\deepseek文件区\resume\chen-aigc_AI漫剧管线架构_简历.docx'
DOC = r'D:\deepseek文件区\manju\架构说明.md'
SRC = r'D:\deepseek文件区\manju\src\manju'

print("=" * 76)
print("最终一致性检查")
print("=" * 76)
print()

# ---------- 取真实值 ----------
real = {}

# 插件
plugin_dir = os.path.join(SRC, 'plugins')
kinds = {}
for sub in sorted(os.listdir(plugin_dir)):
    p = os.path.join(plugin_dir, sub)
    if os.path.isdir(p):
        mods = [f[:-3] for f in os.listdir(p)
                if f.endswith('.py') and f != '__init__.py']
        if mods:
            kinds[sub] = mods
real['插件数'] = sum(len(v) for v in kinds.values())
real['能力类数'] = len(kinds)

# API
import manju.web.server as srv
real['API端点数'] = len([r for r in srv.app.routes
                       if hasattr(r, 'path') and r.path.startswith('/api')])

# 页面
html = open(os.path.join(SRC, 'web/static/index.html'),
            encoding='utf-8').read()
real['页面数'] = len(set(re.findall(r'data-view="(\w+)"', html)))

# 代码行
total = 0
for root, dirs, files in os.walk(SRC):
    for f in files:
        if f.endswith('.py'):
            try:
                total += len(open(os.path.join(root, f),
                                  encoding='utf-8').read().splitlines())
            except Exception:
                pass
real['Python行数'] = total

# 危险操作
from manju.core.danger import OPS
real['危险操作类数'] = len(OPS)

# 角色权限
from manju.core.auth import PERMISSIONS, ROLES
real['角色数'] = len(ROLES)
real['权限点数'] = len(PERMISSIONS)

# ---------- 读简历文本 ----------
d = Document(RESUME)
resume_text = "\n".join(p.text for p in d.paragraphs)

# ---------- 读文档文本 ----------
doc_text = open(DOC, encoding='utf-8').read()

# ---------- 对照 ----------
print("真实值 vs 简历 vs 文档")
print("-" * 76)

checks = [
    ("插件数", "插件", 22),
    ("能力类数", "能力类", 7),
    ("API端点数", "API端点", 110),
    ("页面数", "页面", 15),
    ("危险操作类数", "危险操作", 18),
    ("角色数", "角色", 4),
    ("权限点数", "权限点", 27),
]

all_ok = True
for key, label, claimed in checks:
    actual = real[key]
    in_resume = str(claimed) in resume_text
    in_doc = str(claimed) in doc_text
    ok = (actual == claimed) and in_resume and in_doc
    if not ok:
        all_ok = False
    print("  %-12s 实际=%-6s 简历写=%-5s(%s)  文档写=%-5s(%s)  %s"
          % (key, actual, claimed, "有" if in_resume else "无",
             claimed, "有" if in_doc else "无",
             "✅" if ok else "❌"))

# 代码行数（约数）
print()
lines_claim = "2.4 万"
lines_ok = abs(real['Python行数'] - 24000) < 1500
print("  %-12s 实际=%d  简历写=%s  %s"
      % ("Python行数", real['Python行数'], lines_claim,
         "✅" if lines_ok else "❌"))
if not lines_ok:
    all_ok = False

# ---------- 检查简历里有没有过度承诺 ----------
print()
print("过度承诺检查（不能出现的内容）")
print("-" * 76)
forbidden = [
    ("已上线", "项目未上线"),
    ("已产出成片", "没有真实产出"),
    ("用户量", "没有用户"),
    ("日活", "没有用户"),
    ("生产环境运行", "未部署生产"),
    ("服务客户", "没有客户"),
]
bad = 0
for word, reason in forbidden:
    if word in resume_text:
        print("  ❌ 简历含「%s」—— %s" % (word, reason))
        bad += 1
    else:
        print("  ✅ 无「%s」" % word)

print()
print("=" * 76)
if all_ok and bad == 0:
    print("✅ 全部一致，无过度承诺")
else:
    print("❌ 有问题需要修正")
print("=" * 76)
