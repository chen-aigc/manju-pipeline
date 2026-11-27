# -*- coding: utf-8 -*-
"""验证 auth 的跨进程同步。"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

BASE = "http://127.0.0.1:8501"
ADMIN_PW = "_3faij-45Ks3L63-9h"


def http(method, path, data=None, token=None):
    h = {"Content-Type": "application/json"}
    body = json.dumps(data, ensure_ascii=False).encode() if data is not None else None
    if token:
        h["Authorization"] = "Bearer " + token
    req = urllib.request.Request(BASE + path, data=body, method=method,
                                 headers=h)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:200]
    except Exception as e:
        return 0, repr(e)


print("=" * 70)
print("auth 跨进程同步验证")
print("=" * 70)
print()

# 1. Web 里创建用户
st, body = http("POST", "/api/auth/login",
                {"username": "admin", "password": ADMIN_PW})
if st != 200:
    print("❌ 登录失败:", st, body)
    sys.exit(1)
tok = json.loads(body)["token"]
print("1. 登录成功")

# 2. 通过 Web API 创建测试用户
pw = "Qw7#nBv4"
st, body = http("POST", "/api/users",
                {"username": "synctest", "password": pw, "role": "viewer"},
                tok)
print("2. Web 创建用户 synctest:", st, body[:100])

# 3. CLI 进程读取，应该能看到
code = r'''
import sys
sys.path.insert(0, r"D:\deepseek文件区\manju\src")
from manju.core.auth import auth
u = auth.get_user("synctest")
print("CLI 能看到 synctest:", bool(u))
if u:
    print("   role:", u.get("role"))
'''
r = subprocess.run([sys.executable, "-c", code],
                   capture_output=True, text=True, encoding="utf-8")
print("3. CLI 读取:")
for line in (r.stdout or "").strip().split("\n"):
    print("   ", line)

# 4. CLI 改密码
code2 = r'''
import sys
sys.path.insert(0, r"D:\deepseek文件区\manju\src")
from manju.core.auth import auth
ok, msg = auth.set_password("synctest", "Zr2!mKp8")
print("CLI 改密码:", ok, msg)
'''
r = subprocess.run([sys.executable, "-c", code2],
                   capture_output=True, text=True, encoding="utf-8")
print("4. CLI 改密码:")
for line in (r.stdout or "").strip().split("\n"):
    print("   ", line)

time.sleep(0.5)

# 5. Web 用新密码登录
st, body = http("POST", "/api/auth/login",
                {"username": "synctest", "password": "Zr2!mKp8"})
print("5. Web 用 CLI 设的新密码登录:", st,
      "✅" if st == 200 else "❌ " + body[:100])

# 6. 旧密码应该失效
st2, body2 = http("POST", "/api/auth/login",
                  {"username": "synctest", "password": pw})
print("6. 旧密码:", st2, "✅ 已失效" if st2 == 401 else "❌ 还能用")

# 7. CLI 改 enabled
code3 = r'''
import sys
sys.path.insert(0, r"D:\deepseek文件区\manju\src")
from manju.core.auth import auth
print("CLI 读到 enabled:", auth.enabled())
auth.set_enabled(False)
print("CLI 设为 False")
auth.set_enabled(True)
print("CLI 设回 True")
'''
r = subprocess.run([sys.executable, "-c", code3],
                   capture_output=True, text=True, encoding="utf-8")
print("7. CLI 切 enabled:")
for line in (r.stdout or "").strip().split("\n"):
    print("   ", line)

# 8. Web 应该跟着变
st, body = http("GET", "/api/auth/status")
print("8. Web 的 enabled:", json.loads(body).get("enabled") if st == 200 else "?")

# 9. 清理
http("DELETE", "/api/users/synctest", None, tok)
code4 = r'''
import sys
sys.path.insert(0, r"D:\deepseek文件区\manju\src")
from manju.core.auth import auth
print("CLI 还能看到 synctest:", bool(auth.get_user("synctest")))
'''
r = subprocess.run([sys.executable, "-c", code4],
                   capture_output=True, text=True, encoding="utf-8")
print("9. Web 删除后 CLI 读取:")
for line in (r.stdout or "").strip().split("\n"):
    print("   ", line)

print()
print("=" * 70)

