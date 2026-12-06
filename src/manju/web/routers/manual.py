# -*- coding: utf-8 -*-
"""人工素材路由（拆分自 assets.py，2026-12-06）。

流程分三步：扫描目录 → 进「待认领」队列 → 人工指定归属后归位。
认不出归属的进待确认队列，不静默丢弃 —— 素材可能很贵（出图/出视频都算钱），
宁可让人多点一下，也不能让它在归位逻辑里被覆盖。
"""
from fastapi import APIRouter, Body, HTTPException

from pathlib import Path
from fastapi.responses import FileResponse
from ..helpers import guess_kind as _guess_kind
from ..paths import projects_dir

router = APIRouter()

@router.get("/api/manual/pending/file")
def manual_pending_file(project: str = "", chapter: int = 1,
                        file: str = ""):
    """读 _待确认/ 里的单个文件（给缩略图用）。"""

    if not project or not file:
        raise HTTPException(400, "缺参数")
    if Path(file).name != file:
        raise HTTPException(400, "文件名不允许带路径")

    ch_dir = projects_dir() / project / (f"chapter_{int(chapter):03d}")
    p = ch_dir / "manual" / "_待确认" / file
    if not p.exists() or not p.is_file():
        raise HTTPException(404, "文件不存在")

    return FileResponse(str(p))

@router.get("/api/manual/pending")
def manual_pending(project: str = "", chapter: int = 1):
    """列出 _待确认/ 里的文件，并为每个推荐最像的镜号。

    做法：
        图片 → 和现有 images/ 里的 40 张图逐张算相似度，取最高的
        音频 → 直接用字幕/台词文本匹配文件名（不可靠，返回空）
        视频 → 抽首帧再和图片比
    """
    import tempfile

    if not project:
        raise HTTPException(400, "缺少项目名")

    ch_dir = projects_dir() / project / (f"chapter_{int(chapter):03d}")
    pending_dir = ch_dir / "manual" / "_待确认"
    img_dir = ch_dir / "images"

    if not pending_dir.exists():
        return {"count": 0, "items": [], "path": str(pending_dir)}

    files = [f for f in pending_dir.iterdir() if f.is_file()]
    if not files:
        return {"count": 0, "items": [], "path": str(pending_dir)}

    # 现有图片指纹（只算一次）
    ref_fps = {}
    try:
        from ...core.consistency import fingerprint
        if img_dir.exists():
            for p in img_dir.glob("shot_*.png"):
                try:
                    idx = int(p.stem.split("_")[1])
                    ref_fps[idx] = fingerprint(p)
                except Exception:  # noqa: BLE001
                    pass
    except Exception:  # noqa: BLE001
        pass

    items = []
    for f in sorted(files):
        info = {
            "file": f.name,
            "size": f.stat().st_size,
            "kind": _guess_kind(f.suffix.lower()),
            "suggest": None,
            "similarity": None,
            "thumb_ok": False,
        }

        # 图片：算相似度
        if info["kind"] == "image" and ref_fps:
            try:
                from ...core.consistency import fingerprint, similarity
                fp = fingerprint(f)
                best_idx, best_sim = None, 0.0
                for idx, ref in ref_fps.items():
                    s = similarity(fp, ref)
                    if s > best_sim:
                        best_idx, best_sim = idx, s
                if best_idx and best_sim >= 0.62:
                    info["suggest"] = best_idx
                    info["similarity"] = round(best_sim, 3)
                info["thumb_ok"] = True
            except Exception:  # noqa: BLE001
                pass

        # 视频：抽首帧再算
        elif info["kind"] == "video" and ref_fps:
            try:
                tmp = Path(tempfile.mkdtemp(prefix="_pnd_"))
                frame = tmp / "f.jpg"
                from ...core.video_check import _extract_frame
                if _extract_frame(f, 0.0, frame) and frame.exists():
                    from ...core.consistency import fingerprint, similarity
                    fp = fingerprint(frame)
                    best_idx, best_sim = None, 0.0
                    for idx, ref in ref_fps.items():
                        s = similarity(fp, ref)
                        if s > best_sim:
                            best_idx, best_sim = idx, s
                    if best_idx and best_sim >= 0.62:
                        info["suggest"] = best_idx
                        info["similarity"] = round(best_sim, 3)
                    info["thumb_ok"] = True
                import shutil as _sh
                _sh.rmtree(tmp, ignore_errors=True)
            except Exception:  # noqa: BLE001
                pass

        items.append(info)

    return {
        "count": len(items),
        "items": items,
        "path": str(pending_dir),
        "total_shots": len(ref_fps),
    }

