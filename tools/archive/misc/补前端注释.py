# -*- coding: utf-8 -*-
"""给前端三个工具模块的导出函数补注释。

选这三个是因为它们被所有页面引用：
    utils.js   基础工具（转义、提示、格式化、建元素）
    api.js     认证 + 统一请求
    router.js  路由和离场清理

17 个页面的 render() 不再单独加 —— 每个文件顶部已经写了这一页干什么，
函数本身写「渲染页面」是废话。
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

JS = Path(r"D:\deepseek文件区\manju\src\manju\web\static\app\js")

# (文件, 函数名, 注释)
DOCS = [
    # ---- utils.js ----
    ("utils.js", "esc", "HTML 转义。插值到 innerHTML 前必须过一遍，防 XSS。"),
    ("utils.js", "toast", "右下角弹一条提示，ms 毫秒后自动消失。"),
    ("utils.js", "fmtNum", "数字加千分位，可指定小数位。"),
    ("utils.js", "fmtBytes", "字节数转成人类可读（KB/MB/GB）。"),
    ("utils.js", "fmtTime", "时间戳转「MM-DD HH:mm」，解析失败返回原值。"),
    ("utils.js", "el", "建元素。比 innerHTML 安全，比 createElement 好写。"),
    ("utils.js", "mount", "把节点数组挂到容器（先清空）。"),
    ("utils.js", "table", "建表格：cols 定义列，rows 是对象数组，空数据给占位文字。"),

    # ---- api.js ----
    ("api.js", "getToken", "从 localStorage 取登录 token（隐私模式下返回空串）。"),
    ("api.js", "setToken", "存/删登录 token。传空值等于登出。"),
    ("api.js", "authHeaders", "组请求头：默认 JSON，有 token 就带上 Authorization。"),
    ("api.js", "api", "统一请求入口：拼 header、解析 JSON、失败时抛出后端的 detail。"),

    # ---- router.js ----
    ("router.js", "route", "注册一个路由（path → {title, group, render}）。"),
    ("router.js", "go", "跳到某个页面。已经在那一页就原地重渲染。"),
    ("router.js", "currentPath", "当前 hash 对应的路径，不带前面的 #/。"),
    ("router.js", "start", "启动路由：监听 hashchange，渲染首页。"),
]

print("=" * 70)
print("给前端工具函数补注释")
print("=" * 70)

done = 0
skip = 0

for fname, fn, doc in DOCS:
    p = JS / fname
    if not p.exists():
        print("  ⚠️ 文件不存在:", fname)
        continue
    lines = p.read_text(encoding="utf-8").split("\n")

    # 找到 `export function xxx(` 或 `export async function xxx(`
    target = None
    for i, ln in enumerate(lines):
        if re.match(r"^export\s+(?:async\s+)?function\s+%s\s*\(" % re.escape(fn), ln):
            target = i
            break
    if target is None:
        print("  ⚠️ 找不到函数 %s.%s" % (fname, fn))
        continue

    # 已经紧挨着有注释就跳过
    prev = lines[target - 1].strip() if target > 0 else ""
    if prev.startswith("//") or prev.startswith("*") or prev.startswith("/**"):
        skip += 1
        continue

    # 插入一行 // 注释
    lines.insert(target, "// %s" % doc)
    p.write_text("\n".join(lines), encoding="utf-8")
    done += 1
    print("  ✅ %-12s %s" % (fname, fn))

print()
print("  补了 %d 个，跳过 %d 个（已有注释）" % (done, skip))

# 语法检查
import subprocess
bad = []
for f in [JS / "utils.js", JS / "api.js", JS / "router.js"]:
    r = subprocess.run(["node", "--check", str(f)], capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        bad.append((f.name, (r.stderr or "")[:200]))
if bad:
    for name, err in bad:
        print("  ❌ %s 语法错误: %s" % (name, err))
else:
    print("  ✅ 三个文件语法全部通过")
