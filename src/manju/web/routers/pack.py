# -*- coding: utf-8 -*-
"""素材包导出路由（拆分自 assets.py，2026-12-06）。

导出给剪辑用：按镜号归档成 5 个子目录（画面/配音/BGM/字幕/时间轴），
外加一份 SRT 和一张清单。
为什么后端打包而不是前端下载：40 镜 221 MB，浏览器逐个下载会崩。
"""
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from fastapi import Body
from ..paths import projects_dir

router = APIRouter()

@router.post("/api/pack/export")
def export_pack_api(payload: dict = Body(...)):
    """导出素材包给外部剪辑团队。

    请求：{"project": "...", "chapter": 1, "with_video": true, "zip": true}
    """
    from ...core.pack_export import export_pack

    project = str(payload.get("project") or "").strip()
    if not project:
        raise HTTPException(400, "缺少项目名")

    try:
        chapter = int(payload.get("chapter") or 1)
    except (TypeError, ValueError):
        raise HTTPException(400, "集数必须是数字")

    chapter_dir = projects_dir() / project / (f"chapter_{chapter:03d}")
    if not chapter_dir.exists():
        raise HTTPException(404, f"项目不存在：{project} 第 {chapter} 集")

    try:
        return export_pack(
            project, chapter, chapter_dir,
            zip_it=bool(payload.get("zip", True)),
            with_video=bool(payload.get("with_video", True)),
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, f"导出失败：{exc!r}")

@router.get("/api/pack/download/{project}/{chapter}")
def download_pack(project: str, chapter: int):
    """下载已导出的素材包 zip。"""

    base = projects_dir() / project / (f"chapter_{chapter:03d}")
    zips = sorted(base.glob("素材包_*.zip"))
    if not zips:
        raise HTTPException(404, "素材包不存在，请先导出")

    z = zips[-1]
    return FileResponse(str(z), media_type="application/zip",
                        filename=z.name)
