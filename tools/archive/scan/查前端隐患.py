# -*- coding: utf-8 -*-
"""检查前端 JS 的运行时隐患：未定义函数、重复定义、常见错误。"""
import io
import re
import sys
from collections import Counter

sys.stdout.reconfigure(encoding='utf-8')

JS = r'D:\deepseek文件区\manju\_web_check.js'
HTML = r'D:\deepseek文件区\manju\src\manju\web\static\index.html'

js = io.open(JS, encoding='utf-8').read()
html = io.open(HTML, encoding='utf-8').read()

print('=' * 68)
print('前端 JS 运行时检查')
print('=' * 68)

# 1. 函数定义
defs = set(re.findall(r'function\s+(\w+)\s*\(', js))
# 箭头函数赋值：const xxx = (...) => 或 const xxx = function
defs |= set(re.findall(r'(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?\([^)]*\)\s*=>', js))
defs |= set(re.findall(r'(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s+)?function', js))
print('  定义的函数/常量: %d' % len(defs))

# 2. 收集所有被调用的函数名
called = set()

# HTML 里的 onclick="fn("
for m in re.finditer(r'onclick="(\w+)\(', html):
    called.add(m.group(1))

# JS 字符串里的 onclick="fn(" 或 onclick=\'fn(
for m in re.finditer(r'onclick=\\?["\'](\w+)\(', js):
    called.add(m.group(1))

# .onclick = fn
for m in re.finditer(r'\.onclick\s*=\s*(\w+)\s*;', js):
    called.add(m.group(1))

# addEventListener('click', fn
for m in re.finditer(r'addEventListener\([^,]+,\s*(\w+)', js):
    called.add(m.group(1))

# id 绑定：$('#btnXxx').onclick = fn 已在上面

print('  被调用的函数: %d' % len(called))

# 排除浏览器内置
BUILTIN = {
    'alert', 'confirm', 'prompt', 'fetch', 'console', 'setTimeout',
    'setInterval', 'clearInterval', 'clearTimeout', 'parseInt', 'parseFloat',
    'encodeURIComponent', 'decodeURIComponent', 'JSON', 'Object', 'Array',
    'String', 'Number', 'Boolean', 'Math', 'Date', 'Promise', 'location',
    'reload', 'scrollIntoView', 'focus', 'blur', 'open', 'close',
}

missing = called - defs - BUILTIN
print()
if missing:
    print('  ❌ 未定义的函数（可能导致运行时错误）:')
    for f in sorted(missing):
        # 找出在哪里被调用
        occurrences = []
        for m in re.finditer(r'.{0,40}\b%s\s*\(' % re.escape(f), html + js):
            occurrences.append(m.group(0).replace('\n', ' '))
        print('     - %s' % f)
        for o in occurrences[:2]:
            print('         → %s' % o[:80])
else:
    print('  ✅ 所有被调用的函数都有定义')

# 3. 重复定义
all_defs = re.findall(r'function\s+(\w+)\s*\(', js)
cnt = Counter(all_defs)
dup = {k: v for k, v in cnt.items() if v > 1}
print()
if dup:
    print('  ⚠️ 重复定义的函数:')
    for d, n in dup.items():
        print('     - %s（%d 次）' % (d, n))
else:
    print('  ✅ 没有重复定义')

# 4. CSS/HTML 里的 id 引用是否都存在
print()
ids_in_html = set(re.findall(r'id="([^"]+)"', html))
ids_used = set(re.findall(r"\$\('#([^']+)'\)", js))
ids_used |= set(re.findall(r'getElementById\([\'"]([^\'"]+)[\'"]\)', js))
missing_ids = ids_used - ids_in_html
if missing_ids:
    print('  ⚠️ JS 里引用但 HTML 里没有的 id:')
    for i in sorted(missing_ids):
        print('     - #%s' % i)
else:
    print('  ✅ 所有引用的 id 都存在')

# 5. 检查 view- 页面是否都有对应的 section
print()
views_nav = set(re.findall(r'data-view="(\w+)"', html))
views_section = set(re.findall(r'id="view-(\w+)"', html))
print('  导航里的页面: %d' % len(views_nav))
print('  section 里的页面: %d' % len(views_section))
miss_section = views_nav - views_section
miss_nav = views_section - views_nav
if miss_section:
    print('  ❌ 导航有但没 section: %s' % ', '.join(miss_section))
if miss_nav:
    print('  ⚠️ 有 section 但导航没入口: %s' % ', '.join(miss_nav))
if not miss_section and not miss_nav:
    print('  ✅ 导航和 section 完全对应')

print()
print('=' * 68)
print('检查完成')
print('=' * 68)
