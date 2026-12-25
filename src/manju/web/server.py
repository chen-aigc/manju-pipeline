# -*- coding: utf-8 -*-
"""FastAPI 后端：任务提交、进度、预览、修补、设置。

路由一览：
    GET  /                      首页
    GET  /api/health            健康检查
    GET  /api/projects          项目列表
    POST /api/jobs              提交任务
    GET  /api/jobs              任务列表
    GET  /api/jobs/{id}         任务详情（轮询用）
    POST /api/jobs/{id}/cancel  取消
    GET  /api/projects/{name}   项目详情（集数、成本）
    GET  /api/projects/{name}/{chapter}          单集详情
    POST /api/projects/{name}/{chapter}/retry    重做出错项
    POST /api/projects/{name}/{chapter}/upload   上传人工素材
    GET  /api/settings          读配置
    POST /api/settings          改配置
    GET  /media/{path}          视频/图片（支持 Range）
"""
import logging
import threading
import time
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .. import config
from ..core.auth import auth
from .paths import STATIC_DIR
from .paths import projects_dir
from .deps import client_token as _client_token  # noqa: E402

class _ClientDisconnectNoiseFilter(logging.Filter):
    """过滤 Windows 上「客户端中途断开视频流」产生的 asyncio 刷屏 traceback。

    典型场景：浏览器拖视频进度条 / 切走页面 / 关标签页 → /media 的 Range 流被对端 RST，
    asyncio 在 _ProactorBasePipeTransport._call_connection_lost 里抛
    ConnectionResetError [WinError 10054]，并把整段堆栈按 ERROR 打出。
    这是客户端主动断开，不是服务端故障；从 asyncio logger 里滤掉它，其它异常照常输出。
    """

    def filter(self, record):
        """丢掉客户端断连这一类的 asyncio 日志记录。"""
        exc = record.exc_info[1] if record.exc_info else None
        if isinstance(exc, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
            return False
        msg = record.getMessage()
        if "_call_connection_lost" in msg or "_ProactorBasePipeTransport" in msg:
            return False
        return True


def _install_client_disconnect_filter():
    """把断连噪声过滤器挂到 asyncio logger 上（重复 import 不重复挂）。"""
    lg = logging.getLogger("asyncio")
    if not any(isinstance(f, _ClientDisconnectNoiseFilter) for f in lg.filters):
        lg.addFilter(_ClientDisconnectNoiseFilter())


_install_client_disconnect_filter()

app = FastAPI(title="漫剧工厂", docs_url="/api/docs")


def _startup_backup():
    """启动时在后台补一次备份（今天没备过才做）。

    放线程里是因为备份要读写 200KB 文件，同步做会拖慢启动；
    而且备份失败了也不该影响服务起来。
    """
    try:
        from ..core import backup as _bk
        _bk.auto_backup()
    except Exception as exc:  # noqa: BLE001
        print(f"[备份] 启动备份失败（不影响服务）：{exc!r}")


threading.Thread(target=_startup_backup, name="startup-backup",
                 daemon=True).start()


# ---------------------------------------------------------------- 鉴权
# 不需要登录就能访问的路径（精确匹配）
AUTH_WHITELIST = {
    "/", "/index.html", "/favicon.ico",
    "/api/health", "/api/auth/status", "/api/auth/login",
    "/api/docs", "/openapi.json",
    # 多机成本上报：请求来自没有登录态的子机器，
    # 靠 SPEND_REPORT_KEY 请求头鉴权（接口内部自己校验），
    # 不能走 RBAC —— 子机器没有 token
    "/api/usage/report",
}

# 不需要登录就能访问的路径前缀。
#
# 为什么必须放行 /static/：
#   前端拆成 27 个文件之后，index.html 只有 1.4 KB，CSS 和 JS 全在
#   /static/app/ 下。只放行 "/" 的话，登录态没建立时静态资源全返回 401，
#   浏览器拿不到 CSS 和 JS，页面只剩一个标题——看起来像「前端崩了」。
#
#   媒体文件同理：<img src="/media/..."> 不带 token，也必须放行。
AUTH_WHITELIST_PREFIX = (
    "/static/",
    "/media/",
    "/thumb/",
)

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
    ("/api/audit", "project.read"),
    ("/api/audit-log", "oplog.read"),
    ("/api/radio", "plugins.read"),
    ("/media", "media.read"),
    ("/thumb", "media.read"),
]