@router.post("/api/manual/claim")
def manual_claim(payload: dict = Body(...)):
    """把 _待确认/ 里的一个文件认领到指定镜号。

    请求：{"project": "...", "chapter": 1, "file": "乱名.png",
           "shot": 5, "kind": "auto", "line": 1}
    """
    import shutil as _sh

    project = str(payload.get("project") or "").strip()
    filename = str(payload.get("file") or "").strip()
    if not project or not filename:
        raise HTTPException(400, "缺少项目名或文件名")

    if Path(filename).name != filename:
        raise HTTPException(400, "文件名不允许带路径")

    try:
        chapter = int(payload.get("chapter") or 1)
        shot = int(payload.get("shot") or 0)
        line = int(payload.get("line") or 1)
    except (TypeError, ValueError):
        raise HTTPException(400, "参数必须是数字")

    if shot <= 0 or shot > 999:
        raise HTTPException(400, "镜号范围 1-999")

    ch_dir = projects_dir() / project / (f"chapter_{chapter:03d}")
    src = ch_dir / "manual" / "_待确认" / filename
    if not src.exists():
        raise HTTPException(404, "文件不存在")

    ext = src.suffix.lower()
    kind = str(payload.get("kind") or "auto")

    if kind == "auto":
        if ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
            kind = "image"
        elif ext in (".mp4", ".mov", ".webm", ".mkv"):
            kind = "video"
        else:
            kind = "audio"

    if kind == "image":
        dst = ch_dir / "manual" / "images" / (f"shot_{shot:02d}{ext}")
    elif kind == "video":
        dst = ch_dir / "manual" / "videos_ok" / (f"shot_{shot:02d}{ext}")
    else:
        dst = ch_dir / "manual" / "audio" / (
            f"s{shot:02d}_{line:02d}{ext}")

    dst.parent.mkdir(parents=True, exist_ok=True)

    if dst.exists():
        raise HTTPException(409, f"目标已存在：{dst.name}")

    try:
        _sh.move(str(src), str(dst))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, f"移动失败：{exc!r}")

    return {"ok": True, "moved_to": str(dst),
            "rel": f"{dst.parent.name}/{dst.name}"}

@router.post("/api/manual/pending/clear")
def manual_pending_clear(payload: dict = Body(...)):
    """清空 _待确认/（移到回收站）。"""
    import shutil as _sh

    project = str(payload.get("project") or "").strip()
    if not project:
        raise HTTPException(400, "缺少项目名")

    try:
        chapter = int(payload.get("chapter") or 1)
    except (TypeError, ValueError):
        raise HTTPException(400, "集数必须是数字")

    ch_dir = projects_dir() / project / (f"chapter_{chapter:03d}")
    pending = ch_dir / "manual" / "_待确认"

    if not pending.exists():
        return {"ok": True, "deleted": 0}

    n = len([f for f in pending.iterdir() if f.is_file()])

    # 走回收站
    try:
        from ...core.trash import TrashManager
        tm = TrashManager(projects_dir())
        paths = [f for f in pending.iterdir() if f.is_file()]
        if paths:
            tm.move(paths, op="清理待确认")
    except Exception:  # noqa: BLE001
        _sh.rmtree(pending, ignore_errors=True)

    return {"ok": True, "deleted": n}

