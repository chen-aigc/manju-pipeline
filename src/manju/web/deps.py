# -*- coding: utf-8 -*-
"""路由共用的请求级小工具（从 web/server.py 抽出）。

为什么单独放一个模块：
    中间件和 auth 路由都要「从请求里取 token」。
    如果放在 routers/auth.py，中间件就得反过来 import router 模块，
    而 router 模块又依赖 server 里的 app —— 形成环。
    放这里两边都只依赖它，没有环。

放什么：
    · 纯函数、无状态（只读 request）

不放什么：
    · 鉴权逻辑本身（在 core/auth.py）
    · 权限推断（_perm_for 依赖 PATH_PERMISSIONS 表，留在 server.py）
"""
from fastapi import Request


def client_token(request: Request) -> str:
    """从请求里取 token（header 优先，其次 query）。

    为什么不读 cookie：这个项目用 Authorization 头 + 前端存 localStorage。
    query 里的 _token 是给「下载/媒体链接」用的 —— 浏览器
    <a href> / <img src> 带不了自定义头，只能放 query。
    这带来一个已知风险：token 会出现在日志和 Referer 里，
    所以它只用于媒体类只读接口，写接口一律要求 header。
    """
    h = request.headers.get("authorization") or ""
    if h.lower().startswith("bearer "):
        return h[7:].strip()
    return request.query_params.get("_token") or ""


# 兼容旧名字：server.py 里原来叫 _client_token
_client_token = client_token

def current_user(request) -> str:
    """取当前登录用户名。

    不要用 payload.get("user")：那是客户端自己填的，可以随便写别人的名字，
    危险操作的审计记录就形同虚设。request.state.user 是鉴权中间件写进去的，
    客户端改不了。
    """
    try:
        u = getattr(request.state, "user", None)
        if isinstance(u, dict):
            return str(u.get("name") or "")
        if isinstance(u, str):
            return u
    except Exception:  # noqa: BLE001
        pass
    return ""

# 兼容旧名字
_current_user = current_user
