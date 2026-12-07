# -*- coding: utf-8 -*-
"""前端 API 调用自检：views/*.js 里调用的 Api.method 必须在 api.js 里定义过。

为什么需要这条测试：
    2026-12-07 审核页线上报错 "Assets.list is not a function" ——
    前端拆 27 个模块时 api.js 漏了一个方法，但没有任何测试会发现它，
    只有人点到那个页面、且那个异步分支真的执行到，才会炸。

    这类错误纯静态就能查出来：解析 api.js 的 `export const X = { ... }`，
    再扫所有 JS 里的 `Xxx.method(` 调用，比对方法名是否存在。

注意：
    只检查「大写开头的模块名」，避免把 `state.foo(` / `Math.max(` 之类误报；
    api.js 自身不扫（它定义模块）。
"""
import re
import sys
from pathlib import Path

import pytest

sys.stdout.reconfigure(encoding="utf-8")

JS_DIR = Path(__file__).resolve().parents[1] / "src" / "manju" / "web" / "static" / "app" / "js"

# 定义块形如：
#   export const Assets = {
#     get: (...) => ...
#   };
DEF_RE = re.compile(r"export const (\w+)\s*=\s*\{(.*?)\n\};", re.S)
KEY_RE = re.compile(r"^\s{2}(\w+)\s*:", re.M)
USE_RE = re.compile(r"\b([A-Z]\w+)\.(\w+)\s*\(")


def _load_defs():
    api = JS_DIR / "api.js"
    assert api.exists(), "找不到 api.js: %s" % api
    text = api.read_text(encoding="utf-8")
    return {
        m.group(1): set(KEY_RE.findall(m.group(2)))
        for m in DEF_RE.finditer(text)
    }


def test_js_dir_exists():
    assert JS_DIR.is_dir(), "前端 JS 目录不存在: %s" % JS_DIR


def test_api_defs_not_empty():
    defs = _load_defs()
    assert len(defs) >= 20, "api.js 只解析出 %d 个模块，正则可能失配" % len(defs)
    assert "Assets" in defs and "Review" in defs


def test_no_call_to_undefined_api_method():
    """所有 views 里对 API 模块的方法调用都必须有定义。"""
    defs = _load_defs()
    problems = []
    for f in sorted(JS_DIR.rglob("*.js")):
        if f.name == "api.js":
            continue
        text = f.read_text(encoding="utf-8")
        for m in USE_RE.finditer(text):
            mod, meth = m.group(1), m.group(2)
            if mod not in defs:
                continue
            if meth not in defs[mod]:
                line = text[: m.start()].count("\n") + 1
                problems.append("%s:%d 调用了 %s.%s（api.js 里没有）" % (f.name, line, mod, meth))

    assert not problems, "前端调用了未定义的 API 方法：\n  " + "\n  ".join(problems)


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
