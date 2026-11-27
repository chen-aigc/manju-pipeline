# -*- coding: utf-8 -*-
"""探监控页要用的接口。"""
import json
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
BASE = "http://127.0.0.1:8599"


def get(path):
    r = urllib.request.urlopen(BASE + path, timeout=20)
    return json.loads(r.read().decode())


for path in (
    "/api/health",
    "/api/gpu",
    "/api/spend",
    "/api/alerts",
    "/api/resources",
    "/api/progress/all",
):
    print("=" * 66)
    print(path)
    print("=" * 66)
    try:
        d = get(path)
        s = json.dumps(d, ensure_ascii=False, indent=2)
        print(s[:1600])
        if len(s) > 1600:
            print("... (共 %d 字符)" % len(s))
    except Exception as e:
        print("ERR:", str(e)[:180])
    print()
