# -*- coding: utf-8 -*-
"""修复安全测试的问题：
1. 测试前先确保鉴权开启
2. batch 路径用中文需要 URL 编码
3. 类型混淆返回 500 应该改成 400
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

# ============ 1. 修安全测试脚本 ============
P = r'D:\deepseek文件区\manju\tools\安全测试.py'
t = io.open(P, encoding='utf-8').read()
orig = len(t)

# 1a. 登录后先确保鉴权开启
OLD1 = '''    tok_admin = login("admin", "admin123456")
    tok_op = login("op1", "op123456")
    tok_view = login("view1", "view123456")

    if not tok_admin:
        print("❌ admin 登录失败，无法测试")
        return'''
NEW1 = '''    tok_admin = login("admin", "admin123456")
    tok_op = login("op1", "op123456")
    tok_view = login("view1", "view123456")

    if not tok_admin:
        print("❌ admin 登录失败，无法测试")
        return

    # 确保鉴权开启，否则所有越权测试都没有意义
    st, body = http("GET", "/api/auth/status", raw_path=True)
    if st == 200:
        enabled = json.loads(body).get("enabled")
        if not enabled:
            print("⚠️ 鉴权未开启，先开启再测试")
            st2, body2 = http("POST", "/api/auth/enabled",
                              {"enabled": True}, tok_admin, raw_path=True)
            print("   开启结果: %s %s" % (st2, body2[:80]))
            # 重新登录（会话可能失效）
            tok_admin = login("admin", "admin123456")
            tok_op = login("op1", "op123456")
            tok_view = login("view1", "view123456")'''

if OLD1 in t:
    t = t.replace(OLD1, NEW1, 1)

# 1b. batch 路径用中文需要编码（用 quote 而不是 raw_path）
OLD2 = '''        ("批量删除", "POST", "/api/batch/断剑月白/1/execute",
         {"op": "delete", "shots": [1]}),'''
NEW2 = '''        ("批量删除", "POST",
         "/api/batch/" + urllib.parse.quote("断剑月白") + "/1/execute",
         {"op": "delete", "shots": [1]}),'''
if OLD2 in t:
    t = t.replace(OLD2, NEW2, 1)

io.open(P, 'w', encoding='utf-8').write(t)
print("安全测试.py: %d -> %d" % (orig, len(t)))

# ============ 2. 类型混淆返回 500 改成 400 ============
P2 = r'D:\deepseek文件区\manju\src\manju\web\server.py'
t2 = io.open(P2, encoding='utf-8').read()

OLD3 = '''    project = (payload.get("project") or "").strip()
    if not project:
        raise HTTPException(400, "缺少项目名")'''
NEW3 = '''    raw_project = payload.get("project")
    if raw_project is not None and not isinstance(raw_project, str):
        raise HTTPException(400, "项目名必须是文本")
    project = (raw_project or "").strip()
    if not project:
        raise HTTPException(400, "缺少项目名")'''
if OLD3 in t2:
    t2 = t2.replace(OLD3, NEW3, 1)
    print("server.py: 项目名类型检查")

io.open(P2, 'w', encoding='utf-8').write(t2)
print("server.py 已更新")
