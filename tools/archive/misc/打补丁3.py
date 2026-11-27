# -*- coding: utf-8 -*-
"""补丁 E：去掉重复的人物名词（1girl+young woman 会被画成两个人）"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\image_gen.py'
t = io.open(P, encoding='utf-8').read()
orig = t
log = []

pairs = [
    ('slender build, sharp eyes, young man', 'slender build, sharp eyes', '林越去掉 young man'),
    ('"1girl, young woman, (brown hair:1.3), (long hair:1.1), "',
     '"1girl, (brown hair:1.3), (long hair:1.1), "', '月白去掉 young woman'),
    ('"1girl, young woman, (brown hair:1.3), (long hair:1.1), "'.replace('1girl, ', ''),
     'REPLACED', 'never'),
]

for old, new, tag in pairs:
    if tag == 'never':
        continue
    if old in t:
        t = t.replace(old, new, 1)
        log.append('OK    %s' % tag)
    else:
        log.append('SKIP  %s' % tag)

# 兜底：把残留的独立 young woman / young man 去掉
before_man = t.count('young man')
before_woman = t.count('young woman')
t = t.replace(', young man', '').replace('young man, ', '')
t = t.replace(', young woman', '').replace('young woman, ', '')
after_man = t.count('young man')
after_woman = t.count('young woman')

if t != orig:
    io.open(P, 'w', encoding='utf-8').write(t)
    print('已写入')
else:
    print('无改动')

print()
for l in log:
    print(' ', l)
print()
print('young man:  %d -> %d' % (before_man, after_man))
print('young woman: %d -> %d' % (before_woman, after_woman))
