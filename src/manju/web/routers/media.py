# -*- coding: utf-8 -*-
"""媒体类路由：首页 / 缩略图 / 媒体文件。

为什么先拆这一组（重构计划第一节）：
    · 只有 3 个 GET 路由，没有写操作
    · 不碰任何业务状态（JobManager、版本、账本）
    · smoke 测试覆盖 GET，拆错立刻会红

从 server.py 搬来的东西：
    GET /                     首页（优先 app/index.html，退回 legacy）
    GET /thumb/{path}         缩略图
    GET /media/{path}         原图/视频（Starlette 自动支持 Range）
    _thumb_for / THUMB_*      缩略图缓存（只被 /thumb 用，一起搬走）

不搬的东西：
    /static 的 app.mount() 留在 server.py —— mount 顺序会影响兜底页优先级，
    等路由拆完再统一处理更安全。
"""
import os
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

from ..paths import projects_dir, STATIC_DIR
from ..paths import safe_rel as _safe_rel

router = APIRouter()

# ---------------------------------------------------------------- 缩略图缓存
# 放在项目目录旁边而不是项目里面：里面是几十万张小图，不该混进用户数据。
THUMB_CACHE = projects_dir().parent / ".cache" / "thumbs"
THUMB_WIDTH = 320
THUMB_QUALITY = 78


def _thumb_for(src: Path) -> Path:
    """给一张原图生成（或复用）缩略图，返回缩略图路径。

    失败时返回原图：缩略图是性能优化，不该因为生成失败就让接口 500。
    缓存键里带 mtime，原图被替换后会自动失效。
    """
    try:
        st = src.stat()
        sub = src.parent.name
        key = f"{src.stem}_{int(st.st_mtime)}_{THUMB_WIDTH}.jpg"
        dst = THUMB_CACHE / sub / key
        if dst.exists():
            return dst
        dst.parent.mkdir(parents=True, exist_ok=True)
        from PIL import Image
        im = Image.open(src).convert("RGB")
        w, h = im.size
        if w > THUMB_WIDTH:
            nh = max(1, int(h * THUMB_WIDTH / w))
            im = im.resize((THUMB_WIDTH, nh), Image.LANCZOS)
        tmp = dst.with_suffix(".tmp.jpg")
        im.save(tmp, "JPEG", quality=THUMB_QUALITY, optimize=True)
        tmp.replace(dst)
        return dst
    except Exception:  # noqa: BLE001
        return src


# ---------------------------------------------------------------- 路由
@router.get("/")
def index():
    """首页入口。

    优先级（2026-12-09 起）：
        ① 新设计版 static/vue/          —— Element Plus，18 页，观感更好（默认）
        ② 保真版   static/vue-legacy/   —— 复用 legacy 样式，用于平滑替换旧前端
        ③ 原生版   static/app/
        ④ 单文件   static/legacy/

    为什么用重定向而不是直接读 HTML 返回：
        Vue 构建产物的资源是相对路径（./assets/xxx），
        只有在各自的 /static/<dir>/ 地址下才解析得对；
        直接在 "/" 返回内容会让资源 404。

    为什么留开关：
        MANJU_WEB_ENTRY 可以指定用哪一套，出问题时 30 秒退回：
            vue（默认）/ parity（保真版）/ legacy（旧原生版）
    """
    entry = (os.environ.get("MANJU_WEB_ENTRY") or "").strip().lower()

    candidates = []
    if entry in ("parity", "vue-legacy"):
        candidates = ["vue-legacy", "vue"]
    elif entry in ("legacy", "app", "classic"):
        candidates = []
    else:
        candidates = ["vue", "vue-legacy"]

    for d in candidates:
        p = STATIC_DIR / d / "index.html"
        if p.exists():
            return RedirectResponse("/static/%s/index.html" % d, status_code=307)

    for rel in ("app/index.html", "legacy/index.html", "index.html"):
        p = STATIC_DIR / rel
        if p.exists():
            return HTMLResponse(p.read_text(encoding="utf-8"))
    return HTMLResponse(
        "<h1>前端未安装</h1><p>缺少 static/vue/index.html</p>",
        status_code=500)


@router.get("/thumb/{path:path}")
def media_thumb(path: str):
    """缩略图。界面列表用这个，别直接拉 2MB 原图。"""
    src = (projects_dir() / path).resolve()
    try:
        src.relative_to(projects_dir().resolve())
    except ValueError:
        raise HTTPException(403, "越界路径")
    if not src.is_file():
        raise HTTPException(404, "文件不存在")

    dst = _thumb_for(src)
    return FileResponse(str(dst), media_type="image/jpeg",
                        headers={"Cache-Control": "public, max-age=86400"})


@router.get("/media/{path:path}")
def media(path: str):
    p = _safe_rel(path)
    if not p.exists() or not p.is_file():
        raise HTTPException(404, "文件不存在")
    return FileResponse(str(p))     # Starlette 自动支持 Range
