# -*- coding: utf-8 -*-
"""收尾修正：去重复 two people、缩短角色描述、放宽词数上限"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\image_gen.py'
t = io.open(P, encoding='utf-8').read()
o = t
log = []


def rep(old, new, tag):
    global t
    if old not in t:
        log.append('SKIP  %s' % tag)
        return
    t = t.replace(old, new, 1)
    log.append('OK    %s' % tag)


# 1) 去掉重复的 body.append("two people")
rep('''        body.append("%s on the left, %s on the right, both adults, same height"
                    % (CHAR_SDXL[chars[0]], CHAR_SDXL[chars[1]]))
        body.append("two people")''',
'''        body.append("%s on the left, %s on the right, both adults, same height"
                    % (CHAR_SDXL[chars[0]], CHAR_SDXL[chars[1]]))''',
    '去掉重复 two people')

# 2) 角色描述缩短（双人时省 8 个词给构图和光照）
rep('''CHAR_SDXL = {
    "林越": "a young man with black spiky hair in a jade green hanfu",
    "月白": "a young woman with a brown low ponytail in a beige hanfu",
    "老者": "an old man with white hair and a long beard in a black robe",
    "林越妻子": "a woman with long black hair in a red ornate dress",
    "家丁甲": "a man in brown servant clothes",
}''',
'''CHAR_SDXL = {
    "林越": "a young man with black spiky hair in jade green hanfu",
    "月白": "a young woman with brown ponytail in beige hanfu",
    "老者": "an old man with white hair and long beard in black robe",
    "林越妻子": "a woman with long black hair in red dress",
    "家丁甲": "a man in brown servant clothes",
}''',
    '角色描述缩短')

# 3) 词数上限 60 -> 68（保留构图与光照）
rep('''    w = positive.split()
    if len(w) > 60:
        positive = " ".join(w[:60])''',
'''    w = positive.split()
    if len(w) > 68:
        positive = " ".join(w[:68])''',
    '词数上限放宽到 68')

if t != o:
    io.open(P, 'w', encoding='utf-8').write(t)
    print('已写入 %d -> %d' % (len(o), len(t)))
print()
for l in log:
    print(' ', l)

sys.path.insert(0, r'D:\deepseek文件区\manju\src')
for m in ('manju.config', 'manju.image_gen'):
    sys.modules.pop(m, None)
import json
import manju.image_gen as ig
j = json.load(open(r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\script_优化版2.json', encoding='utf-8'))
shots = {s['index']: s for s in j['shots']}
print()
for i in (6, 40, 35):
    s = shots[i]
    pos, _ = ig.build_prompts(s)
    print('#%d (%d 词): %s' % (i, len(pos.split()), pos))
    print()
