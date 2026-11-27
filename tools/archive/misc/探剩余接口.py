# -*- coding: utf-8 -*-
"""一次性摸清剩余几个简单页面的接口。"""
import json
import sys
import urllib.parse
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
BASE = "http://127.0.0.1:8599"
NAME = urllib.parse.quote("断剑月白", safe="")


def get(path):
    url = BASE + urllib.parse.quote(path, safe="/%")
    r = urllib.request.urlopen(url, timeout=25)
    return json.loads(r.read().decode())


paths = [
    "/api/logs/" + NAME,
    "/api/spend",
    "/api/resources",
    "/api/trash",
    "/api/snapshots/" + NAME,
    "/api/users",
    "/api/plugins",
    "/api/capabilities",
]

for p in paths:
    print("=" * 70)
    print(p)
    print("=" * 70)
    try:
        d = get(p.replace("%E6", "%E6"))
        s = json.dumps(d, ensure_ascii=False, indent=2)
        print(s[:1100])
        if len(s) > 1100:
            print("... 共 %d 字符" % len(s))
    except Exception as e:
        print("ERR:", str(e)[:160])
    print()
