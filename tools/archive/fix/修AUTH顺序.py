# -*- coding: utf-8 -*-
"""修复 AUTH 暂时性死区：把 AUTH 定义移到 JS 最前面。"""
import io
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')

HTML = r'D:\deepseek文件区\manju\src\manju\web\static\index.html'
c = io.open(HTML, encoding='utf-8').read()
orig = len(c)

# 1. 找出 AUTH 定义块
AUTH_BLOCK = '''/* ================= 登录与用户管理 ================= */
const AUTH = {
  token: localStorage.getItem('manju_token') || '',
  user: null,
  enabled: false,
};

function authHeaders() {
  const h = { 'Content-Type': 'application/json' };
  if (AUTH.token) h['Authorization'] = 'Bearer ' + AUTH.token;
  return h;
}
'''

# 也处理没有注释行的情况
AUTH_BLOCK2 = '''const AUTH = {
  token: localStorage.getItem('manju_token') || '',
  user: null,
  enabled: false,
};

function authHeaders() {
  const h = { 'Content-Type': 'application/json' };
  if (AUTH.token) h['Authorization'] = 'Bearer ' + AUTH.token;
  return h;
}
'''

block = None
if AUTH_BLOCK in c:
    block = AUTH_BLOCK
elif AUTH_BLOCK2 in c:
    block = AUTH_BLOCK2
else:
    print("❌ 找不到 AUTH 定义块")
    sys.exit(1)

# 2. 移除原位置
c = c.replace(block, '', 1)

# 3. 找 JS 起始（第一个 <script> 之后）
m = re.search(r'<script[^>]*>', c)
if not m:
    print("❌ 找不到 script 标签")
    sys.exit(1)

insert_pos = m.end()

# 4. 插到最前面
header = '''
/* ================= 全局状态（必须最先定义） ================= */
'''
c = c[:insert_pos] + header + block + c[insert_pos:]

io.open(HTML, 'w', encoding='utf-8').write(c)
print("✅ AUTH 定义已移到 JS 最前面")
print("  原长度: %d" % orig)
print("  新长度: %d" % len(c))

# 5. 验证顺序
i_auth = c.find("const AUTH =")
i_policy = c.find("async function loadRollbackPolicy")
i_dom = c.find("document.addEventListener('DOMContentLoaded', async () => {")

print()
print("=== 顺序验证 ===")
print("  AUTH 位置: %d" % i_auth)
print("  loadRollbackPolicy 位置: %d" % i_policy)
print("  DOMContentLoaded 位置: %d" % i_dom)

if i_auth < i_policy and i_auth < i_dom:
    print("  ✅ AUTH 在最前")
else:
    print("  ❌ 顺序仍有问题")
