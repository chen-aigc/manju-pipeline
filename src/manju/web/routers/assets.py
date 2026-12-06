# -*- coding: utf-8 -*-
"""素材相关路由：素材库 / 人工素材待认领 / 素材包导出（第 7b 步，13 个）。

素材库读的是 chapter 目录下的 images/、videos/；
人工素材走「扫描 → 待认领 → 归位」三步，认不出进待确认队列。
剪映包导出把 40 镜按镜号归档成 5 个子目录 + 时间轴 + SRT。
"""
import json
import shutil
from fastapi import (APIRouter, Body, File, HTTPException, UploadFile)

from ...core.danger import danger
from ..helpers import name_quote  # noqa: F401
from ..paths import chapter_dir as _chapter_dir
from pathlib import Path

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


