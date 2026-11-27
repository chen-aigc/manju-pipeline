# -*- coding: utf-8 -*-
"""加回收站 API。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\web\server.py'
t = io.open(P, encoding='utf-8').read()
orig = len(t)

ANCHOR = '@app.get("/api/resources")'

NEW_API = '''# ---------------------------------------------------------------- 回收站
@app.get("/api/trash")
def trash_list(limit: int = 100):
    """回收站列表 + 统计。"""
    from ..core.trash import trash

    return {
        "items": trash.list(limit=limit),
        "stats": trash.stats(),
    }


@app.get("/api/trash/{tid}")
def trash_get(tid):
    """回收站某条目详情。"""
    from ..core.trash import trash

    item = trash.get(tid)
    if not item:
        raise HTTPException(404, "条目不存在")
    return item


@app.post("/api/trash/{tid}/restore")
def trash_restore(tid):
    """还原回收站条目到原位置。"""
    from ..core.trash import trash
    from ..core.danger import danger

    ok, result = trash.restore(tid)
    if not ok:
        raise HTTPException(400, result)

    try:
        danger.notify("trash.restore", {"trash_id": tid},
                      {"msg": "还原 %d 个文件" % result.get("restored", 0)})
        danger.log("trash.restore", {"trash_id": tid}, result)
    except Exception:  # noqa: BLE001
        pass

    return {"ok": True, "result": result}


@app.delete("/api/trash/{tid}")
def trash_purge(tid, confirm_token: str = ""):
    """永久删除回收站条目（需要确认 token）。"""
    from ..core.trash import trash
    from ..core.danger import danger

    params = {"trash_id": tid}
    ok, info = danger.consume(confirm_token, params)
    if not ok:
        raise HTTPException(403, "需要确认：%s" % info)

    ok, msg = trash.purge(tid)
    if not ok:
        raise HTTPException(400, msg)
    danger.notify("trash.purge", params, {"msg": msg})
    danger.log("trash.purge", params, {"msg": msg})
    return {"ok": True, "msg": msg}


@app.post("/api/trash/purge-expired")
def trash_purge_expired():
    """清理过期条目。"""
    from ..core.trash import trash

    result = trash.purge_expired()
    return {"ok": True, **result}


@app.delete("/api/trash")
def trash_clear(confirm_token: str = ""):
    """清空回收站（需要确认 token）。"""
    from ..core.trash import trash
    from ..core.danger import danger

    ok, info = danger.consume(confirm_token, {"action": "clear_all"})
    if not ok:
        raise HTTPException(403, "需要确认：%s" % info)

    result = trash.clear()
    danger.notify("trash.clear", {}, result)
    danger.log("trash.clear", {}, result)
    return {"ok": True, **result}


@app.get("/api/resources")'''

if ANCHOR in t:
    t = t.replace(ANCHOR, NEW_API, 1)

# 给 cleanup/lru 传 user
t = t.replace(
    '''    result = resources.cleanup(dry_run=False, max_safety=max_safety,
                               kinds=kinds)''',
    '''    result = resources.cleanup(dry_run=False, max_safety=max_safety,
                               kinds=kinds,
                               user=payload.get("user") or "")''')

t = t.replace(
    '''    result = resources.lru_evict(target_free_mb=target, dry_run=False)''',
    '''    result = resources.lru_evict(target_free_mb=target, dry_run=False,
                                 user=payload.get("user") or "")''')

# 给 batch execute 传 user
t = t.replace(
    '''    bo = BatchOps(d, _proj_dir(name))
    result = bo.execute(op, shots, extra=extra)''',
    '''    bo = BatchOps(d, _proj_dir(name))
    result = bo.execute(op, shots, extra=extra,
                        user=payload.get("user") or "")''')

io.open(P, 'w', encoding='utf-8').write(t)
print("长度:", orig, "->", len(t))
