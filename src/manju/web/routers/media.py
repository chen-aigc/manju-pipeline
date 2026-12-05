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
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, HTMLResponse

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
@router.get("/", response_class=HTMLResponse)
def index():
    """首页。

    优先新前端（static/app/index.html），没有再退回旧版
    （static/legacy/index.html）。旧版是按单文件写的，保留它是为了
    万一新版某个页面出问题，还能对照着用。
    """
    for rel in ("app/index.html", "legacy/index.html", "index.html"):
        p = STATIC_DIR / rel
        if p.exists():
            return HTMLResponse(p.read_text(encoding="utf-8"))
    return HTMLResponse(
        "<h1>前端未安装</h1><p>缺少 static/app/index.html</p>",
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
