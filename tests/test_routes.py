# -*- coding: utf-8 -*-
"""路由表的健康检查：防重复注册、防孤立装饰器。

背景（2026-11-27 真实翻车）
---------------------------
加 /api/statecheck 新接口时，编辑动作留下了一个孤立装饰器：

    @app.get("/api/memory/{name}")        <- 下面没有函数体

    @app.post("/api/review/{name}/{chapter}/{shot_id}")
    def review_toggle(name, chapter, shot_id: int, ...):
        ...

Python 的装饰器是「贴到下面第一个 def 上」，于是：
    GET /api/memory/{name}  →  实际绑定到 review_toggle
    review_toggle 的签名是 (name, chapter, shot_id)，
    访问 /api/memory/xxx 就返回

        422 {"detail":[{"loc":["query","chapter"],"msg":"Field required"},
                       {"loc":["query","shot_id"],"msg":"Field required"}]}

这个错很隐蔽：
    · 服务能正常启动，不报任何错
    · 只有访问题到那个具体路由才会 422
    · 错误信息说的是「缺查询参数」，跟真实原因（路由串了）毫无关系
    · 最后是 tests/test_api_content.py::TestMemory::test_memory_get 抓出来的

所以加两类自动检查，以后编辑 server.py 手滑能立刻发现：
    1. AST 层：模块级不允许出现「孤立装饰器」（装饰器表达式后面不跟函数）
    2. 路由层：不允许 (方法, 路径) 重复注册
"""
import ast
import re
from pathlib import Path

from manju.web import server

SERVER_PY = (Path(__file__).resolve().parent.parent
             / "src" / "manju" / "web" / "server.py")


def _tree():
    return ast.parse(SERVER_PY.read_text(encoding="utf-8"))


class TestNoOrphanDecorator:
    """模块级不允许出现孤立装饰器。"""

    def test_no_dangling_route_decorator(self):
        """检查 server.py 里有没有「装饰器下面没有函数」的情况。

        做法：遍历模块顶层的每个节点，
        如果它是表达式语句 + 一次函数调用（形如 app.get("...")），
        说明这个装饰器没贴到任何函数上 —— 就是孤立装饰器。
        """
        dangling = []
        for node in _tree().body:
            if not isinstance(node, ast.Expr):
                continue
            v = node.value
            if not isinstance(v, ast.Call):
                continue
            fn = v.func
            name = ""
            if isinstance(fn, ast.Attribute):
                name = fn.attr
            elif isinstance(fn, ast.Name):
                name = fn.id
            # route 装饰器的名字是 get/post/delete/put/patch
            if name in ("get", "post", "delete", "put", "patch"):
                dangling.append((node.lineno, ast.unparse(v)[:60]))

        assert not dangling, (
            "发现孤立装饰器（装饰器后面没有函数，会把路由绑到下一个函数上）：\n"
            + "\n".join("  第 %d 行: %s" % d for d in dangling)
        )

    def test_every_route_decorator_has_matching_params(self):
        """路由路径里的 {name} 必须在函数签名里出现同名参数。

        装饰器串错的时候，路径参数和函数签名会对不上，
        这条能抓到「路径说的是 memory 但函数要 chapter/shot_id」这种。
        """
        tree = _tree()
        bad = []
        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if not node.decorator_list:
                continue
            params = {a.arg for a in node.args.args}
            for dec in node.decorator_list:
                if not isinstance(dec, ast.Call) or not dec.args:
                    continue
                arg = dec.args[0]
                if not isinstance(arg, ast.Constant) or not isinstance(
                        arg.value, str):
                    continue
                path = arg.value
                if not path.startswith("/api"):
                    continue
                wanted = set(re.findall(r"\{([^}:]+)", path))
                # FastAPI 的 :path 转换器写法（/media/{path:path}）
                missing = wanted - params
                if missing:
                    bad.append((node.lineno, node.name, path,
                                sorted(missing)))
        assert not bad, (
            "路由路径的参数和函数签名对不上：\n"
            + "\n".join("  第 %d 行 %s %s 缺参数 %s" % b for b in bad)
        )


class TestNoDuplicateRoute:
    """同一 (方法, 路径) 不允许注册两次。"""

    def test_no_duplicate_method_path(self):
        seen = {}
        dups = []
        for r in server.app.routes:
            path = getattr(r, "path", "")
            if not path.startswith("/api"):
                continue
            for m in (getattr(r, "methods", set()) or set()):
                key = (m, path)
                if key in seen:
                    dups.append(key)
                seen[key] = True
        assert not dups, "重复注册的路由：%r" % (dups,)

    def test_route_count_is_reasonable(self):
        """路由数量别无故掉一半（防止重构时漏掉整段）。

        当前 139 个操作。留宽一点，只挡「大规模丢失」这种事故。

        为什么用 openapi() 而不是遍历 app.routes：
            FastAPI 新版的 include_router 是懒展开的 ——
            app.routes 里存的是 _IncludedRouter 占位对象（没有 path），
            直接遍历会漏掉「拆到 routers/ 里的路由」，测试假红。
            openapi() 会把全部路由展开，且与 FastAPI 版本无关。
        """
        spec = server.app.openapi()
        n = sum(len(v) for v in spec["paths"].values())
        assert n >= 130, "REST 路由只剩 %d 个操作，疑似整段丢失" % n

    def test_key_endpoints_exist(self):
        """几个关键路由必须存在（防止编辑误删）。"""
        paths = set(server.app.openapi()["paths"].keys())
        must = [
            "/api/health",
            "/api/projects",
            "/api/memory/{name}",
            "/api/audit/{name}/{chapter}",
            "/api/review/{name}/{chapter}",
            "/api/statecheck/{name}/{chapter}",
            "/api/assets/{name}/{chapter}",
        ]
        missing = [p for p in must if p not in paths]
        assert not missing, "关键路由不见了：%r" % (missing,)
