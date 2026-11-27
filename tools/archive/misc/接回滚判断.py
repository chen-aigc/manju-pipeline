# -*- coding: utf-8 -*-
"""把回滚判断接进 API。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\web\server.py'
t = io.open(P, encoding='utf-8').read()
orig = len(t)
changes = []

# ============ 1. 剧本回滚 ============
OLD1 = '''    params = {"project": name, "version": version_id}
    tok = (payload or {}).get("confirm_token") or ""
    ok, info = danger.consume(tok, params)
    if not ok:
        raise HTTPException(403, "需要确认：%s" % info)

    vm = VersionManager(_proj_dir(name), chapter=int(chapter))
    ok, msg = vm.rollback_script(version_id)'''
NEW1 = '''    # 回滚前置判断
    from ..core.rollback_guard import guard
    ch_dir = _chapter_dir(name, chapter)
    chk = guard.script(ch_dir, version_id)

    if not chk.ok:
        raise HTTPException(409, {
            "detail": "回滚被拒绝",
            "blockers": chk.blockers,
            "info": chk.info,
        })
    if chk.skip:
        return {"ok": True, "skipped": True,
                "msg": chk.skip_reason, "check": chk.to_dict()}

    params = {"project": name, "version": version_id}
    tok = (payload or {}).get("confirm_token") or ""
    ok, info = danger.consume(tok, params)
    if not ok:
        raise HTTPException(403, "需要确认：%s" % info)

    vm = VersionManager(_proj_dir(name), chapter=int(chapter))
    ok, msg = vm.rollback_script(version_id)'''

if OLD1 in t:
    t = t.replace(OLD1, NEW1, 1)
    changes.append("剧本回滚加判断")

# 返回里带上 check
OLD1B = '''    danger.notify("script.rollback", params, {"msg": msg})
    danger.log("script.rollback", params, {"msg": msg})
    return {"ok": True, "msg": msg}'''
NEW1B = '''    danger.notify("script.rollback", params, {"msg": msg})
    danger.log("script.rollback", params, {"msg": msg})
    return {"ok": True, "msg": msg, "check": chk.to_dict()}'''

if OLD1B in t:
    t = t.replace(OLD1B, NEW1B, 1)
    changes.append("剧本回滚返回 check")

# ============ 2. 镜头变体还原 ============
OLD2 = '''    # 确认保护
    params = {"project": name, "chapter": int(chapter),
              "shot": shot_id, "version": version, "kind": kind}
    tok = payload.get("confirm_token") or ""
    ok, info = danger.consume(tok, params)
    if not ok:
        raise HTTPException(403, "需要确认：%s" % info)

    rp = AssetReplacer(d)
    ok, msg = rp.restore_variant(idx, version, kind=kind)'''

NEW2 = '''    # 回滚前置判断
    from ..core.rollback_guard import guard
    chk = guard.shot(d, "shot_%03d" % idx, version, kind=kind)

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
        raise HTTPException(403, "需要确认：%s" % info)

    rp = AssetReplacer(d)
    ok, msg = rp.restore_variant(idx, version, kind=kind)'''

if OLD2 in t:
    t = t.replace(OLD2, NEW2, 1)
    changes.append("镜头还原加判断")

OLD2B = '''    try:
        danger.notify("asset.restore", params, {"msg": msg})
        danger.log("asset.restore", params, {"msg": msg})
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "msg": msg}'''
NEW2B = '''    try:
        danger.notify("asset.restore", params, {"msg": msg})
        danger.log("asset.restore", params, {"msg": msg})
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "msg": msg, "check": chk.to_dict()}'''

if OLD2B in t:
    t = t.replace(OLD2B, NEW2B, 1)
    changes.append("镜头还原返回 check")

# ============ 3. 回收站还原 ============
OLD3 = '''    params = {"trash_id": tid}
    tok = (payload or {}).get("confirm_token") or ""
    ok, info = danger.consume(tok, params)
    if not ok:
        raise HTTPException(403, "需要确认：%s" % info)

    ok, result = trash.restore(tid)'''

NEW3 = '''    # 还原前置判断
    from ..core.rollback_guard import guard
    item = trash.get(tid)
    chk = guard.trash(item)
    if not chk.ok:
        raise HTTPException(409, {
            "detail": "还原被拒绝",
            "blockers": chk.blockers,
            "info": chk.info,
        })

    params = {"trash_id": tid}
    tok = (payload or {}).get("confirm_token") or ""
    ok, info = danger.consume(tok, params)
    if not ok:
        raise HTTPException(403, "需要确认：%s" % info)

    ok, result = trash.restore(tid)'''

if OLD3 in t:
    t = t.replace(OLD3, NEW3, 1)
    changes.append("回收站还原加判断")

OLD3B = '''    try:
        danger.notify("trash.restore", {"trash_id": tid},
                      {"msg": "还原 %d 个文件" % result.get("restored", 0)})
        danger.log("trash.restore", {"trash_id": tid}, result)
    except Exception:  # noqa: BLE001
        pass

    return {"ok": True, "result": result}'''
NEW3B = '''    try:
        danger.notify("trash.restore", {"trash_id": tid},
                      {"msg": "还原 %d 个文件" % result.get("restored", 0)})
        danger.log("trash.restore", {"trash_id": tid}, result)
    except Exception:  # noqa: BLE001
        pass

    return {"ok": True, "result": result, "check": chk.to_dict()}'''

if OLD3B in t:
    t = t.replace(OLD3B, NEW3B, 1)
    changes.append("回收站还原返回 check")

# ============ 4. 快照还原 ============
OLD4 = '''    params = {"project": name, "dir": snapshot_dir}
    tok = (payload or {}).get("confirm_token") or ""
    ok, info = danger.consume(tok, params)
    if not ok:
        raise HTTPException(403, "需要确认：%s" % info)

    ps = ProjectSnapshots(_proj_dir(name))
    ok, msg = ps.restore(snapshot_dir)'''

NEW4 = '''    # 还原前置判断
    from ..core.rollback_guard import guard

    ps = ProjectSnapshots(_proj_dir(name))
    manifest = ps.get(snapshot_dir)
    ch_dir = _chapter_dir(name, chapter) if isinstance(chapter, int) else None
    if ch_dir is None:
        ch_dir = _proj_dir(name) / "chapter_001"
    chk = guard.snapshot(manifest, ch_dir)

    if not chk.ok:
        raise HTTPException(409, {
            "detail": "还原被拒绝",
            "blockers": chk.blockers,
            "info": chk.info,
        })

    params = {"project": name, "dir": snapshot_dir}
    tok = (payload or {}).get("confirm_token") or ""
    ok, info = danger.consume(tok, params)
    if not ok:
        raise HTTPException(403, "需要确认：%s" % info)

    ok, msg = ps.restore(snapshot_dir)'''

if OLD4 in t:
    t = t.replace(OLD4, NEW4, 1)
    changes.append("快照还原加判断")

OLD4B = '''    danger.notify("snapshot.restore", params, {"msg": msg})
    danger.log("snapshot.restore", params, {"msg": msg})
    return {"ok": True, "msg": msg}'''
NEW4B = '''    danger.notify("snapshot.restore", params, {"msg": msg})
    danger.log("snapshot.restore", params, {"msg": msg})
    return {"ok": True, "msg": msg, "check": chk.to_dict()}'''

if OLD4B in t:
    t = t.replace(OLD4B, NEW4B, 1)
    changes.append("快照还原返回 check")

# ============ 5. 加一个"预检查"API ============
ANCHOR = '@app.get("/api/resources")'
NEW_API = '''# ---------------------------------------------------------------- 回滚预检查
@app.post("/api/rollback/check")
def rollback_check(payload: dict = Body(...)):
    """回滚前的预检查（不执行任何操作）。"""
    from ..core.rollback_guard import guard

    kind = (payload.get("kind") or "").strip()
    name = (payload.get("name") or "").strip()
    chapter = int(payload.get("chapter") or 1)

    if kind == "script":
        ch_dir = _chapter_dir(name, chapter)
        chk = guard.script(ch_dir, payload.get("version") or "")
        return {"kind": kind, **chk.to_dict()}

    if kind == "shot":
        ch_dir = _chapter_dir(name, chapter)
        chk = guard.shot(ch_dir, payload.get("shot") or "",
                         payload.get("version") or "",
                         kind=payload.get("asset_kind") or "image")
        return {"kind": kind, **chk.to_dict()}

    if kind == "trash":
        from ..core.trash import trash
        item = trash.get(payload.get("trash_id") or "")
        chk = guard.trash(item)
        return {"kind": kind, **chk.to_dict()}

    if kind == "snapshot":
        from ..core.versioning import ProjectSnapshots
        ps = ProjectSnapshots(_proj_dir(name))
        manifest = ps.get(payload.get("dir") or "")
        ch_dir = _chapter_dir(name, chapter)
        chk = guard.snapshot(manifest, ch_dir)
        return {"kind": kind, **chk.to_dict()}

    raise HTTPException(400, "未知的 kind：%s（可选 script/shot/trash/snapshot）"
                        % kind)


@app.get("/api/resources")'''

if ANCHOR in t and '/api/rollback/check' not in t:
    t = t.replace(ANCHOR, NEW_API, 1)
    changes.append("预检查 API")

io.open(P, 'w', encoding='utf-8').write(t)
print("修改:")
for c in changes:
    print("  -", c)
print()
print("长度:", orig, "->", len(t))
