# -*- coding: utf-8 -*-
"""检查前端读的字段，后端到底给不给。

这是 ESLint 查不出来、但实际最容易出的一类 bug：
前端写 data.shots.length，后端返回的是 data.shot_list —— 页面直接空白或报错，
而且是运行时才炸。

做法：
    1. 从每个 view 的 JS 源码里抠出「疑似数据字段访问」
       （形如 d.xxx / data.xxx / res.xxx / x.get("xxx")）
    2. 实际调对应 API 拿真实返回
    3. 递归收集返回里出现过的所有键名
    4. 报「前端用了但返回里从没出现」的字段
"""
import json
import re
import sys
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\deepseek文件区\manju\src\manju\web\static\app\js")
BASE = "http://127.0.0.1:8501"


def keys_of(obj, out=None, depth=0):
    """递归收集一个 JSON 结构里出现过的所有键名。"""
    if out is None:
        out = set()
    if depth > 6:
        return out
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.add(k)
            keys_of(v, out, depth + 1)
    elif isinstance(obj, list):
        for it in obj[:3]:      # 只看前几个，避免大列表拖慢
            keys_of(it, out, depth + 1)
    return out


def fetch(path):
    import urllib.parse
    # 中文项目名必须编码，否则 http.client 会因 ascii 编码失败
    path = urllib.parse.quote(path, safe="/:?=&")
    try:
        with urllib.request.urlopen(BASE + path, timeout=20) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception as e:  # noqa: BLE001
        return {"__error__": repr(e)[:120]}


# 每个页面用到的接口（和代码里的调用一致）
ENDPOINTS = {
    "home": ["/api/stats", "/api/projects", "/api/jobs?limit=10",
             "/api/spend", "/api/alerts", "/api/gpu", "/api/health"],
    "job": ["/api/jobs", "/api/jobs/queue", "/api/alerts"],
    "chapter": ["/api/projects", "/api/spend", "/api/logs/断剑月白"],
    "monitor": ["/api/health", "/api/gpu", "/api/spend", "/api/alerts",
                "/api/resources"],
    "audit": ["/api/audit/断剑月白/1", "/api/projects"],
    "logs": ["/api/logs/断剑月白", "/api/projects"],
    "usage": ["/api/spend", "/api/usage", "/api/usage/report/status"],
    "resources": ["/api/resources"],
    "trash": ["/api/trash"],
    "snapshots": ["/api/snapshots/断剑月白", "/api/projects"],
    "versions": ["/api/versions/断剑月白/1", "/api/projects"],
    "users": ["/api/users"],
    "memory": ["/api/memory/断剑月白", "/api/projects"],
    "settings": ["/api/settings", "/api/style", "/api/plugins",
                 "/api/capabilities", "/api/health"],
    "assets": ["/api/assets/断剑月白/1", "/api/projects"],
    "story": ["/api/projects/断剑月白/1/story", "/api/projects"],
    "ext3d": ["/api/3d/scenes"],
    "radio": ["/api/radio/schema", "/api/radio/providers"],
}

# 这些不是数据字段，别误报
IGNORE = {
    # JS 内置 / DOM
    "length", "map", "filter", "forEach", "push", "join", "slice", "split",
    "toFixed", "replace", "indexOf", "includes", "sort", "key", "value",
    "textContent", "innerHTML", "style", "className", "classList", "dataset",
    "appendChild", "removeChild", "addEventListener", "removeEventListener",
    "click", "onclick", "onchange", "oninput", "onerror", "src", "href",
    "then", "catch", "finally", "json", "status", "ok", "headers", "blob",
    "message", "name", "stack", "prototype", "constructor",
    # 常见配置/常量
    "type", "id", "label", "color", "mode", "index", "count", "total",
}

print("=" * 74)
print("前端字段 vs 后端返回")
print("=" * 74)

problems = []

for view, paths in ENDPOINTS.items():
    js_file = ROOT / "views" / (view + ".js")
    if not js_file.exists():
        continue
    src = js_file.read_text(encoding="utf-8")

    # 抠出「疑似字段访问」：xxx.field / xxx.get("field")
    cand = set()
    for m in re.finditer(r"\b(?:d|data|res|r|j|x|s|p|n|it|item|row|rec|v|o|"
                         r"st|sp|hl|pl|sy|ig|sl|cd)\s*\.\s*([a-zA-Z_]\w+)",
                         src):
        cand.add(m.group(1))
    for m in re.finditer(r"\.get\(\s*['\"]([a-zA-Z_]\w*)['\"]", src):
        cand.add(m.group(1))
    for m in re.finditer(r"\?\s*\.\s*([a-zA-Z_]\w+)", src):
        cand.add(m.group(1))

    cand -= IGNORE
    # 排除前端自己加的标记字段（以下划线开头）和 state 自身字段
    cand = {c for c in cand if not c.startswith("_")}
    cand -= {
        "selected", "projects", "data", "logEvents", "eventFilter",
        "expanded", "busy", "schema", "providers", "kind", "list",
        "match", "trim", "every", "open", "endsWith", "startsWith",
        "toUpperCase", "toLowerCase", "padStart", "padEnd", "concat",
        "reduce", "find", "some", "keys", "values", "entries",
    }
    # 只保留看起来像后端字段的（下划线命名 or 常见业务词）
    cand = {c for c in cand if "_" in c or len(c) > 3}

    # 收集这些接口返回里出现过的所有键
    got = set()
    errs = []
    for p in paths:
        d = fetch(p)
        if isinstance(d, dict) and "__error__" in d:
            errs.append((p, d["__error__"]))
            continue
        keys_of(d, got)

    missing = sorted(c for c in cand if c not in got)
    if errs:
        for p, e in errs:
            print("  ⚠️ %-10s 取不到 %s：%s" % (view, p, e[:60]))
    if missing:
        print("  ⚠️ %-10s 前端用了但返回里没有: %s" % (view, missing[:12]))
        problems.append((view, missing))
    else:
        print("  ✅ %-10s 字段都能对上（检查了 %d 个候选）" % (view, len(cand)))

print()
print("=" * 74)
if problems:
    print("可能有问题的页面：%d 个" % len(problems))
    for v, m in problems:
        print("  %s: %s" % (v, m[:10]))
else:
    print("✅ 所有页面字段都对得上")
