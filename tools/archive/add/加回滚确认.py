# -*- coding: utf-8 -*-
"""给所有回滚操作加确认弹窗。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

# ============ 1. danger.py 加操作类型 ============
P1 = r'D:\deepseek文件区\manju\src\manju\core\danger.py'
t1 = io.open(P1, encoding='utf-8').read()
o1 = t1

OLD = '''    "asset.replace": {
        "name": "替换素材",
        "level": "info",
        "desc": "用本地文件替换某镜素材（旧版会备份）",
    },
}'''
NEW = '''    "asset.replace": {
        "name": "替换素材",
        "level": "info",
        "desc": "用本地文件替换某镜素材（旧版会备份）",
    },
    "asset.restore": {
        "name": "还原素材版本",
        "level": "warn",
        "desc": "用某个变体覆盖当前镜头素材",
    },
    "asset.choose": {
        "name": "选用版本",
        "level": "info",
        "desc": "标记某版本为当前选用（不覆盖文件）",
    },
    "trash.restore": {
        "name": "还原回收站",
        "level": "info",
        "desc": "把回收站条目还原到原位置",
    },
    "shot.restore": {
        "name": "还原镜头",
        "level": "warn",
        "desc": "用某版本覆盖当前镜头文件",
    },
}'''
if OLD in t1:
    t1 = t1.replace(OLD, NEW, 1)
    io.open(P1, 'w', encoding='utf-8').write(t1)
    print("danger.py: 加了 4 个操作类型")

# ============ 2. server.py 加确认 ============
P2 = r'D:\deepseek文件区\manju\src\manju\web\server.py'
t2 = io.open(P2, encoding='utf-8').read()
o2 = t2
changes = []

# 2a. assets_restore 加确认
OLD_A = '''@app.post("/api/assets/{name}/{chapter}/{shot_id}/restore")
def assets_restore(name, chapter, shot_id, payload: dict = Body(...)):
    """把某个变体还原为正式素材。"""
    from ..core.assets_mgr import AssetReplacer
    import re as _re

    d = _chapter_dir(name, chapter)
    m = _re.search(r"(\\\\d+)", shot_id)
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
    return {"ok": True, "msg": msg}'''

NEW_A = '''@app.post("/api/assets/{name}/{chapter}/{shot_id}/restore")
def assets_restore(name, chapter, shot_id, payload: dict = Body(...)):
    """把某个变体还原为正式素材（需要确认 token）。"""
    from ..core.assets_mgr import AssetReplacer
    from ..core.danger import danger
    import re as _re

    d = _chapter_dir(name, chapter)
    m = _re.search(r"(\\\\d+)", shot_id)
    if not m:
        raise HTTPException(400, "镜头名格式错误")
    idx = int(m.group(1))

    version = (payload.get("version") or "").strip()
    kind = payload.get("kind") or "image"
    if not version:
        raise HTTPException(400, "缺少 version")

    # 确认保护
    params = {"project": name, "chapter": int(chapter),
              "shot": shot_id, "version": version, "kind": kind}
    tok = payload.get("confirm_token") or ""
    ok, info = danger.consume(tok, params)
    if not ok:
        raise HTTPException(403, "需要确认：%s" % info)

    rp = AssetReplacer(d)
    ok, msg = rp.restore_variant(idx, version, kind=kind)
    if not ok:
        raise HTTPException(400, msg)

    try:
        danger.notify("asset.restore", params, {"msg": msg})
        danger.log("asset.restore", params, {"msg": msg})
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "msg": msg}'''

if OLD_A in t2:
    t2 = t2.replace(OLD_A, NEW_A, 1)
    changes.append("assets.restore 加确认")

# 2b. versions choose 加确认
OLD_C = '''@app.post("/api/versions/{name}/{chapter}/shots/{shot_id}/choose")
def versions_shot_choose(name, chapter, shot_id, payload: dict = Body(...)):
    """选用某版本。"""
    from ..core.versioning import VersionManager

    ver = (payload.get("version") or "").strip()
    kind = payload.get("kind") or "image"
    if not ver:
        raise HTTPException(400, "缺少 version")
    vm = VersionManager(_proj_dir(name), chapter=int(chapter))
    ok, msg = vm.choose_shot_version(shot_id, ver, kind=kind)
    if not ok:
        raise HTTPException(400, msg)
    return {"ok": True, "msg": msg}'''

NEW_C = '''@app.post("/api/versions/{name}/{chapter}/shots/{shot_id}/choose")
def versions_shot_choose(name, chapter, shot_id, payload: dict = Body(...)):
    """选用某版本（需要确认 token）。"""
    from ..core.versioning import VersionManager
    from ..core.danger import danger

    ver = (payload.get("version") or "").strip()
    kind = payload.get("kind") or "image"
    if not ver:
        raise HTTPException(400, "缺少 version")

    params = {"project": name, "chapter": int(chapter),
              "shot": shot_id, "version": ver, "kind": kind}
    tok = payload.get("confirm_token") or ""
    ok, info = danger.consume(tok, params)
    if not ok:
        raise HTTPException(403, "需要确认：%s" % info)

    vm = VersionManager(_proj_dir(name), chapter=int(chapter))
    ok, msg = vm.choose_shot_version(shot_id, ver, kind=kind)
    if not ok:
        raise HTTPException(400, msg)

    try:
        danger.notify("asset.choose", params, {"msg": msg})
        danger.log("asset.choose", params, {"msg": msg})
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "msg": msg}'''

if OLD_C in t2:
    t2 = t2.replace(OLD_C, NEW_C, 1)
    changes.append("versions.choose 加确认")

# 2c. trash restore 加确认
OLD_T = '''@app.post("/api/trash/{tid}/restore")
def trash_restore(tid):
    """还原回收站条目到原位置。"""
    from ..core.trash import trash
    from ..core.danger import danger

    ok, result = trash.restore(tid)'''

NEW_T = '''@app.post("/api/trash/{tid}/restore")
def trash_restore(tid, payload: dict = Body(default={})):
    """还原回收站条目到原位置（需要确认 token）。"""
    from ..core.trash import trash
    from ..core.danger import danger

    params = {"trash_id": tid}
    tok = (payload or {}).get("confirm_token") or ""
    ok, info = danger.consume(tok, params)
    if not ok:
        raise HTTPException(403, "需要确认：%s" % info)

    ok, result = trash.restore(tid)'''

if OLD_T in t2:
    t2 = t2.replace(OLD_T, NEW_T, 1)
    changes.append("trash.restore 加确认")

# 2d. batch choose 加确认（批量选用版本会覆盖文件）
OLD_BC = '''    # 删除操作需要确认
    if op == "delete":'''
NEW_BC = '''    # 删除和选用版本都需要确认（会覆盖当前文件）
    if op in ("delete", "choose"):'''
if OLD_BC in t2:
    t2 = t2.replace(OLD_BC, NEW_BC, 1)
    changes.append("batch.choose 加确认")

io.open(P2, 'w', encoding='utf-8').write(t2)
print("server.py 修改:")
for x in changes:
    print("  -", x)
