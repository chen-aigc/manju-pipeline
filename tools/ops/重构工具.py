# -*- coding: utf-8 -*-
"""重构工具：用 AST 精确定位要搬走的函数/路由块。

为什么不用正则（前几步踩过的坑）：
    函数体后面可能跟注释、模块级赋值、类型别名，
    正则里写「下一个 def/@app/class」会漏（_chapter_dir 就是这样失败的）。
    ast 能直接给出 node.lineno / node.end_lineno，切得准。

提供的函数：
    cut_function(src, name)      切走一个顶层函数（含其上方紧邻注释）
    cut_routes(src, prefixes)    切走一批路由（装饰器 + 函数体整段）
    fix_rel_imports(code)        把 web/ 视角的相对导入改成 web/routers/ 视角
"""
import ast
import re


def _lines(src: str):
    return src.split("\n")


def cut_function(src: str, name: str):
    """切走顶层函数 name，返回 (新源码, 函数源码 或 None)。"""
    tree = ast.parse(src)
    lines = _lines(src)
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            start = node.lineno - 1
            # 往上吃掉紧邻的注释行（保持说明跟着函数走）
            while start > 0 and lines[start - 1].lstrip().startswith("#"):
                start -= 1
            end = node.end_lineno           # 1-based inclusive → 切片终点
            func = "\n".join(lines[start:end])
            new = lines[:start] + lines[end:]
            # 去掉连续空行（最多留两行）
            out = "\n".join(new)
            out = re.sub(r"\n{4,}", "\n\n\n", out)
            return out, func
    return src, None


def cut_routes(src: str, prefixes):
    """切走 URL 以 prefixes 之一开头的所有路由，返回 (新源码, [路由源码])。"""
    tree = ast.parse(src)
    lines = _lines(src)
    spans = []
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        matched = False
        for dec in node.decorator_list:
            call = dec if isinstance(dec, ast.Call) else None
            if not call:
                continue
            f = call.func
            if isinstance(f, ast.Attribute) and f.attr in ("get", "post", "put", "delete", "patch"):
                if call.args and isinstance(call.args[0], ast.Constant):
                    path = call.args[0].value
                    if isinstance(path, str) and any(path.startswith(p) for p in prefixes):
                        matched = True
        if matched:
            start = min(d.lineno for d in node.decorator_list) - 1
            spans.append((start, node.end_lineno))

    # 从后往前切，避免行号漂移
    blocks = []
    out_lines = list(lines)
    for start, end in sorted(spans, reverse=True):
        block = "\n".join(out_lines[start:end])
        blocks.append(block)
        del out_lines[start:end]
    blocks.reverse()
    src_out = re.sub(r"\n{4,}", "\n\n\n", "\n".join(out_lines))
    return src_out, blocks


def fix_rel_imports(code: str) -> str:
    """routers/*.py 比 server.py 深一层，相对导入要多一个点。"""
    pairs = [
        ("from ..core", "from ...core"),
        ("from ..plugins", "from ...plugins"),
        ("from .. import config", "from ... import config"),
        ("from ..config", "from ...config"),
        ("from .jobs", "from ..jobs"),
        ("from .paths", "from ..paths"),
        ("from .state", "from ..state"),
        ("from .deps", "from ..deps"),
    ]
    for old, new in pairs:
        code = code.replace(old, new)
    return code


def to_router(code: str) -> str:
    """@app.get(...) → @router.get(...)（只改第一个装饰器）。"""
    return re.sub(r"@app\.", "@router.", code, count=1)
