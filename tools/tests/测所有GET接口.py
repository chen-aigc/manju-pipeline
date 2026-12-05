# -*- coding: utf-8 -*-
"""扫描所有 GET API，逐个测试，找出会 500 的端点。"""
import json
import sys
import urllib.error
import urllib.request

sys.stdout.reconfigure(encoding='utf-8')

BASE = "http://127.0.0.1:8501"


def http(method, path, data=None, token=None, timeout=20):
    url = BASE + path
    body = None
    headers = {"Content-Type": "application/json"}
    if data is not None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, data=body, method=method,
                                 headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:300]
    except Exception as e:
        return 0, repr(e)


def main():
    # 登录
    st, body = http("POST", "/api/auth/login",
                    {"username": "admin", "password": "_3faij-45Ks3L63-9h"})
    if st != 200:
        print("登录失败：", st, body)
        return
    tok = json.loads(body)["token"]

    proj = urllib.parse.quote("断剑月白")
    ch = 1

    # 待测 GET 接口
    gets = [
        ("/api/health", None),
        ("/api/auth/status", False),
        ("/api/auth/me", tok),
        ("/api/auth/permissions", tok),
        ("/api/projects", tok),
        ("/api/stats", tok),
        ("/api/jobs", tok),
        ("/api/jobs/queue", tok),
        ("/api/progress/all", tok),
        ("/api/plugins", tok),
        ("/api/capabilities", tok),
        ("/api/gpu", tok),
        ("/api/spend", tok),
        ("/api/alerts", tok),
        ("/api/trash", tok),
        ("/api/resources", tok),
        ("/api/rollback/policy", tok),
        ("/api/rollback/waiting", tok),
        ("/api/confirm/pending", tok),
        ("/api/confirm/history", tok),
        ("/api/users", tok),
        ("/api/settings", tok),
        ("/api/radio/schema", tok),
        ("/api/memory/%s" % proj, tok),
        ("/api/logs/%s" % proj, tok),
        ("/api/snapshots/%s" % proj, tok),
        ("/api/versions/%s/%d" % (proj, ch), tok),
        ("/api/versions/%s/%d/script" % (proj, ch), tok),
        ("/api/projects/%s" % proj, tok),
        ("/api/projects/%s/%d" % (proj, ch), tok),
        ("/api/projects/%s/%d/story" % (proj, ch), tok),
        ("/api/projects/%s/%d/audit" % (proj, ch), tok),
        ("/api/projects/%s/%d/logs" % (proj, ch), tok),
        ("/api/assets/%s/%d" % (proj, ch), tok),
        ("/api/assets/%s/%d/shot_001" % (proj, ch), tok),
        ("/api/batch/ops", tok),
        ("/api/export/%s" % proj, tok),
    ]

    print("=" * 70)
    print("GET 接口测试")
    print("=" * 70)

    fails = []
    for path, t in gets:
        st, body = http("GET", path, token=t if t else None)
        mark = "✅" if st == 200 else ("⚠️" if st in (401, 403, 404) else "❌")
        extra = ""
        if st >= 500:
            fails.append((path, st, body))
            extra = "  " + body[:120]
        elif st in (401, 403, 404):
            extra = "  " + body[:80]
        print("  %s %-46s %s%s" % (mark, path, st, extra))

    print()
    print("=" * 70)
    print("结果：%d 个接口，%d 个 500 错误" % (len(gets), len(fails)))
    print("=" * 70)
    if fails:
        for p, s, b in fails:
            print("  ❌ %s" % p)
            print("     %s" % b[:250])


if __name__ == "__main__":
    import urllib.parse
    main()
