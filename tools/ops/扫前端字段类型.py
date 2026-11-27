# -*- coding: utf-8 -*-
"""逐页检查：前端读的字段，后端给的到底是什么类型。

比"字段存不存在"更细一层：
    · 前端按字符串渲染的，后端给的是不是对象
    · 前端按数组遍历的，后端给的是不是 null
    · 前端做数字运算的，后端给的是不是 "0.0000" 这种字符串
"""
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
BASE = "http://127.0.0.1:8501"
NAME = urllib.parse.quote("断剑月白", safe="")


def get(path):
    try:
        with urllib.request.urlopen(BASE + path, timeout=20) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception as e:  # noqa: BLE001
        return {"__error__": repr(e)[:100]}


def check(label, obj, expect, path=""):
    """expect: 'str' | 'num' | 'arr' | 'obj'"""
    if isinstance(obj, dict) and "__error__" in obj:
        return [("接口失败", label + path, obj["__error__"])]
    problems = []
    t = type(obj).__name__
    if expect == "arr" and not isinstance(obj, list):
        problems.append((label, path or "(根)", "期望数组，实际 %s" % t))
    elif expect == "obj" and not isinstance(obj, dict):
        problems.append((label, path or "(根)", "期望对象，实际 %s" % t))
    elif expect == "num":
        # 数字字段给字符串是常见坑（"0.0000" 参与运算会变 NaN 或隐式转换）
        if isinstance(obj, bool) or not isinstance(obj, (int, float)):
            problems.append((label, path or "(根)", "期望数字，实际 %s: %r"
                             % (t, obj)))
    elif expect == "str":
        if isinstance(obj, (dict, list)):
            problems.append((label, path or "(根)", "期望标量，实际 %s（会渲染成 [object Object]）" % t))
    return problems


allp = []

# ---- 每页重点字段 ----
# home
d = get("/api/stats")
allp += check("home", d, "obj")
if isinstance(d, dict) and "totals" in d:
    allp += check("home", d["totals"], "obj", "totals")

# monitor
d = get("/api/health")
allp += check("monitor", d, "obj")
d = get("/api/gpu")
allp += check("monitor", d, "obj")

# usage
d = get("/api/spend")
allp += check("usage", d, "obj")
if isinstance(d, dict):
    allp += check("usage", d.get("daily"), "obj", "daily")
    daily = d.get("daily") or {}
    allp += check("usage", daily.get("today"), "num", "daily.today")
    allp += check("usage", daily.get("total"), "num", "daily.total")
    allp += check("usage", daily.get("days"), "arr", "daily.days")

# resources
d = get("/api/resources")
allp += check("resources", d, "obj")
if isinstance(d, dict):
    allp += check("resources", d.get("entries"), "arr", "entries")

# trash
d = get("/api/trash")
allp += check("trash", d, "obj")

# users
d = get("/api/users")
allp += check("users", d, "obj")

# settings
d = get("/api/settings")
allp += check("settings", d, "obj")

# memory
d = get("/api/memory/" + NAME)
allp += check("memory", d, "obj")

# assets
d = get("/api/assets/%s/1" % NAME)
allp += check("assets", d, "obj")
if isinstance(d, dict):
    allp += check("assets", d.get("shots"), "arr", "shots")
    allp += check("assets", d.get("summary"), "obj", "summary")

# story
d = get("/api/projects/%s/1/story" % NAME)
allp += check("story", d, "obj")
if isinstance(d, dict):
    allp += check("story", d.get("shots"), "obj", "shots")

# audit
d = get("/api/audit/%s/1" % NAME)
allp += check("audit", d, "obj")
if isinstance(d, dict):
    allp += check("audit", d.get("consistency"), "obj", "consistency")
    allp += check("audit", d.get("cluster"), "obj", "cluster")

# versions
d = get("/api/versions/%s/1" % NAME)
allp += check("versions", d, "obj")

# snapshots
d = get("/api/snapshots/" + NAME)
allp += check("snapshots", d, "obj")

# logs
d = get("/api/logs/" + NAME)
allp += check("logs", d, "obj")

# 3d / radio
d = get("/api/3d/scenes")
allp += check("ext3d", d, "obj")
d = get("/api/radio/schema")
allp += check("radio", d, "obj")
d = get("/api/radio/providers")
allp += check("radio", d, "obj")

# jobs / chapter
d = get("/api/jobs?limit=10")
allp += check("job", d, "arr")
d = get("/api/projects/%s/1" % NAME)
allp += check("chapter", d, "obj")
if isinstance(d, dict):
    allp += check("chapter", d.get("cost"), "obj", "cost")
    c = d.get("cost") or {}
    allp += check("chapter", c.get("known_yuan"), "num", "cost.known_yuan")
    allp += check("chapter", c.get("total_min_yuan"), "num", "cost.total_min_yuan")
    allp += check("chapter", c.get("by_stage"), "obj", "cost.by_stage")
    allp += check("chapter", d.get("shots"), "arr", "shots")

print("=" * 74)
print("逐页字段类型检查")
print("=" * 74)
if not allp:
    print("  ✅ 没发现类型问题")
else:
    seen = set()
    for label, path, why in allp:
        key = (label, path, why)
        if key in seen:
            continue
        seen.add(key)
        print("  ⚠️ %-10s %-24s %s" % (label, path, why))
