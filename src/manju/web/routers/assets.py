# -*- coding: utf-8 -*-
"""素材相关路由：素材库 / 人工素材待认领 / 素材包导出（第 7b 步，13 个）。

素材库读的是 chapter 目录下的 images/、videos/；
人工素材走「扫描 → 待认领 → 归位」三步，认不出进待确认队列。
剪映包导出把 40 镜按镜号归档成 5 个子目录 + 时间轴 + SRT。
"""
import json
import shutil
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
from pathlib import Path
from ..helpers import guess_kind as _guess_kind
from ..state import manager

router = APIRouter()

@router.get("/api/assets/{name}/{chapter}")
def assets_list(name, chapter):
    """一集的全部素材清单（逐镜）。"""
    from ...core.assets_mgr import AssetInventory

    d = _chapter_dir(name, chapter)
    inv = AssetInventory(d)

    # 读剧本/状态/一致性报告
    script = None
    sp = d / "script.json"
    if sp.exists():
        try:
            script = json.loads(sp.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            pass

    story = None
    stp = d / "story_state.json"
    if stp.exists():
        try:
            story = json.loads(stp.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            pass

    cons = None
    cp = d / "consistency_report.json"
    if cp.exists():
        try:
            cons = json.loads(cp.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            pass

    items = inv.list(script=script, story_state=story, consistency=cons)
    return {
        "name": name,
        "chapter": int(chapter),
        "summary": inv.summary(items),
        "shots": items,
    }

@router.get("/api/assets/{name}/{chapter}/{shot_id}")
def assets_shot(name, chapter, shot_id):
    """单镜素材详细信息（含所有变体）。"""
    from ...core.assets_mgr import AssetInventory
    from ...core.versioning import ShotVersions
    import re as _re

    d = _chapter_dir(name, chapter)
    m = _re.search(r"(\d+)", shot_id)
    if not m:
        raise HTTPException(400, "镜头名格式错误，如 shot_017")
    idx = int(m.group(1))

    inv = AssetInventory(d)
    items = inv.list()
    hit = [x for x in items if x["index"] == idx]
    if not hit:
        return {"name": name, "chapter": int(chapter), "index": idx,
                "exists": False, "shot": None, "variants": []}

    # 图片变体
    sv_img = ShotVersions(d, kind="image")
    variants_img = sv_img.list(f"shot_{idx:03d}")
    chosen_img = sv_img.chosen(f"shot_{idx:03d}")

    # 视频变体
    sv_vid = ShotVersions(d, kind="video")
    variants_vid = sv_vid.list(f"shot_{idx:03d}")

    return {
        "name": name, "chapter": int(chapter), "index": idx,
        "exists": True,
        "shot": hit[0],
        "variants": variants_img,
        "chosen": chosen_img,
        "video_variants": variants_vid,
    }

@router.post("/api/assets/{name}/{chapter}/{shot_id}/replace")
def assets_replace(name, chapter, shot_id, payload: dict = Body(...)):
    """用本地文件替换某镜素材。

    payload:
        kind: "image" | "video"
        source_path: 本地文件路径（服务端可访问的路径）
        backup: 是否备份旧版（默认 true）
    """
    from ...core.assets_mgr import AssetReplacer
    from ...core.danger import danger
    import re as _re

    d = _chapter_dir(name, chapter)
    m = _re.search(r"(\d+)", shot_id)
    if not m:
        raise HTTPException(400, "镜头名格式错误")
    idx = int(m.group(1))

    kind = payload.get("kind") or "image"
    src = payload.get("source_path") or ""
    if not src:
        raise HTTPException(400, "缺少 source_path")
    if not Path(src).exists():
        raise HTTPException(400, f"源文件不存在：{src}")

    backup = payload.get("backup", True)
    rp = AssetReplacer(d)

    if kind == "image":
        ok, result = rp.replace_still(idx, src, backup=backup)
    else:
        ok, result = rp.replace_video(idx, src, backup=backup)

    if not ok:
        raise HTTPException(400, str(result))

    # 飞书通知
    try:
        danger.notify("asset.replace",
                      {"project": name, "chapter": chapter,
                       "shot": shot_id, "kind": kind},
                      {"msg": f'已替换 {shot_id} 的{"静帧" if kind == "image" else "视频"}'})
    except Exception:  # noqa: BLE001
        pass

    return {"ok": True, "result": result}

@router.post("/api/assets/{name}/{chapter}/{shot_id}/upload")
async def assets_upload(name, chapter, shot_id,
                        file: UploadFile = File(...),
                        kind: str = "image"):
    """上传文件直接替换某镜素材（multipart）。"""
    from ...core.assets_mgr import AssetReplacer
    import re as _re
    import tempfile

    d = _chapter_dir(name, chapter)
    m = _re.search(r"(\d+)", shot_id)
    if not m:
        raise HTTPException(400, "镜头名格式错误")
    idx = int(m.group(1))

    # 存到临时文件
    ext = Path(file.filename or "upload.png").suffix or ".png"
    tmp = Path(tempfile.mkdtemp()) / ("upload" + ext)
    try:
        with tmp.open("wb") as f:
            shutil.copyfileobj(file.file, f)
    finally:
        file.file.close()

    rp = AssetReplacer(d)
    if kind == "image":
        ok, result = rp.replace_still(idx, tmp, backup=True)
    else:
        ok, result = rp.replace_video(idx, tmp, backup=True)

    try:
        tmp.unlink()
    except OSError:
        pass

    if not ok:
        raise HTTPException(400, str(result))
    return {"ok": True, "result": result}

@router.post("/api/assets/{name}/{chapter}/{shot_id}/restore")
def assets_restore(name, chapter, shot_id, payload: dict = Body(...)):
    """把某个变体还原为正式素材（需要确认 token）。"""
    from ...core.assets_mgr import AssetReplacer
    from ...core.danger import danger
    import re as _re

    d = _chapter_dir(name, chapter)
    m = _re.search(r"(\d+)", shot_id)
    if not m:
        raise HTTPException(400, "镜头名格式错误")
    idx = int(m.group(1))

    version = (payload.get("version") or "").strip()
    kind = payload.get("kind") or "image"
    if not version:
        raise HTTPException(400, "缺少 version")

    # 回滚前置判断
    from ...core.rollback_guard import guard
    chk = guard.shot(d, f"shot_{idx:03d}", version, kind=kind)

    if not chk.ok:
        raise HTTPException(409, {
            "detail": "还原被拒绝",
            "blockers": chk.blockers,
            "info": chk.info,
        })
    if chk.skip:
        return {"ok": True, "skipped": True,
                "msg": chk.skip_reason, "check": chk.to_dict()}

    # 确认保护
    params = {"project": name, "chapter": int(chapter),
              "shot": shot_id, "version": version, "kind": kind}
    tok = payload.get("confirm_token") or ""
    ok, info = danger.consume(tok, params)
    if not ok:
        raise HTTPException(403, f"需要确认：{info}")

    rp = AssetReplacer(d)
    ok, msg = rp.restore_variant(idx, version, kind=kind)
    if not ok:
        raise HTTPException(400, msg)

    try:
        danger.notify("asset.restore", params, {"msg": msg})
        danger.log("asset.restore", params, {"msg": msg})
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "msg": msg, "check": chk.to_dict()}

@router.get("/api/manual/pending/file")
def manual_pending_file(project: str = "", chapter: int = 1,
                        file: str = ""):
    """读 _待确认/ 里的单个文件（给缩略图用）。"""
    from fastapi.responses import FileResponse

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
        tm = TrashManager(PROJECTS)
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
    from fastapi.responses import FileResponse

    base = projects_dir() / project / (f"chapter_{chapter:03d}")
    zips = sorted(base.glob("素材包_*.zip"))
    if not zips:
        raise HTTPException(404, "素材包不存在，请先导出")

    z = zips[-1]
    return FileResponse(str(z), media_type="application/zip",
                        filename=z.name)
