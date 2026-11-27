# -*- coding: utf-8 -*-
"""测试版本管理"""
import sys
import os
import tempfile
import json

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

from manju.core.versioning import (
    FileVersions, ShotVersions, ProjectSnapshots, VersionManager)

tmp = tempfile.mkdtemp()
proj = os.path.join(tmp, 'TestProj')
ch = os.path.join(proj, 'chapter_001')
os.makedirs(os.path.join(ch, 'images'), exist_ok=True)

print('=' * 66)
print('1. 文件版本（剧本）')
print('=' * 66)

script = os.path.join(ch, 'script.json')
# 写 3 版
for i in range(1, 4):
    open(script, 'w', encoding='utf-8').write(
        json.dumps({'chapter': 1, 'shots': [{'index': j} for j in range(i * 2)]},
                   ensure_ascii=False))
    if i < 3:
        fv = FileVersions(script)
        meta = fv.archive('第%d版' % i, source='deepseek')
        print('  归档 v%d: %s' % (i, meta['id'] if meta else 'FAIL'))

fv = FileVersions(script)
versions = fv.list()
print('  共 %d 个版本:' % len(versions))
for v in versions:
    print('    %-30s reason=%s  size=%d' % (v['id'], v['reason'], v['size']))

print()
print('=' * 66)
print('2. 镜头版本')
print('=' * 66)

sv = ShotVersions(ch, kind='image')
# 造 3 个假图
from PIL import Image
for i in range(1, 4):
    p = os.path.join(ch, 'images', 'tmp%d.png' % i)
    Image.new('RGB', (64, 64), (i * 70, 100, 200)).save(p)

for i in range(1, 4):
    src = os.path.join(ch, 'images', 'tmp%d.png' % i)
    meta = sv.add('shot_017', src, reason='重做', seed=1000 + i, provider='doubao')
    print('  加版本: %s  seed=%s' % (meta['version'], meta['seed']))

versions = sv.list('shot_017')
print('  shot_017 共 %d 版:' % len(versions))
for v in versions:
    print('    %s  seed=%s  %s' % (v['version'], v['seed'], v['file']))

ok, msg = sv.choose('shot_017', 'v002')
print('  选用 v002:', msg)
print('  当前选用:', sv.chosen('shot_017'))

print()
print('=' * 66)
print('3. 项目快照')
print('=' * 66)

st = os.path.join(ch, 'state.json')
open(st, 'w', encoding='utf-8').write(json.dumps({'stage': 'image', 'items': {}}))
ss = os.path.join(ch, 'story_state.json')
open(ss, 'w', encoding='utf-8').write(json.dumps({'shots': {}}))

ps = ProjectSnapshots(proj)
ok, manifest = ps.create('第一个里程碑', chapter=1, note='16镜出完')
print('  创建快照:', ok)
if ok:
    print('  名字:', manifest['name'])
    print('  文件数:', len(manifest['files']))
    print('  图片索引:', manifest['image_count'])
    print('  文件列表:', manifest['files'])

snaps = ps.list()
print('  共 %d 个快照:' % len(snaps))
for s in snaps:
    print('    %-32s %s' % (s['dir'], s['note']))

print()
print('=' * 66)
print('4. 统一管理器 overview')
print('=' * 66)

vm = VersionManager(proj, chapter=1)
ov = vm.overview()
print(json.dumps(ov, ensure_ascii=False, indent=2)[:1200])
