# -*- coding: utf-8 -*-
"""给快照删除/还原、剧本回滚加上确认保护。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\web\server.py'
t = io.open(P, encoding='utf-8').read()
orig = len(t)
changes = []

# ---------- 1. 删除快照 ----------
OLD = '''@app.delete("/api/snapshots/{name}/{snapshot_dir}")
def snapshots_delete(name, snapshot_dir):
    """删除快照。"""
    from ..core.versioning import ProjectSnapshots

    ps = ProjectSnapshots(_proj_dir(name))
    ok, msg = ps.delete(snapshot_dir)
    if not ok:
        raise HTTPException(400, msg)
    return {"ok": True, "msg": msg}'''

NEW = '''@app.delete("/api/snapshots/{name}/{snapshot_dir}")
def snapshots_delete(name, snapshot_dir, confirm_token: str = ""):
    """删除快照（需要确认 token）。"""
    from ..core.versioning import ProjectSnapshots
    from ..core.danger import danger

    params = {"project": name, "dir": snapshot_dir}
    ok, info = danger.consume(confirm_token, params)
    if not ok:
        raise HTTPException(403, "需要确认：%s" % info)

    ps = ProjectSnapshots(_proj_dir(name))
    ok, msg = ps.delete(snapshot_dir)
    if not ok:
        raise HTTPException(400, msg)
    danger.notify("snapshot.delete", params, {"msg": msg})
    danger.log("snapshot.delete", params, {"msg": msg})
    return {"ok": True, "msg": msg}'''

if OLD in t:
    t = t.replace(OLD, NEW, 1)
    changes.append("快照删除加确认")

# ---------- 2. 还原快照 ----------
OLD2 = '''@app.post("/api/snapshots/{name}/{snapshot_dir}/restore")
def snapshots_restore(name, snapshot_dir):
    """从快照还原。"""
    from ..core.versioning import ProjectSnapshots

    ps = ProjectSnapshots(_proj_dir(name))
    ok, msg = ps.restore(snapshot_dir)
    if not ok:
        raise HTTPException(400, msg)
    return {"ok": True, "msg": msg}'''

NEW2 = '''@app.post("/api/snapshots/{name}/{snapshot_dir}/restore")
def snapshots_restore(name, snapshot_dir, payload: dict = Body(default={})):
    """从快照还原（需要确认 token）。"""
    from ..core.versioning import ProjectSnapshots
    from ..core.danger import danger

    params = {"project": name, "dir": snapshot_dir}
    tok = (payload or {}).get("confirm_token") or ""
    ok, info = danger.consume(tok, params)
    if not ok:
        raise HTTPException(403, "需要确认：%s" % info)

    ps = ProjectSnapshots(_proj_dir(name))
    ok, msg = ps.restore(snapshot_dir)
    if not ok:
        raise HTTPException(400, msg)
    danger.notify("snapshot.restore", params, {"msg": msg})
    danger.log("snapshot.restore", params, {"msg": msg})
    return {"ok": True, "msg": msg}'''

if OLD2 in t:
    t = t.replace(OLD2, NEW2, 1)
    changes.append("快照还原加确认")

# ---------- 3. 剧本回滚 ----------
OLD3 = '''@app.post("/api/versions/{name}/{chapter}/script/{version_id}/rollback")
def versions_script_rollback(name, chapter, version_id, payload: dict = Body(default={})):
    """回滚剧本到某版本。"""
    from ..core.versioning import VersionManager

    vm = VersionManager(_proj_dir(name), chapter=int(chapter))
    ok, msg = vm.rollback_script(version_id)
    if not ok:
        raise HTTPException(400, msg)
    return {"ok": True, "msg": msg}'''

NEW3 = '''@app.post("/api/versions/{name}/{chapter}/script/{version_id}/rollback")
def versions_script_rollback(name, chapter, version_id, payload: dict = Body(default={})):
    """回滚剧本到某版本（需要确认 token）。"""
    from ..core.versioning import VersionManager
    from ..core.danger import danger

    params = {"project": name, "version": version_id}
    tok = (payload or {}).get("confirm_token") or ""
    ok, info = danger.consume(tok, params)
    if not ok:
        raise HTTPException(403, "需要确认：%s" % info)

    vm = VersionManager(_proj_dir(name), chapter=int(chapter))
    ok, msg = vm.rollback_script(version_id)
    if not ok:
        raise HTTPException(400, msg)
    danger.notify("script.rollback", params, {"msg": msg})
    danger.log("script.rollback", params, {"msg": msg})
    return {"ok": True, "msg": msg}'''

if OLD3 in t:
    t = t.replace(OLD3, NEW3, 1)
    changes.append("剧本回滚加确认")

io.open(P, 'w', encoding='utf-8').write(t)
print("修改:")
for c2 in changes:
    print("  -", c2)
print()
print("长度:", orig, "->", len(t))