@router.post("/api/manual/organize")
def organize_manual(payload: dict = Body(...)):
    """整理 manual/_inbox/ 里的人工素材。

    请求：{"project": "...", "chapter": 1, "dry": false}
    返回：{ok, moved, conflicts, pending, detail}
    """
    import re
    import shutil as _sh

    project = str(payload.get("project") or "").strip()
    if not project:
        raise HTTPException(400, "缺少项目名")

    try:
        chapter = int(payload.get("chapter") or 1)
    except (TypeError, ValueError):
        raise HTTPException(400, "集数必须是数字")

    dry = bool(payload.get("dry", False))

    ch_dir = projects_dir() / project / (f"chapter_{chapter:03d}")
    if not ch_dir.exists():
        raise HTTPException(404, "项目不存在")

    manual = ch_dir / "manual"
    inbox = manual / "_inbox"

    inbox.mkdir(parents=True, exist_ok=True)
    for sub in ("images", "videos_ok", "audio", "_待确认"):
        (manual / sub).mkdir(parents=True, exist_ok=True)

    files = [f for f in inbox.iterdir() if f.is_file()]
    if not files:
        return {"ok": True, "moved": 0, "conflicts": 0, "pending": 0,
                "detail": f"inbox 是空的，把文件拖进 {str(inbox)} 再试"}

    EXT_MAP = {
        ".png": "images", ".jpg": "images", ".jpeg": "images",
        ".webp": "images", ".bmp": "images",
        ".mp4": "videos_ok", ".mov": "videos_ok", ".webm": "videos_ok",
        ".mkv": "videos_ok",
        ".mp3": "audio", ".wav": "audio", ".m4a": "audio",
        ".aac": "audio", ".flac": "audio", ".ogg": "audio",
    }

    def _shot(name):
        stem = Path(name).stem.lower()
        m = re.match(r'^s\s*0*(\d{1,3})[_\-\s]0*(\d{1,2})', stem)
        if m:
            return int(m.group(1))
        for pat in (r'shot[_\-\s]*0*(\d{1,3})',
                    r'第?\s*0*(\d{1,3})\s*镜',
                    r'镜\s*0*(\d{1,3})'):
            m = re.search(pat, stem)
            if m:
                return int(m.group(1))
        if re.fullmatch(r'0*\d{1,3}', stem):
            return int(stem)
        m = re.match(r'^0*(\d{1,3})[_\-\.]', stem)
        if m:
            return int(m.group(1))
        m = re.search(r'[_\-\.]0*(\d{1,3})$', stem)
        if m:
            return int(m.group(1))
        return None

    def _line(name):
        stem = Path(name).stem.lower()
        m = re.match(r'^s\s*0*(\d{1,3})[_\-\s]0*(\d{1,2})', stem)
        if m:
            return int(m.group(2)) or 1
        m = re.search(r'[_\-\s]0*(\d{1,2})$', stem)
        if m:
            return int(m.group(1)) or 1
        return 1

    moved = 0
    conflicts = 0
    pending = 0
    details = []

    for f in sorted(files):
        ext = f.suffix.lower()
        target = EXT_MAP.get(ext)
        shot = _shot(f.name)

        if not target or shot is None:
            pending += 1
            if not dry:
                dst = manual / "_待确认" / f.name
                n = 2
                while dst.exists():
                    dst = manual / "_待确认" / (
                        f"{f.stem}_{n}{f.suffix}")
                    n += 1
                try:
                    _sh.move(str(f), str(dst))
                except Exception:  # noqa: BLE001
                    pass
            details.append({"file": f.name, "result": "待确认",
                            "reason": "识别不出镜号"
                            if shot is None else "不支持的后缀"})
            continue

        if target == "audio":
            ln = _line(f.name)
            newname = f"s{shot:02d}_{ln:02d}{ext}"
        else:
            newname = f"shot_{shot:02d}{ext}"

        dst = manual / target / newname
        if dst.exists():
            conflicts += 1
            n = 2
            while dst.exists():
                dst = manual / target / (
                    f"{Path(newname).stem}_{n}{ext}")
                n += 1

        if dry:
            details.append({"file": f.name, "result": f"会移到 {target}/{dst.name}"})
        else:
            try:
                _sh.move(str(f), str(dst))
                moved += 1
                details.append({"file": f.name,
                                "result": f"{target}/{dst.name}"})
            except Exception as exc:  # noqa: BLE001
                details.append({"file": f.name,
                                "result": f"失败：{str(exc)[:60]}"})

    return {"ok": True, "moved": moved, "conflicts": conflicts,
            "pending": pending, "dry": dry,
            "inbox": str(inbox), "details": details[:100]}

@router.get("/api/manual/inbox")
def manual_inbox(project: str = "", chapter: int = 1):
    """查看 _inbox 里有多少待整理的文件。"""
    if not project:
        raise HTTPException(400, "缺少项目名")

    ch_dir = projects_dir() / project / (f"chapter_{int(chapter):03d}")
    inbox = ch_dir / "manual" / "_inbox"

    if not inbox.exists():
        return {"exists": False, "count": 0, "path": str(inbox)}

    files = [f for f in inbox.iterdir() if f.is_file()]
    return {
        "exists": True,
        "count": len(files),
        "path": str(inbox),
        "files": [f.name for f in files[:20]],
    }
