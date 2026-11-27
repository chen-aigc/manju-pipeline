# -*- coding: utf-8 -*-
"""列出账号可用的所有模型。"""
import json
import sys
import urllib.request

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

from manju import config

KEY = getattr(config, 'ARK_API_KEY', '')
BASE = 'https://ark.cn-beijing.volces.com/api/v3'

req = urllib.request.Request(
    BASE + '/models',
    headers={'Authorization': 'Bearer ' + KEY},
    method='GET')

with urllib.request.urlopen(req, timeout=30) as r:
    d = json.loads(r.read().decode())

models = d.get('data') or []

print("=" * 78)
print("账号可用模型（共 %d 个）" % len(models))
print("=" * 78)
print()

# 按 domain 分组
groups = {}
for m in models:
    dom = m.get('domain') or 'unknown'
    groups.setdefault(dom, []).append(m)

for dom in sorted(groups):
    print("─" * 78)
    print("【%s】%d 个" % (dom, len(groups[dom])))
    print("─" * 78)
    for m in groups[dom]:
        mid = m.get('id') or '?'
        # 是否支持 contents/generations（视频）
        api = m.get('api_supported') or {}
        tags = []
        if api.get('contents/generations'):
            tags.append('视频')
        if api.get('chat/completions'):
            tags.append('对话')
        if api.get('images/generations'):
            tags.append('出图')
        if api.get('embeddings'):
            tags.append('向量')
        tag_s = (' [' + ','.join(tags) + ']') if tags else ''
        print("  %-46s%s" % (mid, tag_s))
    print()

print("=" * 78)
print("重点：视频模型")
print("=" * 78)
print()

for m in models:
    api = m.get('api_supported') or {}
    mid = m.get('id') or ''

    if api.get('contents/generations') or 'seedance' in mid.lower():
        print("  %s" % mid)
        print("     domain: %s" % (m.get('domain') or '?'))
        print("     created: %s" % (m.get('created') or '?'))
        print("     api_supported: %s" % json.dumps(api, ensure_ascii=False))
        print()

print("=" * 78)
print("重点：图像模型")
print("=" * 78)
print()

for m in models:
    mid = m.get('id') or ''
    if 'seedream' in mid.lower() or (m.get('domain') or '') == 'ImageGeneration':
        print("  %s" % mid)
        print("     domain: %s" % (m.get('domain') or '?'))
        print()
