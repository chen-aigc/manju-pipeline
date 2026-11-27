# -*- coding: utf-8 -*-
import json
import sys
import urllib.parse
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
BASE = "http://127.0.0.1:8599"


def get(path):
    url = BASE + urllib.parse.quote(path, safe="/")
    r = urllib.request.urlopen(url, timeout=20)
    return json.loads(r.read().decode())


NAME = urllib.parse.quote("断剑月白", safe="")

for path in (
    "/api/jobs/725d20a4a3/progress",
    "/api/jobs/725d20a4a3/progress/summary",
    "/api/logs/" + NAME,
    "/api/projects/" + NAME + "/1/logs",
    "/api/logs",
):
    print("=" * 60)
    print(path)
    try:
        d = get(path)
        s = json.dumps(d, ensure_ascii=False, indent=2)
        print(s[:1500])
    except Exception as e:
        print("ERR:", str(e)[:150])
    print()