def _perm_for(method, path):
    """按方法+路径推断所需权限。

    重要：敏感路径（用户管理、删除类）必须先于通用只读判断拦截，
    否则 GET /api/users 会被当成普通只读请求放行。
    """
    # ---------- 1. 敏感路径优先（不分方法） ----------
    if path.startswith("/api/users"):
        return "user.write"
    if path.startswith("/api/auth/enabled"):
        return "user.write"
    if path.startswith("/api/auth/permissions"):
        # 权限矩阵可以让所有角色看，但修改只能 admin
        return "project.read" if method in ("GET", "HEAD") else "user.write"
    if path.startswith("/api/auth/password"):
        return "project.read"        # 改自己的密码，登录即可
    if path.startswith("/api/snapshots") and method == "DELETE":
        return "snapshot.delete"
    if path.startswith("/api/projects") and method == "DELETE":
        return "project.delete"
    if path.startswith("/api/memory") and method == "DELETE":
        return "project.delete"

    # ---------- 2. 写操作细分 ----------
    if method not in ("GET", "HEAD", "OPTIONS"):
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
        if "/choose" in path:
            return "version.choose"
        if "/story" in path:
            return "version.write"
        if "/audit" in path:
            return "audit.read"
        if path.startswith("/api/versions"):
            return "version.write"
        if path.startswith("/api/snapshots"):
            if "/restore" in path:
                return "snapshot.restore"
            return "snapshot.create"
        if path.startswith("/api/radio"):
            return "plugins.read"
        return "job.submit"

    # ---------- 3. 只读 ----------
    for prefix, perm in PATH_PERMISSIONS:
        if path == prefix or path.startswith(prefix + "/"):
            return perm
    return "project.read"


