# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""拆分工具（在副本 manju_split2 里用；该副本已归档到 `_旧项目归档_20270102`）。

和上一轮拆 server.py 的 tools/ops/重构工具.py 相比，多两件事：
    1. split_routes_by_prefix：按 URL 前缀把路由分到不同模块（一次生成多个文件）
    2. move_methods_to_mixin：把类里的若干方法搬成 mixin 类（拆 orchestrator 用）

都基于 ast 的 lineno/end_lineno，不用正则（正则切函数踩过坑）。
"""
import ast
import re


def _lines(src):
    return src.split("\n")


def cut_function(src, name):
    """切走顶层函数，返回 (新源码, 函数源码)。"""
    tree = ast.parse(src)
    lines = _lines(src)
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            start = node.lineno - 1
            while start > 0 and lines[start - 1].lstrip().startswith("#"):
                start -= 1
            end = node.end_lineno
            func = "\n".join(lines[start:end])
            out = "\n".join(lines[:start] + lines[end:])
            return re.sub(r"\n{4,}", "\n\n\n", out), func
    return src, None


def collect_routes(src):
    """返回 [(path, methods, start, end, source)]，按出现顺序。"""
    tree = ast.parse(src)
    lines = _lines(src)
    out = []
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dec in node.decorator_list:
            if not isinstance(dec, ast.Call):
                continue
            f = dec.func
            if isinstance(f, ast.Attribute) and f.attr in ("get", "post", "put", "delete", "patch"):
                if dec.args and isinstance(dec.args[0], ast.Constant):
                    path = dec.args[0].value
                    start = min(d.lineno for d in node.decorator_list) - 1
                    out.append((path, f.attr, start, node.end_lineno,
                                "\n".join(lines[start:node.end_lineno])))
    return out


def split_routes(src, groups: dict):
    """按前缀把路由分进多个模块。

    groups: {模块名: 前缀元组}
    返回: (剩余源码, {模块名: [路由源码...]})
    """
    routes = collect_routes(src)
    assign = {}
    for path, _m, start, end, code in routes:
        for mod, prefixes in groups.items():
            if any(path.startswith(p) for p in prefixes):
                assign.setdefault(mod, []).append((start, end, code))
                break
    # 从后往前切（必须把所有模块的区间合起来全局倒序，
    # 否则先删 A 模块会让 B 模块的行号全部偏移 —— 这个 bug 把文件切坏过一次）
    lines = _lines(src)
    all_spans = [s for spans in assign.values() for s in spans]
    for start, end, _ in sorted(all_spans, key=lambda x: -x[0]):
        del lines[start:end]
    rest = re.sub(r"\n{4,}", "\n\n\n", "\n".join(lines))
    result = {mod: [c for _, _, c in spans] for mod, spans in assign.items()}
    return rest, result


def fix_rel_imports(code):
    """把 server.py 视角的相对导入改成 routers/ 视角（多一层）。"""
    pairs = [
        ("from ..core", "from ...core"),
        ("from ..plugins", "from ...plugins"),
        ("from .. import config", "from ... import config"),
        ("from ..config", "from ...config"),
        ("from .jobs", "from ..jobs"),
        ("from .paths", "from ..paths"),
        ("from .state", "from ..state"),
        ("from .deps", "from ..deps"),
        ("from .helpers", "from ..helpers"),
    ]
    for old, new in pairs:
        code = code.replace(old, new)
    return code


def wrap_router(code):
    """@app.X → @router.X（只改首个装饰器）。"""
    return re.sub(r"@app\.", "@router.", code, count=1)


def cut_methods(src: str, class_name: str, method_names):
    """从一个类里切走若干方法，返回 (新源码, 方法源码拼接)。

    方法保留原有缩进，方便直接塞进 mixin 类（同为 4 空格缩进）。
    """
    tree = ast.parse(src)
    lines = _lines(src)
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            spans = []
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                        and item.name in method_names:
                    start = item.lineno - 1
                    # 吃掉方法上方紧邻的注释
                    while start > node.lineno and lines[start - 1].lstrip().startswith("#"):
                        start -= 1
                    spans.append((start, item.end_lineno))
            if not spans:
                return src, None
            methods = "\n\n".join("\n".join(lines[s:e]) for s, e in spans)
            for s, e in sorted(spans, reverse=True):
                del lines[s:e]
            # 去掉类里留下的连续空行
            out = re.sub(r"\n{4,}", "\n\n\n", "\n".join(lines))
            return out, methods
    return src, None
