# -*- coding: utf-8 -*-
"""修复最后 2 个低危：
1. stages 数组长度限制
2. HTTP 层限流中间件（防 DoS）
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\web\server.py'
t = io.open(P, encoding='utf-8').read()
orig = len(t)
changes = []

# ============ 1. stages 数组限制 ============
OLD1 = '''    start = int(payload.get("chapter") or 1)
    count = int(payload.get("count") or 1)'''
NEW1 = '''    # stages 长度限制
    stages_in = payload.get("stages")
    if stages_in is not None:
        if not isinstance(stages_in, (list, tuple)):
            raise HTTPException(400, "stages 必须是数组")
        if len(stages_in) > 16:
            raise HTTPException(400, "stages 最多 16 项（给了 %d）"
                                % len(stages_in))
        valid_stages = {"script", "image", "video", "audio", "bgm",
                        "edit", "report"}
        bad = [s for s in stages_in if s not in valid_stages]
        if bad:
            raise HTTPException(400, "未知阶段：%r（可选 %s）"
                                % (bad[:3], "/".join(sorted(valid_stages))))

    start = int(payload.get("chapter") or 1)
    count = int(payload.get("count") or 1)'''

if OLD1 in t:
    t = t.replace(OLD1, NEW1, 1)
    changes.append("stages 长度+内容校验")

# ============ 2. HTTP 限流中间件 ============
# 插在鉴权中间件之前
ANCHOR = '@app.middleware("http")\nasync def auth_middleware('

LIMITER_MW = '''# ---------------------------------------------------------------- 限流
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
                "api": int(getattr(config, "HTTP_RATE_API", 120)),
            }.get(bucket, 120)
        except Exception:  # noqa: BLE001
            return {"health": 600, "login": 10, "api": 120}.get(bucket, 120)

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


@app.middleware("http")
async def ratelimit_middleware(request: Request, call_next):
    """HTTP 限流（在鉴权之前）。"""
    path = request.url.path
    # 静态资源和 media 不限制（浏览器会并发拉很多）
    if path.startswith("/static/") or path.startswith("/media/") \\
            or path.startswith("/thumb/"):
        return await call_next(request)

    ip = request.client.host if request.client else "unknown"
    ok, retry = http_limiter.check(ip, path)
    if not ok:
        return JSONResponse(
            {"detail": "请求过于频繁，请 %d 秒后再试" % retry,
             "retry_after": retry},
            status_code=429,
            headers={"Retry-After": str(retry)})

    return await call_next(request)


@app.middleware("http")
async def auth_middleware('''

if ANCHOR in t and 'ratelimit_middleware' not in t:
    t = t.replace(ANCHOR, LIMITER_MW, 1)
    changes.append("HTTP 限流中间件")

# ============ 3. 检查 threading 是否已导入 ============
if 'import threading' not in t:
    t = t.replace('import time\n', 'import threading\nimport time\n', 1)
    changes.append("导入 threading")

io.open(P, 'w', encoding='utf-8').write(t)
print("修改:")
for c in changes:
    print("  -", c)
print()
print("长度: %d -> %d" % (orig, len(t)))
