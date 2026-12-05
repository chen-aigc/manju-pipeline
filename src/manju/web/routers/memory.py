# -*- coding: utf-8 -*-
"""记忆库路由：读/写记忆、角色与道具增删（第 7b 步，6 个）。

记忆分文本/时序/视觉/校验四层，落盘在 memory.json；
这里的接口给界面做增删改，冲突检测在 core/memory 里。
"""
from fastapi import (APIRouter, Body, File, HTTPException, Query, Request,
                     UploadFile)
from fastapi.responses import FileResponse, JSONResponse

from ... import config
from ...core.danger import danger
from ..helpers import chapter_video as _chapter_video
from ..helpers import fmt_ts as _fmt_ts
from ..helpers import name_quote  # noqa: F401
from ..helpers import read_json as _read_json
from ..paths import chapter_dir as _chapter_dir
from ..paths import proj_dir as _proj_dir
from ..paths import projects_dir, safe_rel
from ..helpers import MEM_SECTIONS
from ..state import manager

router = APIRouter()

@router.get("/api/memory/{name}")
def get_memory(name):
    d = _proj_dir(name)
    path = d / "memory.json"
    mem = _read_json(path, None)
    if mem is None:
        raise HTTPException(404, "没有记忆文件")
    return {
        "name": name,
        "corrupt": bool(mem.get("corrupt")),
        "characters": mem.get("characters") or {},
        "props": mem.get("props") or {},
        "world": mem.get("world") or {},
        "visual": mem.get("visual") or {},
        "plot": mem.get("plot") or {},
        "rolling_summary": mem.get("rolling_summary") or [],
        "updated_at": mem.get("updated_at", ""),
        "sections": list(MEM_SECTIONS),
    }

@router.post("/api/memory/{name}")
def update_memory(name, payload: dict = Body(...)):
    """局部更新记忆：只覆盖传进来的字段。"""
    d = _proj_dir(name)
    path = d / "memory.json"
    from ... import memory as mem_mod
    from ...core import atomic

    mem = mem_mod.Memory(path)
    allowed = set(MEM_SECTIONS)
    changed = []
    for k, v in (payload or {}).items():
        if k not in allowed:
            continue
        mem.data[k] = v
        changed.append(k)

    if not changed:
        raise HTTPException(400, "没有可更新的字段")

    # 备份旧文件，再原子保存
    if path.exists():
        atomic.archive_stale(path, d / "history")
    mem.save()
    return {"ok": True, "changed": changed, "updated_at": mem.data.get("updated_at")}

@router.delete("/api/memory/{name}/characters/{char}")
def delete_character(name, char):
    d = _proj_dir(name)
    path = d / "memory.json"
    from ... import memory as mem_mod
    from ...core import atomic

    mem = mem_mod.Memory(path)
    if char not in (mem.data.get("characters") or {}):
        raise HTTPException(404, "没有这个角色")
    atomic.archive_stale(path, d / "history")
    del mem.data["characters"][char]
    mem.save()
    return {"ok": True, "deleted": char}

@router.post("/api/memory/{name}/characters")
def add_character(name, payload: dict = Body(...)):
    """新增角色。"""
    d = _proj_dir(name)
    path = d / "memory.json"
    from ... import memory as mem_mod
    from ...core import atomic

    char = (payload.get("name") or "").strip()
    if not char:
        raise HTTPException(400, "角色名不能为空")

    mem = mem_mod.Memory(path)
    if char in (mem.data.get("characters") or {}):
        raise HTTPException(400, f"角色「{char}」已存在")

    if path.exists():
        atomic.archive_stale(path, d / "history")
    mem.ensure_character(
        char,
        appearance=payload.get("appearance_prompt") or payload.get("appearance") or "",
        voice=payload.get("voice") or "",
    )
    c = mem.data["characters"][char]
    if payload.get("appearance_en"):
        c["appearance_en"] = payload["appearance_en"]
    if payload.get("seed"):
        c["seed"] = int(payload["seed"])
    if payload.get("state"):
        c["state"] = payload["state"]
    mem.save()
    return {"ok": True, "name": char}

@router.delete("/api/memory/{name}/props/{prop}")
def delete_prop(name, prop):
    d = _proj_dir(name)
    path = d / "memory.json"
    from ... import memory as mem_mod
    from ...core import atomic

    mem = mem_mod.Memory(path)
    if prop not in (mem.data.get("props") or {}):
        raise HTTPException(404, "没有这个道具")
    atomic.archive_stale(path, d / "history")
    del mem.data["props"][prop]
    mem.save()
    return {"ok": True, "deleted": prop}

@router.post("/api/memory/{name}/props")
def add_prop(name, payload: dict = Body(...)):
    d = _proj_dir(name)
    path = d / "memory.json"
    from ... import memory as mem_mod
    from ...core import atomic

    prop = (payload.get("name") or "").strip()
    if not prop:
        raise HTTPException(400, "道具名不能为空")

    mem = mem_mod.Memory(path)
    if prop in (mem.data.get("props") or {}):
        raise HTTPException(400, f"道具「{prop}」已存在")

    if path.exists():
        atomic.archive_stale(path, d / "history")
    mem.ensure_prop(
        prop,
        appearance_en=payload.get("appearance_en") or "",
        holder=payload.get("holder") or "",
        location=payload.get("location") or "",
    )
    mem.save()
    return {"ok": True, "name": prop}