# ---------------------------------------------------------------- 限流
class _HttpLimiter:
    """HTTP 层限流：滑动窗口 + 每 IP 独立。

    默认：
        普通接口 120 次/分钟
        登录接口 10 次/分钟（防爆破）
        健康检查 600 次/分钟（监控要高频）
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._hits = {}          # (ip, bucket) -> [timestamp, ...]

    def _bucket_for(self, path):
        if path.startswith("/api/health"):
            return "health"
        if path.startswith("/api/auth/login"):
            return "login"
        return "api"

    def _limit_for(self, bucket):
        try:
            from .. import config
            return {
                "health": int(getattr(config, "HTTP_RATE_HEALTH", 600)),
                "login": int(getattr(config, "HTTP_RATE_LOGIN", 10)),
                "api": int(getattr(config, "HTTP_RATE_API", 600)),
            }.get(bucket, 600)
        except Exception:  # noqa: BLE001
            return {"health": 600, "login": 10, "api": 600}.get(bucket, 600)

    def check(self, ip, path):
        """Returns (ok, retry_after_sec)."""
        bucket = self._bucket_for(path)
        limit = self._limit_for(bucket)
        now = time.time()
        window = 60.0

        key = (ip, bucket)
        with self._lock:
            arr = self._hits.get(key)
            if arr is None:
                arr = []
                self._hits[key] = arr
            # 清掉窗口外的
            while arr and now - arr[0] > window:
                arr.pop(0)

            if len(arr) >= limit:
                retry = int(window - (now - arr[0])) + 1
                return False, retry

            arr.append(now)

            # 防内存泄漏：太多了就清掉一批
            if len(self._hits) > 5000:
                self._hits = {k: v for k, v in self._hits.items() if v}

        return True, 0

    def stats(self):
        with self._lock:
            return {
                "tracked_keys": len(self._hits),
                "total_hits": sum(len(v) for v in self._hits.values()),
            }


http_limiter = _HttpLimiter()


# ---------------------------------------------------------------------------
# 安全响应头 + CSRF 防护
#
# 为什么需要（2026-11-28 实测确认过现状）：
#   之前完全没有安全边界 ——
#       · 响应头里没有 X-Frame-Options（页面能被任意网站 iframe 嵌进去做点击劫持）
#       · 没有 nosniff（浏览器可能把上传的 .txt 当脚本执行）
#       · 没有 Origin 校验（CSRF：你开着服务浏览任意网页，那个网页可以往
#         127.0.0.1:8501 发 POST 改配置/删项目）
#   实测：无任何 token 调 POST /api/settings 返回 200，配置真的被改了。
#
# CSRF 为什么只查 Origin/Referer、不要求它们必须存在：
#   浏览器发跨站 POST 一定会带 Origin；命令行（curl / 我们的测试脚本 / 启动检查）
#   不带 Origin。所以「有 Origin 就校验、没有就放行」既挡住浏览器 CSRF，
#   又不影响脚本和测试。这是常见做法（Django 的 CSRF_TRUSTED_ORIGINS 同理）。
#
# 为什么用 DENY 而不是 SAMEORIGIN：
#   这个应用没有任何需要被 iframe 嵌入的页面。DENY 更严格。
# ---------------------------------------------------------------------------

_STATE_CHANGING = ("POST", "PUT", "PATCH", "DELETE")


def _origin_allowed(value: str, host: str) -> bool:
    """value 是不是「和当前 host 同源」。

    同源 = scheme + host + port 全一致。
    这里只比 host:port（scheme 在反代场景下可能是 http→https，
    比 scheme 会误杀；本项目也没有反代部署）。
    """
    from urllib.parse import urlsplit

    if not value:
        return True
    if value == "null":
        # file:// 页面或沙箱 iframe 会发 Origin: null —— 一律拒绝
        return False
    try:
        netloc = urlsplit(value).netloc
    except ValueError:
        return False
    return netloc.lower() == (host or "").lower()


def _csrf_ok(request: Request) -> bool:
    """状态变更请求的同源校验。GET/HEAD 不检查（只读不影响数据）。"""
    host = request.headers.get("host", "")
    origin = request.headers.get("origin")
    if origin is not None:
        return _origin_allowed(origin, host)
    referer = request.headers.get("referer")
    if referer:
        return _origin_allowed(referer, host)
    return True          # 无 Origin/Referer → 命令行或测试，放行


# 启动看门狗心跳线程：外部脚本（tools/ops/监控看门狗.py）靠它判断服务是否活着
try:
    from ..core import watchdog as _watchdog

    _watchdog.start(interval=30)
except Exception as exc:  # noqa: BLE001
    print(f"[server] 看门狗启动失败（不影响服务）：{exc!r}")


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    """最外层中间件：CSRF 校验 + 安全响应头。

    放在最后一个注册，所以它是最外层 —— 所有响应（包括鉴权 401、
    限流 429、异常 500）都会带上安全头。
    """
    if request.method in _STATE_CHANGING and not _csrf_ok(request):
        return JSONResponse(
            {"detail": "跨站请求被拒绝（Origin 与本机不同源）"},
            status_code=403)

    response = await call_next(request)

    # 防点击劫持：不允许被 iframe 嵌入
    response.headers.setdefault("X-Frame-Options", "DENY")
    # 防 MIME 嗅探：别把上传的文件当脚本跑
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    # 不把本站 URL 带给外站
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    # 新窗口不共享进程（配合 window.opener 攻击）
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    # frame-ancestors 是 X-Frame-Options 的现代替代，给不认老头的浏览器兜底
    response.headers.setdefault("Content-Security-Policy",
                                "frame-ancestors 'none'")
    return response


@app.middleware("http")
async def ratelimit_middleware(request: Request, call_next):
    """HTTP 限流（在鉴权之前）。"""
    path = request.url.path
    # 静态资源和 media 不限制（浏览器会并发拉很多）
    if path.startswith("/static/") or path.startswith("/media/") \
            or path.startswith("/thumb/"):
        resp = await call_next(request)
        # 开发期的前端（/static/app/）禁止缓存。
        #
        # 为什么必须这么做：
        #   新前端是原生 ES module，模块之间靠 import 引用，URL 上没有任何
        #   版本号。浏览器会按 URL 缓存，于是改动 router.js 之后页面还是
        #   老行为——排查了半天才发现是缓存，不是代码。
        #   加上 no-store 之后刷新就是最新的，省掉「改了没变化」的反复。
        #
        #   老前端 index.html 和它引用的 css 也一起禁掉，
        #   避免两边表现不一致。
        if (path.startswith("/static/app/")
                or path.startswith("/static/legacy/")
                or path.startswith("/static/css/")):
            resp.headers["Cache-Control"] = "no-store, must-revalidate"
            resp.headers["Pragma"] = "no-cache"
        return resp

    ip = request.client.host if request.client else "unknown"
    ok, retry = http_limiter.check(ip, path)
    if not ok:
        return JSONResponse(
            {"detail": f"请求过于频繁，请 {retry} 秒后再试",
             "retry_after": retry},
            status_code=429,
            headers={"Retry-After": str(retry)})

    return await call_next(request)


@app.middleware("http")
async def audit_middleware(request: Request, call_next):
    """写操作审计（放在 auth 之前定义 → 它在鉴权之后执行，能拿到 request.state.user）。

    只记 /api/ 下的写方法（POST/PUT/PATCH/DELETE）：
    读请求量大且没有审计价值；请求体不记（可能含密码/token/剧本正文）。
    审计写盘失败不影响业务响应 —— 审计不能成为新的故障点。
    """
    method = request.method.upper()
    path = request.url.path
    if method not in ("POST", "PUT", "PATCH", "DELETE") or not path.startswith("/api/"):
        return await call_next(request)

    t0 = time.time()
    response = await call_next(request)
    try:
        from ..core import audit as _audit

        user = getattr(request.state, "user", None)
        if isinstance(user, dict):
            name = str(user.get("name") or "")
            display = str(user.get("display") or "")
            who = display or name
        else:
            who = str(user or "")
        _audit.record(
            user=who or "匿名",
            method=method,
            path=path,
            status=getattr(response, "status_code", 0),
            ms=int((time.time() - t0) * 1000),
            ip=(request.client.host if request.client else ""),
        )
    except Exception:  # noqa: BLE001
        pass
    return response


@app.middleware("http")
async def auth_middleware(request: Request, call_next):
    """统一鉴权中间件。"""
    path = request.url.path
    method = request.method

    # 白名单：完全不用登录
    # 注意 /static/ 这类前缀也要放行，否则登录态没建立时
    # CSS/JS 全 401，页面白屏（拆前端之后踩过一次）
    if path in AUTH_WHITELIST or path.startswith(AUTH_WHITELIST_PREFIX):
        return await call_next(request)

    # /api/auth/* 需要 token 但不需要权限检查（改密码、登出、查询自己）
    if path == "/api/auth/me" or path.startswith("/api/auth/password") \
            or path.startswith("/api/auth/logout"):
        if not auth.enabled():
            request.state.user = {"name": "local", "role": "admin",
                                  "display": "本机"}
            return await call_next(request)
        user = auth.verify(_client_token(request))
        if not user:
            return JSONResponse(
                {"detail": "未登录或登录已过期", "need_login": True},
                status_code=401)
        request.state.user = user
        return await call_next(request)

    # 只有真正公开的 /api/auth/* 走白名单
    # 注意：/api/auth/enabled、/api/auth/permissions 需要权限检查，
    # 不能在这里放过，否则任何人都能关掉鉴权。
    if path in ("/api/auth/status", "/api/auth/login"):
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
            {"detail": f'权限不足：需要 {perm}（当前角色 {user.get("role")}）',
             "perm": perm},
            status_code=403)

    return await call_next(request)


# ---------------------------------------------------------------- 登录 / 用户管理


# ---------------------------------------------------------------- 用户管理（仅 admin）


# ---------------------------------------------------------------- 项目


# ---------------------------------------------------------------- 任务


# ---------------------------------------------------------------- 危险操作确认


# ---------------------------------------------------------------- 素材资产


# ---------------------------------------------------------------- 批量操作


# ---------------------------------------------------------------- 回收站


# ---------------------------------------------------------------- 回滚预检查


# ---------------------------------------------------------------- 回滚策略


# ---------------------------------------------------------------- 3D 场景


# ---------------------------------------------------------------- 电台


# ---------------------------------------------------------------- 修补


# ---------------------------------------------------------------------------
# 废图标记（人工审核）
#
# 为什么需要：自动检查只能抓「方差太低」「切头」这类明显问题。
# 实测踩过两种它抓不到的：
#   · 结构崩坏：IP-Adapter 权重过高时画面变双脸/涂抹块，
#     方差和切头检测都判合格（6 个 seed 里有 1 张完全没脸，照样过关）
#   · 细节漂移：同一角色发色从深青黑变亮青绿，技术上没毛病但观众一眼看出换人
# 只能靠人看。标完之后只需重跑被标的镜，不用整集重跑（省钱）。
#
# 存储：chapter_XXX/manual_todo/bad_shots.json
# 不并进 todos.json —— 那是管线自动写的，两个写者会互相覆盖。
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------- 日志


def _list_3d_scenes():
    """扫描 3D 场景文件。"""
    out = []
    for base in (Path(config.ASSETS_DIR) / "scenes",
                 Path(config.PROJECTS_DIR)):
        if not base.exists():
            continue
        for p in base.rglob("*.blend"):
            out.append(str(p))
    return out[:50]


# ---------------------------------------------------------------- 素材包


# ---------------------------------------------------------------- 备份


# ---- 兼容别名：缩略图函数已搬到 routers/media.py，
#      但 tests 与外部脚本还在用 server._thumb_for，保留转发。
from .routers.media import _thumb_for  # noqa: E402,F401


# ---- 路由：媒体类（首页 / 缩略图 / 媒体文件）
from .routers.media import router as media_router  # noqa: E402
app.include_router(media_router)

# ---- 路由：系统类（健康 / 插件 / 能力）
from .routers.system import router as system_router  # noqa: E402
app.include_router(system_router)

# ---- 路由：鉴权与用户管理
from .routers.auth import router as auth_router  # noqa: E402

# ---- 兼容别名：账本聚合函数已搬到 routers/ledger.py
from .routers.ledger import _daily_from_usage  # noqa: E402,F401
app.include_router(auth_router)

# ---- 路由：账本与告警
from .routers.ledger import router as ledger_router  # noqa: E402
app.include_router(ledger_router)

# ---- 路由：版本与快照
from .routers.versions import router as versions_router  # noqa: E402
app.include_router(versions_router)

# ---- 路由：任务
from .routers.jobs import router as jobs_router  # noqa: E402
app.include_router(jobs_router)

# ---- 路由：项目与单集
from .routers.projects import router as projects_router  # noqa: E402
app.include_router(projects_router)

# ---- 路由：单集
from .routers.chapters import router as chapters_router  # noqa: E402
app.include_router(chapters_router)

# ---- 路由：杂项路由

# ---- 路由：misc 拆出的三组
from .routers.system_ops import router as system_ops_router  # noqa: E402
app.include_router(system_ops_router)
from .routers.extensions import router as extensions_router  # noqa: E402
app.include_router(extensions_router)
from .routers.workflow import router as workflow_router  # noqa: E402
app.include_router(workflow_router)

# ---- 路由：记忆库路由
from .routers.memory import router as memory_router  # noqa: E402
app.include_router(memory_router)

# ---- 路由：历史与质量路由
from .routers.history import router as history_router  # noqa: E402
app.include_router(history_router)

# ---- 路由：素材相关路由
from .routers.assets import router as assets_router  # noqa: E402
app.include_router(assets_router)

# ---- 路由：人工素材 / 素材包
from .routers.manual import router as manual_router  # noqa: E402
app.include_router(manual_router)
from .routers.pack import router as pack_router  # noqa: E402
app.include_router(pack_router)


# 静态资源（前端 js/css）
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ---------------------------------------------------------------- 兼容导出
# 重构（2026-12-05）后，很多名字已经搬到 web/paths.py、web/state.py、
# web/helpers.py、web/routers/。但 tests 与外部脚本仍按 `server.X`
# 访问它们（conftest 还会 monkeypatch server.PROJECTS 做数据隔离），
# 所以这里显式再导出一次。
#
# 为什么用赋值而不是 import：
#   单纯 import 进来的名字在本文件内没被使用，`ruff --fix` 会当
#   未使用导入删掉（这次就是这么丢的，26 个用例 fixture 直接报错）。
#   显式赋值是产生值的语句，ruff 不会动，也把「这是对外承诺的兼容接口」
#   这个意图写清楚了。
from . import helpers as _compat_helpers  # noqa: E402

from .deps import current_user as _compat_current_user

PROJECTS = projects_dir()
_current_user = _compat_current_user
MEM_SECTIONS = _compat_helpers.MEM_SECTIONS
EDITABLE = _compat_helpers.EDITABLE
KEY_STATUS = _compat_helpers.KEY_STATUS
_fmt_ts = _compat_helpers.fmt_ts
name_quote = _compat_helpers.name_quote
_guess_kind = _compat_helpers.guess_kind
_key_status = _compat_helpers.key_status
_build_preview = _compat_helpers.build_preview
_chapter_video = _compat_helpers.chapter_video
_read_json = _compat_helpers.read_json


def serve(host="127.0.0.1", port=8501):
    import uvicorn
    config.ensure_dirs()
    uvicorn.run(app, host=host, port=port, log_level="info")
