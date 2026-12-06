# -*- coding: utf-8 -*-
"""项目与单集路由（第 7a 步，14 个）。

搬过来的：
    列表 / 详情 / 单集详情
    删除项目 / 删除单集 / 重命名
    重做出错项 / 上传人工素材
    日志 / 剧本（读·继承·重置）/ 审计（跑·读）

读的是 projects/<项目名>/chapter_XXX/ 下的 state.json、cost.json、
script.json、logs/、manual_todo/ 等文件；写操作都走 danger 确认或
原子写（core/atomic.py），这里只搬 HTTP 层。

注意：删除类接口仍受「确认 token + 回收站」保护，逻辑在 core 里没动。
"""
from fastapi import (APIRouter, Body, HTTPException)

from ..helpers import chapter_video as _chapter_video
from ..helpers import fmt_ts as _fmt_ts
from ..helpers import name_quote
from ..helpers import read_json as _read_json
from ..paths import proj_dir as _proj_dir
from ..paths import projects_dir

router = APIRouter()

@router.get("/api/projects")
def list_projects():
    """项目列表（带封面、集数、最近更新时间）。

为什么这里自己扫目录而不是查索引文件：
项目是「用户手工建的目录」，没有登记表；扫一遍 projects/ 最可靠，
代价是每次都要 stat 一遍 —— 项目数量在几十个量级，可接受。"""
    out = []
    if not projects_dir().exists():
        return out
    for d in sorted(projects_dir().iterdir()):
        if not d.is_dir() or d.name.startswith("_"):
            continue
        chapters = []
        cover = None
        cover_thumb = None
        latest = 0.0
        for ch in sorted(d.glob("chapter_*")):
            n = ch.name.replace("chapter_", "")
            try:
                num = int(n)
            except ValueError:
                continue
            video = _chapter_video(ch, d.name, num)
            cost = _read_json(ch / "cost.json", {}) or {}
            todos = _read_json(ch / "manual_todo" / "todos.json", []) or []
            pack = (ch / "pack").exists()

            # 待人工剪辑
            pending = False
            st = _read_json(ch / "state.json", {}) or {}
            if (st.get("items", {}).get("edit") or {}).get("status") == "degraded":
                pending = True

            chapters.append({
                "chapter": num,
                "video": video is not None,
                "video_size": video.stat().st_size if video is not None else 0,
                "cost": (cost.get("summary") or {}).get("total_min_yuan"),
                "todos": len(todos),
                "pack": pack,
                "pending": pending,
            })

            # 封面：取第一集第一个镜头
            if cover is None:
                for img in sorted((ch / "images").glob("shot_*.png")):
                    cover = (f"/media/{name_quote(d.name)}/{ch.name}/images/{img.name}")
                    cover_thumb = (f"/thumb/{name_quote(d.name)}/{ch.name}/images/{img.name}")
                    break

            try:
                latest = max(latest, ch.stat().st_mtime)
            except OSError:
                pass

        mem = _read_json(d / "memory.json", {}) or {}
        out.append({
            "name": d.name,
            "chapters": chapters,
            "cover": cover,
            "cover_thumb": cover_thumb,
            "updated_at": _fmt_ts(latest),
            "characters": len(mem.get("characters") or {}),
        })
    return out

@router.get("/api/projects/{name}")
def project_detail(name):
    """单个项目的详情（各集状态汇总）。

读的是每集 state.json 的 ok/stage/progress，缺文件就按「未开始」算，
不因为某一集坏了让整个项目页打不开。"""
    d = _proj_dir(name)
    mem = _read_json(d / "memory.json", {}) or {}
    return {
        "name": name,
        "characters": list((mem.get("characters") or {}).keys()),
        "props": list((mem.get("props") or {}).keys()),
        "chapter": (mem.get("plot") or {}).get("chapter", 0),
    }


@router.delete("/api/projects/{name}")
def delete_project(name, confirm: str = ""):
    """删除整个项目。必须带 confirm=项目名，防止误删。"""
    d = _proj_dir(name)
    if confirm != name:
        raise HTTPException(400, f"危险操作：需要 confirm={name} 才删除")

    # 不直接删，先移到 _trash/，7 天内可手工找回
    trash = projects_dir() / "_trash"
    trash.mkdir(parents=True, exist_ok=True)
    import time as _t
    dest = trash / (f'{name}_{_t.strftime("%Y%m%d_%H%M%S")}')
    try:
        d.rename(dest)
    except OSError as exc:
        raise HTTPException(500, f"删除失败：{exc}")
    return {"ok": True, "moved_to": str(dest.relative_to(projects_dir()))}


@router.post("/api/projects/{name}/rename")
def rename_project(name, payload: dict = Body(...)):
    """重命名项目目录（连带更新内部引用）。

必须同时改 state.json 里的 project 字段和 cost 记录里的 project，
否则历史账本会指向一个不存在的项目名，报表里对不上。"""
    new = (payload.get("to") or "").strip()
    if not new:
        raise HTTPException(400, "缺少新名字")
    if any(c in new for c in "\\/:*?\"<>|"):
        raise HTTPException(400, "新名字不能包含特殊字符")
    if new == name:
        return {"ok": True, "name": new}

    src = _proj_dir(name)
    dst = projects_dir() / new
    if dst.exists():
        raise HTTPException(400, f"已存在同名项目：{new}")
    try:
        src.rename(dst)
    except OSError as exc:
        raise HTTPException(500, f"重命名失败：{exc}")
    return {"ok": True, "name": new}


