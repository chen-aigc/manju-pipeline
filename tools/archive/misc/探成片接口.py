# -*- coding: utf-8 -*-
"""探成片页要用的接口。"""
import json
import sys
import urllib.parse
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
BASE = "http://127.0.0.1:8599"
NAME = urllib.parse.quote("断剑月白", safe="")


def get(path):
    r = urllib.request.urlopen(BASE + path, timeout=25)
    return json.loads(r.read().decode())


paths = [
    "/api/projects/" + NAME,
    "/api/projects/" + NAME + "/1",
    "/api/projects/" + NAME + "/1/shots",
    "/api/projects/" + NAME + "/1/subtitles",
    "/api/projects/" + NAME + "/1/cost",
    "/api/projects/" + NAME + "/1/todos",
    "/api/projects/" + NAME + "/1/timeline",
]

for p in paths:
    print("=" * 66)
    print(p)
    print("=" * 66)
    try:
        d = get(p)
        s = json.dumps(d, ensure_ascii=False, indent=2)
        print(s[:1500])
        if len(s) > 1500:
            print("... (共 %d 字符)" % len(s))
    except Exception as e:
        print("ERR:", str(e)[:140])
    print()
