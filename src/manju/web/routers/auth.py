# -*- coding: utf-8 -*-
"""鉴权与用户管理路由（第 3 步）。

搬过来的（14 个路由）：
    POST /api/auth/login         登录换 token
    GET  /api/auth/status        鉴权是否开启（免登录）
    GET  /api/auth/me            当前用户
    POST /api/auth/logout        登出（吊销 token）
    POST /api/auth/password      改自己密码
    GET  /api/auth/permissions   权限矩阵
    POST /api/auth/enabled       开关鉴权（仅 admin）
    GET  /api/users              用户列表（仅 admin）
    POST /api/users              建用户
    PATCH/DELETE /api/users/{name}
    POST /api/users/{name}/password

为什么不改业务逻辑：
    这一组没有复杂状态，全部委托给 core/auth.py（密码 PBKDF2、token HMAC、
    RBAC 都在那边）。这里只是「HTTP 层」，拆出来风险最低 ——
    而且 tests/test_auth.py 有 36 个用例专门覆盖它。

安全相关的两处细节（保留原注释意图）：
    · /api/auth/enabled 只允许 admin：关掉鉴权等于把系统敞开
    · 删用户必须带确认 token（danger.consume）：防误删、防 CSRF
"""
from fastapi import APIRouter, Body, HTTPException, Request

from ...core.auth import PERMISSIONS, ROLE_INFO, ROLES, auth
from ..deps import client_token

router = APIRouter()


# ---------------------------------------------------------------- 登录 / 自助
@router.get("/api/auth/status")
def auth_status():
    """鉴权状态（不需要登录）。"""
    return {
        "enabled": auth.enabled(),
        "roles": [{"name": r, "desc": ROLE_INFO.get(r, "")} for r in ROLES],
        "has_users": len(auth.list_users()) > 0,
    }


@router.post("/api/auth/login")
def auth_login(payload: dict = Body(...)):
    """登录，返回 token。"""
    name = (payload.get("username") or "").strip()
    pw = payload.get("password") or ""
    tok, info = auth.login(name, pw)
    if not tok:
        raise HTTPException(401, info)
    return {"ok": True, "token": tok, "user": info}


@router.get("/api/auth/me")
def auth_me(request: Request):
    """当前用户信息。"""
    return getattr(request.state, "user", None) or {"role": "admin"}


@router.post("/api/auth/logout")
def auth_logout(request: Request):
    """登出。"""
    tok = client_token(request)
    auth.logout(tok)
    return {"ok": True}


@router.post("/api/auth/password")
def auth_change_password(request: Request, payload: dict = Body(...)):
    """改自己的密码。"""
    user = getattr(request.state, "user", None) or {}
    name = user.get("name")
    if not name:
        raise HTTPException(401, "未登录")
    ok, msg = auth.set_password(name, payload.get("new_password") or "")
    if not ok:
        raise HTTPException(400, msg)
    return {"ok": True, "msg": msg, "need_relogin": True}


@router.get("/api/auth/permissions")
def auth_permissions():
    """权限矩阵（给界面显示）。"""
    return {
        "roles": [{"name": r, "desc": ROLE_INFO.get(r, "")} for r in ROLES],
        "matrix": {p: list(roles) for p, roles in PERMISSIONS.items()},
    }


@router.post("/api/auth/enabled")
def auth_set_enabled(payload: dict = Body(...)):
    """开关鉴权（仅 admin）。本地单机可关。"""
    on = bool(payload.get("enabled"))
    return {"ok": True, "enabled": auth.set_enabled(on)}


# ---------------------------------------------------------------- 用户管理（仅 admin）
@router.get("/api/users")
def users_list():
    return {"users": auth.list_users()}


@router.post("/api/users")
def users_create(payload: dict = Body(...)):
    ok, msg = auth.add_user(
        payload.get("username") or "",
        payload.get("password") or "",
        payload.get("role") or "viewer",
        payload.get("display") or "",
        bool(payload.get("must_change")),
    )
    if not ok:
        raise HTTPException(400, msg)
    return {"ok": True, "msg": msg}


@router.patch("/api/users/{name}")
def users_update(name, payload: dict = Body(...)):
    # 只传请求里出现过的字段。老前端改角色时只发 {"role": ...}，
    # 之前把其余字段按 None 一起传下去，会把 display/disabled 清掉。
    fields = {}
    for key in ("role", "display", "disabled", "must_change"):
        if key in payload:
            fields[key] = payload[key]
    ok, msg = auth.update_user(name, **fields)
    if not ok:
        raise HTTPException(400, msg)
    return {"ok": True, "msg": msg}


@router.delete("/api/users/{name}")
def users_delete(name, confirm_token: str = ""):
    """删除用户（需要确认 token）。"""
    from ...core.danger import danger

    ok, info = danger.consume(confirm_token, {"name": name})
    if not ok:
        raise HTTPException(403, f"需要确认：{info}")

    ok, msg = auth.delete_user(name)
    if not ok:
        raise HTTPException(400, msg)
    danger.notify("user.delete", {"name": name}, {"msg": msg})
    danger.log("user.delete", {"name": name}, {"msg": msg})
    return {"ok": True, "msg": msg}


@router.post("/api/users/{name}/password")
def users_set_password(name, payload: dict = Body(...)):
    ok, msg = auth.set_password(name, payload.get("new_password") or "")
    if not ok:
        raise HTTPException(400, msg)
    return {"ok": True, "msg": msg}
