# -*- coding: utf-8 -*-
"""验证所有模块的跨进程同步。"""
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
        return e.code, e.read().decode()[:250]
    except Exception as e:
        return 0, repr(e)


def cli(code):
    r = subprocess.run([sys.executable, "-c", code],
                       capture_output=True, text=True, encoding="utf-8")
    return (r.stdout or "").strip(), (r.stderr or "").strip()


def main():
    st, body = http("POST", "/api/auth/login",
                    {"username": "admin", "password": ADMIN_PW})
    if st != 200:
        print("登录失败:", body[:100])
        return
    tok = json.loads(body)["token"]

    print("=" * 70)
    print("全部模块跨进程同步验证")
    print("=" * 70)

    # ---------- 1. alerts ----------
    print()
    print("1. alerts（告警）")
    st0, b0 = http("GET", "/api/alerts", token=tok)
    n0 = json.loads(b0).get("count", 0) if st0 == 200 else 0
    print("   Web 当前告警数:", n0)

    # CLI 发一条告警
    out, err = cli(r'''
import sys
sys.path.insert(0, r"D:\deepseek文件区\manju\src")
from manju.core.alerting import alerts
alerts.emit("test", "sync-check", "warn", "跨进程同步测试")
print("CLI 发告警: ok")
''')
    print("   CLI:", out or err[:80])
    time.sleep(0.4)

    st1, b1 = http("GET", "/api/alerts", token=tok)
    n1 = json.loads(b1).get("count", 0) if st1 == 200 else 0
    print("   Web 告警数:", n1)
    print("   同步:", "✅" if n1 > n0 else "❌")

    # ---------- 2. spend ----------
    print()
    print("2. spend（成本）")
    st, b = http("GET", "/api/spend", token=tok)
    today0 = json.loads(b).get("daily", {}).get("today", 0) if st == 200 else 0
    print("   Web 今日成本: ¥%s" % today0)

    out, err = cli(r'''
import sys
sys.path.insert(0, r"D:\deepseek文件区\manju\src")
from manju.core.spend import spend
spend.add_job_cost("cli-sync-job", "image", 1.2345)
spend._save()
print("CLI 记账: 1.2345")
''')
    print("   CLI:", out or err[:80])
    time.sleep(0.4)

    st, b = http("GET", "/api/spend", token=tok)
    today1 = json.loads(b).get("daily", {}).get("today", 0) if st == 200 else 0
    print("   Web 今日成本: ¥%s" % today1)
    print("   同步:", "✅" if today1 > today0 else "❌")
    print("   差值: ¥%.4f (应 1.2345)" % (today1 - today0))

    # ---------- 3. policy ----------
    print()
    print("3. rollback_policy（回滚策略）")
    st, b = http("GET", "/api/rollback/policy", token=tok)
    p0 = json.loads(b).get("default") if st == 200 else "?"
    print("   Web 当前策略:", p0)

    out, err = cli(r'''
import sys
sys.path.insert(0, r"D:\deepseek文件区\manju\src")
from manju.core.rollback_policy import policy
policy.set(default="wait")
print("CLI 设为 wait")
''')
    print("   CLI:", out or err[:80])
    time.sleep(0.4)

    st, b = http("GET", "/api/rollback/policy", token=tok)
    p1 = json.loads(b).get("default") if st == 200 else "?"
    print("   Web 当前策略:", p1)
    print("   同步:", "✅" if p1 == "wait" else "❌")

    # 改回
    cli(r'''
import sys
sys.path.insert(0, r"D:\deepseek文件区\manju\src")
from manju.core.rollback_policy import policy
policy.set(default="block")
''')

    # ---------- 4. jobs ----------
    print()
    print("4. jobs（任务）")
    st, b = http("GET", "/api/jobs?limit=100", token=tok)
    jobs0 = len(json.loads(b)) if st == 200 else 0
    print("   Web 任务数:", jobs0)

    # CLI 读任务列表（应该能看到 Web 创建的）
    out, err = cli(r'''
import sys
sys.path.insert(0, r"D:\deepseek文件区\manju\src")
from manju.core.store import JsonStore
from manju import config
from pathlib import Path
s = JsonStore(Path(config.PROJECTS_DIR) / "_jobs.json", default=lambda: [])
d = s.load()
print("CLI 读到任务数:", len(d))
''')
    print("   CLI:", out or err[:80])

    # ---------- 5. auth ----------
    print()
    print("5. auth（鉴权）—— 已验证过")
    st, b = http("GET", "/api/auth/status")
    print("   Web enabled:", json.loads(b).get("enabled"))

    print()
    print("=" * 70)
    print("验证完成")
    print("=" * 70)


if __name__ == "__main__":
    main()
