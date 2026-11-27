# -*- coding: utf-8 -*-
"""静态检查：每个 view 从 api.js 里 import 的东西，api.js 真的导出了吗。

为什么需要：
    node --check 只查语法，不解析 import。少一个导出的话，
    浏览器里会报 "does not provide an export named 'xxx'"，整页白屏，
    而且报错只在运行时出现。这里提前查出来。
"""
import re
import sys
from pathlib import Path

APP = Path(r"D:\deepseek文件区\manju\src\manju\web\static\app\js")
API = APP / "api.js"
UTILS = APP / "utils.js"


def exports_of(path):
    """从文件里抠出 export 的名字。"""
    t = path.read_text(encoding="utf-8")
    names = set()
    # export const X = / export function X / export async function X
    for m in re.finditer(r"^export\s+(?:const|let|var)\s+(\w+)", t, re.M):
        names.add(m.group(1))
    for m in re.finditer(r"^export\s+(?:async\s+)?function\s+(\w+)", t, re.M):
        names.add(m.group(1))
    for m in re.finditer(r"^export\s*\{([^}]*)\}", t, re.M | re.S):
        for part in m.group(1).split(","):
            n = part.strip().split(" as ")[-1].strip()
            if n:
                names.add(n)
    return names


def imports_of(path):
    """返回 [(源文件, [名字...])]"""
    t = path.read_text(encoding="utf-8")
    out = []
    for m in re.finditer(
            r"import\s*\{([^}]*)\}\s*from\s*['\"]([^'\"]+)['\"]", t):
        names = [x.strip().split(" as ")[0].strip()
                 for x in m.group(1).split(",") if x.strip()]
        out.append((m.group(2), names))
    return out


api_exports = exports_of(API)
utils_exports = exports_of(UTILS)
print("api.js 导出 %d 个：%s" % (len(api_exports), ", ".join(sorted(api_exports))))
print("utils.js 导出 %d 个：%s"
      % (len(utils_exports), ", ".join(sorted(utils_exports))))
print()

problems = []
for vf in sorted((APP / "views").glob("*.js")):
    for src, names in imports_of(vf):
        if src.endswith("api.js"):
            pool, label = api_exports, "api.js"
        elif src.endswith("utils.js"):
            pool, label = utils_exports, "utils.js"
        else:
            continue
        for n in names:
            if n not in pool:
                problems.append("%s 导入 %s 里的 %s —— 不存在"
                                % (vf.name, label, n))

if problems:
    print("❌ 发现问题：")
    for p in problems:
        print("  " + p)
else:
    print("✅ 所有 import 都能对上")
