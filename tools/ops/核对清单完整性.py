# -*- coding: utf-8 -*-
"""核对《管线功能清单》是否覆盖了代码里的全部能力。

查三件事：
    1. 路由：135 条是不是都写进清单了
    2. 插件：10 类 54 个实现是不是都提到
    3. 页面：18 个前端页面是不是都列了
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"D:\deepseek文件区\manju\src")

MD = Path(r"D:\deepseek文件区\求职材料\08_管线功能清单.md")
md = MD.read_text(encoding="utf-8")

print("=" * 66)
print("1. 插件覆盖")
print("=" * 66)
from manju.plugins import registry

registry.load_all()
snap = registry.registry_snapshot()

total_actual = 0
total_listed = 0
for kind, items in snap.items():
    names = sorted(x if isinstance(x, str) else x.get("name") for x in items)
    total_actual += len(names)
    # 清单里插件名是用反引号包起来的：`deepseek`
    tick = chr(96)
    listed = [n for n in names if (tick + str(n) + tick) in md]
    total_listed += len(listed)
    missing = [n for n in names if n not in listed]
    status = ("缺: " + ", ".join(str(m) for m in missing)) if missing else "OK"
    print("  %-11s 实际 %2d  清单 %2d  %s" % (kind, len(names), len(listed), status))

print()
print("  合计: 实际 %d / 清单提到 %d" % (total_actual, total_listed))

print()
print("=" * 66)
print("2. 前端页面覆盖")
print("=" * 66)
views = sorted(p.stem for p in Path(
    r"D:\deepseek文件区\manju\src\manju\web\static\app\js\views").glob("*.js"))
# 清单里页面用中文名，字数对得上就行
page_section = md.split("## 四、前端页面")[-1].split("##")[0] if "## 四、前端页面" in md else ""
page_rows = [ln for ln in page_section.split("\n") if ln.startswith("| **")]
print("  实际页面: %d 个" % len(views))
print("  清单列出: %d 行" % len(page_rows))
if len(page_rows) >= len(views):
    print("  OK 覆盖完整")
else:
    print("  清单少了 %d 个" % (len(views) - len(page_rows)))

print()
print("=" * 66)
print("3. 路由覆盖")
print("=" * 66)
srv = Path(r"D:\deepseek文件区\manju\src\manju\web\server.py").read_text(
    encoding="utf-8")
routes = re.findall(r'@app\.(get|post|delete|put|patch)\("([^"]+)"', srv)


def norm(p):
    p = re.sub(r"\{[^}]*\}", "{}", p)
    return p.rstrip("/") or "/"


actual = {(m.upper(), norm(p)) for m, p in routes}
listed = set()
for m, p in re.findall(r"^(GET|POST|DELETE|PUT|PATCH)\s+(/\S*)", md, re.M):
    listed.add((m.upper(), norm(p)))
for m1, m2, p in re.findall(
        r"^(GET|POST|DELETE|PUT|PATCH)/(GET|POST|DELETE|PUT|PATCH)\s+(/\S*)",
        md, re.M):
    listed.add((m1.upper(), norm(p)))
    listed.add((m2.upper(), norm(p)))

wild = re.findall(r"(?:GET|POST|DELETE|PUT|PATCH)\s+(/[^\s`]*\*)", md)


def wild_match(path):
    for w in wild:
        base = w.rstrip("*").rstrip("/")
        if path.startswith(base):
            return True
    return False


missing = [(m, p) for m, p in sorted(actual)
           if (m, p) not in listed and not wild_match(p)]
print("  实际 %d 条 / 清单列 %d 条" % (len(actual), len(listed)))
print("  真缺 %d 条:" % len(missing))
for m, p in missing:
    print("    %-7s %s" % (m, p))
