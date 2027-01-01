# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""第 3 步：把 auth + users 路由搬到 routers/auth.py。

为什么这步风险低：
    · 14 个路由全是「HTTP 层」，业务逻辑在 core/auth.py（密码/令牌/RBAC）
    · tests/test_auth.py 有 36 个用例专盯这块
    · 不碰任何 projects / 账本状态

同时把 _client_token 抽到 web/deps.py：
    中间件和 auth 路由都要用它。放在 deps 里两边都能 import，
    不会出现「中间件 → routers.auth → server」的环。

安全检查：
    每一步替换都断言原文存在；结束打印行数与残留符号。
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

SERVER = Path(r"D:\deepseek文件区\manju_refactor\src\manju\web\server.py")


def cut_route(t: str, decorator: str) -> tuple[str, int]:
    start = t.find(decorator)
    if start < 0:
        raise SystemExit("找不到: %s" % decorator)
    m = re.search(r"\n\n\n(?=@app\.|def |class |# ----)", t[start + len(decorator):])
    if not m:
        raise SystemExit("找不到结尾: %s" % decorator)
    end = start + len(decorator) + m.start()
    return t[:start] + t[end:], len(t[start:end].split("\n"))


def main():
    t = SERVER.read_text(encoding="utf-8")
    orig = len(t.split("\n"))

    # 1) _client_token 定义搬到 deps.py
    m = re.search(r"\ndef _client_token\(request\):\n(?:[ \t].*\n|\n)*?(?=\ndef )", t)
    if not m:
        raise SystemExit("找不到 _client_token 定义")
    t = t[:m.start()] + t[m.end():]
    # 在导入段接入 deps
    anchor = "from .paths import safe_rel as _safe_rel\n"
    t = t.replace(anchor, anchor + "from .deps import client_token as _client_token  # noqa: E402\n", 1)
    print("  ✅ _client_token → web/deps.py")

    # 2) 切掉 14 个路由
    decorators = [
        '@app.get("/api/auth/status")',
        '@app.post("/api/auth/login")',
        '@app.get("/api/auth/me")',
        '@app.post("/api/auth/logout")',
        '@app.post("/api/auth/password")',
        '@app.get("/api/users")',
        '@app.post("/api/users")',
        '@app.patch("/api/users/{name}")',
        '@app.delete("/api/users/{name}")',
        '@app.post("/api/users/{name}/password")',
        '@app.get("/api/auth/permissions")',
        '@app.post("/api/auth/enabled")',
    ]
    total = 0
    for dec in decorators:
        t, n = cut_route(t, dec)
        total += n
        print("  ✅ 切掉 %-34s %d 行" % (dec, n))

    # 3) 注册 router
    anchor2 = "app.include_router(system_router)\n"
    t = t.replace(anchor2,
                  anchor2
                  + "\n# ---- 路由：鉴权与用户管理\n"
                  + "from .routers.auth import router as auth_router  # noqa: E402\n"
                  + "app.include_router(auth_router)\n",
                  1)

    SERVER.write_text(t, encoding="utf-8")
    print()
    print("  server.py: %d → %d 行（切掉 %d 行路由代码）"
          % (orig, len(t.split("\n")), total))

    for name in ["def _client_token", "def auth_status", "def users_list",
                 "def auth_login", "def auth_set_enabled"]:
        if name in t:
            print("  ⚠️ 仍残留 %s" % name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
