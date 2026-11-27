# -*- coding: utf-8 -*-
"""测试截断 JSON 修复"""
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

import manju.llm as L

print('=' * 64)
print('截断 JSON 修复测试')
print('=' * 64)

tests = [
    ("完整 JSON",
     '{"a":1,"b":2}'),
    ("尾逗号",
     '{"a":1,"b":2,}'),
    ("截断在字符串内",
     '{"a":1,"b":"hello wor'),
    ("截断在对象内",
     '{"a":1,"b":{"c":2,"d":'),
    ("截断在数组内",
     '{"a":1,"list":[1,2,3'),
    ("嵌套截断",
     '{"shots":[{"index":1,"scene":"x"},{"index":2,"sce'),
    ("代码块包裹",
     '```json\n{"a":1}\n```'),
    ("前后废话",
     '好的，这是结果：{"a":1} 希望满意'),
    ("多镜截断（模拟）",
     '{"chapter":1,"shots":[{"index":1,"scene":"破屋"},'
     '{"index":2,"scene":"院门"},{"index":3,"sc'),
]

ok = 0
for name, raw in tests:
    try:
        d = L._extract_json(raw)
        print("  %-16s ✅ %s" % (name, str(d)[:70]))
        ok += 1
    except Exception as e:
        print("  %-16s ❌ %s" % (name, str(e)[:60]))

print()
print("通过 %d / %d" % (ok, len(tests)))
