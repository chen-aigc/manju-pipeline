# -*- coding: utf-8 -*-
"""修「危险操作的用户身份可从请求体伪造」。

问题：
    这几处危险操作的审计记录是这么写的：

        danger.request(op, params, user=payload.get("user") or "")

    `payload` 是客户端发来的 JSON。也就是说谁都能在请求里写
    {"user": "admin"}，把责任推给别人。审计日志就失去意义了。

    正确来源是 request.state.user —— 鉴权中间件认证过之后写进去的，
    客户端改不了。

修法：
    1. 加一个 _current_user(request) 辅助函数
    2. 四个接口加 request 参数
    3. 全部改用 _current_user(request)
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\src\manju\web\server.py")
t = P.read_text(encoding="utf-8")
n = 0


def rep(old, new, label):
    global t, n
    if old not in t:
        print("  ❌ %s" % label)
        return
    t = t.replace(old, new, 1)
    n += 1
    print("  ✅ %s" % label)


# ---------- 1. 加辅助函数（放在 _client_token 附近） ----------
ANCHOR = 'def _client_token(request):'
HELPER = '''def _current_user(request) -> str:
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


def _client_token(request):'''

if "_current_user(request)" not in t:
    rep(ANCHOR, HELPER, "加 _current_user() 辅助函数")
else:
    print("  ⏭ _current_user 已存在")

# ---------- 2. confirm_request ----------
rep("def confirm_request(payload: dict = Body(...)):",
    "def confirm_request(request: Request, payload: dict = Body(...)):",
    "confirm_request 加 request 参数")

rep('''    user = ""
    try:
        from ..core.auth import auth
        # 从 header 拿当前用户（中间件已经认证过）
        pass
    except Exception:  # noqa: BLE001
        pass

    # 按操作类型生成预览
    preview = _build_preview(op, params)
    result, err = danger.request(op, params, user=payload.get("user") or "",
                                 preview=preview)''',
    '''    # 按操作类型生成预览
    preview = _build_preview(op, params)
    result, err = danger.request(op, params, user=_current_user(request),
                                 preview=preview)''',
    "confirm_request 用认证身份")

# ---------- 3. batch_execute ----------
rep("def batch_execute(name, chapter, payload: dict = Body(...)):",
    "def batch_execute(request: Request, name, chapter,\n"
    "                  payload: dict = Body(...)):",
    "batch_execute 加 request 参数")

rep('''    result = bo.execute(op, shots, extra=extra,
                        user=payload.get("user") or "")''',
    '''    result = bo.execute(op, shots, extra=extra,
                        user=_current_user(request))''',
    "batch_execute 用认证身份")

# ---------- 4. resources_cleanup ----------
rep("def resources_cleanup(payload: dict = Body(default={})):",
    "def resources_cleanup(request: Request,\n"
    "                      payload: dict = Body(default={})):",
    "resources_cleanup 加 request 参数")

# ---------- 5. resources_lru ----------
rep("def resources_lru(payload: dict = Body(default={})):",
    "def resources_lru(request: Request,\n"
    "                  payload: dict = Body(default={})):",
    "resources_lru 加 request 参数")

# ---------- 6. 替换剩下所有 payload.get("user") ----------
count = t.count('payload.get("user") or ""')
if count:
    t = t.replace('payload.get("user") or ""', '_current_user(request)')
    n += count
    print("  ✅ 替换了 %d 处 payload.get(\"user\")" % count)
else:
    print("  ⏭ 没有残留的 payload.get(\"user\")")

P.write_text(t, encoding="utf-8")
print()
print("共改 %d 处" % n)

# 复查
left = t.count('payload.get("user")')
print("残留 payload.get(\"user\")：%d 处" % left)
