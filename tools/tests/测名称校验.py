# -*- coding: utf-8 -*-
"""测试名称校验"""
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

from manju.core.validate import validate_name, validate_username, safe_filename

print('=' * 62)
print('项目名校验')
print('=' * 62)

good = ['断剑月白', 'test', '测试项目-1', 'Project_A', '第1集', 'a b c']
bad = [
    'a' * 100,
    'test;rm -rf /',
    'test && echo PWNED',
    '$(whoami)',
    '`whoami`',
    'test | cat /etc/passwd',
    '../../evil',
    '..\\..\\evil',
    'CON', 'nul', 'PRN',
    '.hidden',
    '-dash',
    'test.newline\ninject',
    '',
    '   ',
]

print("应该通过的:")
for x in good:
    ok, why = validate_name(x, "项目名")
    print("  %-20s %s %s" % (repr(x)[:20], "✅" if ok else "❌", why))

print()
print("应该拒绝的:")
for x in bad:
    ok, why = validate_name(x, "项目名")
    print("  %-24s %s %s" % (repr(x)[:24], "✅" if not ok else "❌ 通过了!!", why))

print()
print('=' * 62)
print('用户名校验')
print('=' * 62)
for x in ['admin', 'op1', 'view1', 'a', 'ab', 'a' * 40, '中文名',
          'user name', 'user;name', 'admin$']:
    ok, why = validate_name(x, "用户名")
    print("  %-14s name:%-4s" % (repr(x)[:14], "✅" if ok else "❌"), end="")
    ok2, why2 = validate_username(x)
    print("  username:%s %s" % ("✅" if ok2 else "❌", why2))

print()
print('=' * 62)
print('文件名净化')
print('=' * 62)
for x in ['normal.png', 'a/b\\c.png', 'test;rm.png', '../x.png',
          '$(id).png', 'CON']:
    print("  %-20s → %s" % (repr(x)[:20], safe_filename(x)))
