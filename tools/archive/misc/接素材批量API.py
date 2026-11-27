# -*- coding: utf-8 -*-
"""给 Web 加素材/批量操作 API。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\web\server.py'
t = io.open(P, encoding='utf-8').read()
orig = len(t)

ANCHOR = '@app.get("/api/resources")'

NEW_API = '''# ---------------------------------------------------------------- 素材资产
@app.get("/api/assets/{name}/{chapter}")
def assets_list(name, chapter):
    """一集的全部素材清单（逐镜）。"""
    from ..core.assets_mgr import AssetInventory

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


@app.get("/api/assets/{name}/{chapter}/{shot_id}")
def assets_shot(name, chapter, shot_id):
    """单镜素材详细信息（含所有变体）。"""
    from ..core.assets_mgr import AssetInventory
    from ..core.versioning import ShotVersions
    import re as _re

    d = _chapter_dir(name, chapter)
    m = _re.search(r"(\\d+)", shot_id)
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
    variants_img = sv_img.list("shot_%03d" % idx)
    chosen_img = sv_img.chosen("shot_%03d" % idx)

    # 视频变体
    sv_vid = ShotVersions(d, kind="video")
    variants_vid = sv_vid.list("shot_%03d" % idx)

    return {
        "name": name, "chapter": int(chapter), "index": idx,
        "exists": True,
        "shot": hit[0],
        "variants": variants_img,
        "chosen": chosen_img,
        "video_variants": variants_vid,
    }


@app.post("/api/assets/{name}/{chapter}/{shot_id}/replace")
def assets_replace(name, chapter, shot_id, payload: dict = Body(...)):
    """用本地文件替换某镜素材。

    payload:
        kind: "image" | "video"
        source_path: 本地文件路径（服务端可访问的路径）
        backup: 是否备份旧版（默认 true）
    """
    from ..core.assets_mgr import AssetReplacer
    from ..core.danger import danger
    import re as _re

    d = _chapter_dir(name, chapter)
    m = _re.search(r"(\\d+)", shot_id)
    if not m:
        raise HTTPException(400, "镜头名格式错误")
    idx = int(m.group(1))

    kind = payload.get("kind") or "image"
    src = payload.get("source_path") or ""
    if not src:
        raise HTTPException(400, "缺少 source_path")
    if not Path(src).exists():
        raise HTTPException(400, "源文件不存在：%s" % src)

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
                      {"msg": "已替换 %s 的%s" % (shot_id,
                                                 "静帧" if kind == "image" else "视频")})
    except Exception:  # noqa: BLE001
        pass

    return {"ok": True, "result": result}


@app.post("/api/assets/{name}/{chapter}/{shot_id}/upload")
async def assets_upload(name, chapter, shot_id,
                        file: UploadFile = File(...),
                        kind: str = "image"):
    """上传文件直接替换某镜素材（multipart）。"""
    from ..core.assets_mgr import AssetReplacer
    import re as _re
    import tempfile

    d = _chapter_dir(name, chapter)
    m = _re.search(r"(\\d+)", shot_id)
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


@app.post("/api/assets/{name}/{chapter}/{shot_id}/restore")
def assets_restore(name, chapter, shot_id, payload: dict = Body(...)):
    """把某个变体还原为正式素材。"""
    from ..core.assets_mgr import AssetReplacer
    import re as _re

    d = _chapter_dir(name, chapter)
    m = _re.search(r"(\\d+)", shot_id)
    if not m:
        raise HTTPException(400, "镜头名格式错误")
    idx = int(m.group(1))

    version = (payload.get("version") or "").strip()
    kind = payload.get("kind") or "image"
    if not version:
        raise HTTPException(400, "缺少 version")

    rp = AssetReplacer(d)
    ok, msg = rp.restore_variant(idx, version, kind=kind)
    if not ok:
        raise HTTPException(400, msg)
    return {"ok": True, "msg": msg}


# ---------------------------------------------------------------- 批量操作
@app.get("/api/batch/ops")
def batch_ops_list():
    """可用的批量操作。"""
    from ..core.assets_mgr import BatchOps
    return {"ops": [{"name": k, "desc": v}
                    for k, v in BatchOps.OPS.items()]}


@app.post("/api/batch/{name}/{chapter}/preview")
def batch_preview(name, chapter, payload: dict = Body(...)):
    """预览批量操作影响。"""
    from ..core.assets_mgr import BatchOps

    d = _chapter_dir(name, chapter)
    op = payload.get("op") or ""
    shots = payload.get("shots") or []
    extra = payload.get("extra") or {}

    if not op:
        raise HTTPException(400, "缺少 op")
    if not shots:
        raise HTTPException(400, "缺少 shots（镜头序号列表）")

    bo = BatchOps(d, _proj_dir(name))
    return bo.preview(op, [int(x) for x in shots], extra=extra)


@app.post("/api/batch/{name}/{chapter}/execute")
def batch_execute(name, chapter, payload: dict = Body(...)):
    """执行批量操作。

    delete 需要 confirm_token。
    """
    from ..core.assets_mgr import BatchOps
    from ..core.danger import danger

    d = _chapter_dir(name, chapter)
    op = payload.get("op") or ""
    shots = [int(x) for x in (payload.get("shots") or [])]
    extra = payload.get("extra") or {}

    if not op:
        raise HTTPException(400, "缺少 op")
    if not shots:
        raise HTTPException(400, "缺少 shots")

    # 删除操作需要确认
    if op == "delete":
        tok = payload.get("confirm_token") or ""
        params = {"project": name, "chapter": int(chapter),
                  "shots": sorted(shots)}
        ok, info = danger.consume(tok, params)
        if not ok:
            raise HTTPException(403, "需要确认：%s" % info)

    bo = BatchOps(d, _proj_dir(name))
    result = bo.execute(op, shots, extra=extra)

    # 通知
    try:
        danger.notify("batch." + op,
                      {"project": name, "chapter": chapter,
                       "shots": shots},
                      {"msg": "成功 %d，失败 %d"
                              % (len(result.get("success") or []),
                                 len(result.get("failed") or [])),
                       "freed_mb": result.get("freed_mb", 0)})
        danger.log("batch." + op, {"shots": shots}, result)
    except Exception:  # noqa: BLE001
        pass

    return result


@app.get("/api/resources")'''

if ANCHOR in t:
    t = t.replace(ANCHOR, NEW_API, 1)

io.open(P, 'w', encoding='utf-8').write(t)
print("长度:", orig, "->", len(t))
