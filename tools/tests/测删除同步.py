# -*- coding: utf-8 -*-
"""验证删除的跨进程同步。"""
import json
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


def cli(code):
    r = subprocess.run([sys.executable, "-c", code],
                       capture_output=True, text=True, encoding="utf-8")
    return (r.stdout or "").strip(), (r.stderr or "").strip()


print("=" * 68)
print("删除同步验证")
print("=" * 68)
print()

# 先清理上次遗留
st, body = http("POST", "/api/auth/login",
                {"username": "admin", "password": ADMIN_PW})
if st != 200:
    print("登录失败:", body[:100])
    sys.exit(1)
tok = json.loads(body)["token"]

print("0. 清理遗留的 synctest")
st, body = http("DELETE", "/api/users/synctest", None, tok)
print("   DELETE:", st, body[:80])
time.sleep(0.3)

# 1. CLI 创建
print()
print("1. CLI 创建 deltest")
out, err = cli(r'''
import sys
sys.path.insert(0, r"D:\deepseek文件区\manju\src")
from manju.core.auth import auth
ok, msg = auth.add_user("deltest", "Qw9#mnB3zx", "viewer")
print("创建:", ok, msg)
''')
print("   ", out or err[:100])

# 2. Web 能看到
st, body = http("GET", "/api/users", token=tok)
users = [u["name"] for u in json.loads(body).get("users", [])] if st == 200 else []
print("2. Web 用户列表:", users)
print("   看到 deltest:", "✅" if "deltest" in users else "❌")

# 3. CLI 删除
print()
print("3. CLI 删除 deltest")
out, err = cli(r'''
import sys
sys.path.insert(0, r"D:\deepseek文件区\manju\src")
from manju.core.auth import auth
ok, msg = auth.delete_user("deltest")
print("删除:", ok, msg)
''')
print("   ", out or err[:100])

time.sleep(0.3)

# 4. Web 看不到
st, body = http("GET", "/api/users", token=tok)
users2 = [u["name"] for u in json.loads(body).get("users", [])] if st == 200 else []
print("4. Web 用户列表:", users2)
print("   看不到 deltest:", "✅" if "deltest" not in users2 else "❌")

# 5. Web 创建，CLI 删除，Web 验证
print()
print("5. 反向：Web 创建 → CLI 删除 → Web 验证")
st, body = http("POST", "/api/users",
                {"username": "deltest2", "password": "Km4$nQx8vp",
                 "role": "viewer"}, tok)
print("   Web 创建:", st)

out, err = cli(r'''
import sys
sys.path.insert(0, r"D:\deepseek文件区\manju\src")
from manju.core.auth import auth
ok, msg = auth.delete_user("deltest2")
print("CLI 删除:", ok, msg)
''')
print("   ", out or err[:100])

time.sleep(0.3)
st, body = http("GET", "/api/users", token=tok)
users3 = [u["name"] for u in json.loads(body).get("users", [])] if st == 200 else []
print("   Web 用户列表:", users3)
print("   deltest2 已删除:", "✅" if "deltest2" not in users3 else "❌")

print()
print("=" * 68)
