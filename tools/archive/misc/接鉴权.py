# -*- coding: utf-8 -*-
"""给 Web 加鉴权中间件 + 登录/用户管理 API。

策略：
    - 鉴权关闭时（默认，本地单机）：所有请求当 admin 放行
    - 鉴权开启时：除白名单外，都要带有效 token
    - token 通过 Authorization: Bearer <tok> 或 ?_token=<tok> 传
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\web\server.py'
t = io.open(P, encoding='utf-8').read()
orig = len(t)
changes = []

# ---------- 1. 加鉴权依赖 ----------
OLD_IMPORT = '''from .. import config
from ..core import integrity
from .jobs import JobManager'''

NEW_IMPORT = '''from .. import config
from ..core import integrity
from ..core.auth import auth, ROLES, ROLE_INFO, PERMISSIONS
from .jobs import JobManager'''

if OLD_IMPORT in t:
    t = t.replace(OLD_IMPORT, NEW_IMPORT, 1)
    changes.append("导入 auth")


# ---------- 2. 加鉴权辅助函数（在 PROJECTS 定义之后插入） ----------
ANCHOR = '''app = FastAPI(title="漫剧工厂", docs_url="/api/docs")
manager = JobManager(PROJECTS)'''

AUTH_HELPERS = '''app = FastAPI(title="漫剧工厂", docs_url="/api/docs")
manager = JobManager(PROJECTS)


# ---------------------------------------------------------------- 鉴权
# 不需要登录就能访问的路径
AUTH_WHITELIST = {
    "/", "/index.html", "/favicon.ico",
    "/api/health", "/api/auth/status", "/api/auth/login",
    "/api/docs", "/openapi.json",
}

# 路径前缀 → 权限点
PATH_PERMISSIONS = [
    # 只读
    ("/api/health", "health.read"),
    ("/api/projects", "project.read"),
    ("/api/stats", "project.read"),
    ("/api/estimate", "project.read"),
    ("/api/jobs", "job.read"),
    ("/api/progress", "job.read"),
    ("/api/memory", "project.read"),
    ("/api/logs", "job.read"),
    ("/api/plugins", "plugins.read"),
    ("/api/capabilities", "plugins.read"),
    ("/api/gpu", "gpu.read"),
    ("/api/spend", "spend.read"),
    ("/api/alerts", "spend.read"),
    ("/api/versions", "version.read"),
    ("/api/snapshots", "snapshot.read"),
    ("/api/radio", "plugins.read"),
    ("/media", "media.read"),
    ("/thumb", "media.read"),
]


def _client_token(request):
    """从请求里取 token（header 优先，其次 query）。"""
    h = request.headers.get("authorization") or ""
    if h.lower().startswith("bearer "):
        return h[7:].strip()
    return request.query_params.get("_token") or ""


def _perm_for(method, path):
    """按方法+路径推断所需权限。"""
    # 精确的前缀匹配（长的优先）
    read_perm = "project.read"
    for prefix, perm in PATH_PERMISSIONS:
        if path == prefix or path.startswith(prefix + "/") or path.startswith(prefix + "?"):
            read_perm = perm
            break

    if method in ("GET", "HEAD", "OPTIONS"):
        return read_perm

    # 写操作：按路径细分
    if path.startswith("/api/jobs"):
        if "/cancel" in path:
            return "job.cancel"
        if "/priority" in path:
            return "job.priority"
        if "/concurrency" in path:
            return "job.concurrency"
        return "job.submit"
    if path.startswith("/api/settings"):
        return "settings.write"
    if path.startswith("/api/alerts/budget"):
        return "budget.write"
    if "/ratelimit" in path:
        return "ratelimit.write"
    if "/upload" in path:
        return "upload.write"
    if "/retry" in path:
        return "job.submit"
    if "/story" in path:
        return "version.write"
    if "/audit" in path:
        return "audit.read"
    if "/choose" in path:
        return "version.choose"
    if path.startswith("/api/versions"):
        return "version.write"
    if path.startswith("/api/snapshots"):
        if method == "DELETE":
            return "snapshot.delete"
        if "/restore" in path:
            return "snapshot.restore"
        return "snapshot.create"
    if path.startswith("/api/users"):
        return "user.write"
    if method == "DELETE":
        return "project.delete"
    if path.startswith("/api/memory"):
        return "project.delete"

    # 默认：写操作按 operator 处理
    return "job.submit"


@app.middleware("http")
async def auth_middleware(request: Request, call_next):
    """统一鉴权中间件。"""
    path = request.url.path
    method = request.method

    # 白名单
    if path in AUTH_WHITELIST or path.startswith("/api/auth/") and path != "/api/auth/me":
        return await call_next(request)

    # 鉴权关闭：直接放行
    if not auth.enabled():
        request.state.user = {"name": "local", "role": "admin",
                              "display": "本机"}
        return await call_next(request)

    # 校验 token
    tok = _client_token(request)
    user = auth.verify(tok)
    if not user:
        return JSONResponse(
            {"detail": "未登录或登录已过期", "need_login": True},
            status_code=401)

    request.state.user = user

    # 权限检查
    perm = _perm_for(method, path)
    if not auth.can(user, perm):
        return JSONResponse(
            {"detail": "权限不足：需要 %s（当前角色 %s）"
                       % (perm, user.get("role")),
             "perm": perm},
            status_code=403)

    return await call_next(request)


# ---------------------------------------------------------------- 登录 / 用户管理
@app.get("/api/auth/status")
def auth_status():
    """鉴权状态（不需要登录）。"""
    return {
        "enabled": auth.enabled(),
        "roles": [{"name": r, "desc": ROLE_INFO.get(r, "")} for r in ROLES],
        "has_users": len(auth.list_users()) > 0,
    }


@app.post("/api/auth/login")
def auth_login(payload: dict = Body(...)):
    """登录，返回 token。"""
    name = (payload.get("username") or "").strip()
    pw = payload.get("password") or ""
    tok, info = auth.login(name, pw)
    if not tok:
        raise HTTPException(401, info)
    return {"ok": True, "token": tok, "user": info}


@app.get("/api/auth/me")
def auth_me(request: Request):
    """当前用户信息。"""
    return getattr(request.state, "user", None) or {"role": "admin"}


@app.post("/api/auth/logout")
def auth_logout(request: Request):
    """登出。"""
    tok = _client_token(request)
    auth.logout(tok)
    return {"ok": True}


@app.post("/api/auth/password")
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


# ---------------------------------------------------------------- 用户管理（仅 admin）
@app.get("/api/users")
def users_list():
    return {"users": auth.list_users()}


@app.post("/api/users")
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


@app.patch("/api/users/{name}")
def users_update(name, payload: dict = Body(...)):
    ok, msg = auth.update_user(
        name,
        role=payload.get("role"),
        display=payload.get("display"),
        disabled=payload.get("disabled"),
        must_change=payload.get("must_change"),
    )
    if not ok:
        raise HTTPException(400, msg)
    return {"ok": True, "msg": msg}


@app.delete("/api/users/{name}")
def users_delete(name):
    ok, msg = auth.delete_user(name)
    if not ok:
        raise HTTPException(400, msg)
    return {"ok": True, "msg": msg}


@app.post("/api/users/{name}/password")
def users_set_password(name, payload: dict = Body(...)):
    ok, msg = auth.set_password(name, payload.get("new_password") or "")
    if not ok:
        raise HTTPException(400, msg)
    return {"ok": True, "msg": msg}


@app.get("/api/auth/permissions")
def auth_permissions():
    """权限矩阵（给界面显示）。"""
    return {
        "roles": [{"name": r, "desc": ROLE_INFO.get(r, "")} for r in ROLES],
        "matrix": {p: list(roles) for p, roles in PERMISSIONS.items()},
    }


@app.post("/api/auth/enabled")
def auth_set_enabled(payload: dict = Body(...)):
    """开关鉴权（仅 admin）。本地单机可关。"""
    on = bool(payload.get("enabled"))
    return {"ok": True, "enabled": auth.set_enabled(on)}
'''

if ANCHOR in t:
    t = t.replace(ANCHOR, AUTH_HELPERS, 1)
    changes.append("鉴权中间件 + 登录/用户 API")

io.open(P, 'w', encoding='utf-8').write(t)
print("修改:")
for c in changes:
    print("  -", c)
print()
print("文件长度:", orig, "->", len(t))
