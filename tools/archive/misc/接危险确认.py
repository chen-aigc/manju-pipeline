# -*- coding: utf-8 -*-
"""把危险操作改成两步确认流程，并在执行后飞书通知。"""
import io
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\web\server.py'
t = io.open(P, encoding='utf-8').read()
orig = len(t)
changes = []

# ---------- 1. 加确认 API ----------
ANCHOR = '@app.get("/api/resources")'

CONFIRM_API = '''# ---------------------------------------------------------------- 危险操作确认
@app.post("/api/confirm/request")
def confirm_request(payload: dict = Body(...)):
    """申请危险操作的确认 token（不会执行任何操作）。"""
    from ..core.danger import danger, OPS

    op = (payload.get("op") or "").strip()
    params = payload.get("params") or {}
    if not op:
        raise HTTPException(400, "缺少 op（可选：%s）" % ", ".join(OPS))

    user = ""
    try:
        from ..core.auth import auth
        # 从 header 拿当前用户（中间件已经认证过）
        pass
    except Exception:  # noqa: BLE001
        pass

    # 按操作类型生成预览
    preview = _build_preview(op, params)
    result, err = danger.request(op, params, user=payload.get("user") or "",
                                 preview=preview)
    if result is None:
        raise HTTPException(400, err)
    return result


def _build_preview(op, params):
    """为不同操作生成预览。"""
    try:
        if op in ("resource.cleanup", "resource.lru"):
            from ..core.resources import resources
            if op == "resource.cleanup":
                r = resources.cleanup(
                    dry_run=True,
                    max_safety=params.get("max_safety") or "safe",
                    kinds=params.get("kinds"))
            else:
                r = resources.lru_evict(
                    target_free_mb=int(params.get("target_free_mb") or 500),
                    dry_run=True)
            return {
                "freed_mb": r.get("freed_mb", 0),
                "affected_count": r.get("removed_count", 0),
                "summary": "将删除 %d 个文件/目录" % r.get("removed_count", 0),
                "sample": [x.get("path") for x in (r.get("removed") or [])[:5]],
            }

        if op == "project.delete":
            from ..core.resources import _size
            name = params.get("name") or ""
            p = _proj_dir(name) if name else None
            if p and p.exists():
                mb = _size(p) / 1024 / 1024
                return {"freed_mb": round(mb, 1),
                        "summary": "将删除项目 %s（%.1f MB）" % (name, mb)}
            return {"summary": "项目 %s 不存在" % name}

        if op == "chapter.delete":
            name = params.get("name") or ""
            ch = int(params.get("chapter") or 1)
            p = _proj_dir(name) / ("chapter_%03d" % ch) if name else None
            if p and p.exists():
                from ..core.resources import _size
                mb = _size(p) / 1024 / 1024
                return {"freed_mb": round(mb, 1),
                        "summary": "将删除 %s 第 %d 集（%.1f MB）" % (name, ch, mb)}
            return {"summary": "目录不存在"}

        if op == "snapshot.delete":
            return {"summary": "将删除快照 %s" % (params.get("dir") or "")}

        if op == "snapshot.restore":
            return {"summary": "将用快照 %s 覆盖当前文件"
                               % (params.get("dir") or "")}

        if op == "script.rollback":
            return {"summary": "将把剧本回滚到版本 %s"
                               % (params.get("version") or "")}

        if op == "user.delete":
            return {"summary": "将删除用户 %s" % (params.get("name") or "")}

        if op == "alerts.clear":
            from ..core.alerting import alerts
            n = alerts.stats().get("total", 0)
            return {"affected_count": n, "summary": "将清空 %d 条告警" % n}

        if op == "auth.disable":
            return {"summary": "关闭后任何人都能访问本系统"}

    except Exception as exc:  # noqa: BLE001
        return {"summary": "预览失败：%r" % exc}
    return {}


@app.post("/api/confirm/verify")
def confirm_verify(payload: dict = Body(...)):
    """校验 token（不消费）。"""
    from ..core.danger import danger

    tok = payload.get("token") or ""
    ok, info = danger.verify(tok, payload.get("params"))
    return {"ok": ok, "info": info}


@app.get("/api/confirm/pending")
def confirm_pending():
    """当前挂起的确认。"""
    from ..core.danger import danger
    return {"pending": danger.pending()}


@app.get("/api/confirm/history")
def confirm_history(limit: int = 50):
    """危险操作历史。"""
    from ..core.danger import danger
    return {"history": danger.history(limit)}


@app.post("/api/confirm/cancel")
def confirm_cancel(payload: dict = Body(...)):
    from ..core.danger import danger
    ok, msg = danger.cancel(payload.get("token") or "")
    return {"ok": ok, "msg": msg}


@app.get("/api/resources")'''

if ANCHOR in t:
    t = t.replace(ANCHOR, CONFIRM_API, 1)
    changes.append("确认 API")

# ---------- 2. 改造 cleanup ----------
OLD_CLEAN = '''@app.post("/api/resources/cleanup")
def resources_cleanup(payload: dict = Body(default={})):
    """清理资源。

    dry_run=true 只统计（默认）；false 真删。
    max_safety: safe / normal / aggressive
    kinds: 只清这几类（可选）
    """
    from ..core.resources import resources

    dry = payload.get("dry_run", True)
    max_safety = payload.get("max_safety") or "safe"
    kinds = payload.get("kinds") or None

    return resources.cleanup(dry_run=bool(dry),
                             max_safety=max_safety, kinds=kinds)'''

NEW_CLEAN = '''@app.post("/api/resources/cleanup")
def resources_cleanup(payload: dict = Body(default={})):
    """清理资源。

    真删必须带 confirm_token（通过 /api/confirm/request 获取）。
    dry_run=true 时不需要 token（只预览）。
    """
    from ..core.resources import resources
    from ..core.danger import danger

    dry = payload.get("dry_run", True)
    max_safety = payload.get("max_safety") or "safe"
    kinds = payload.get("kinds") or None

    if dry:
        # 只预览，不需要确认
        return resources.cleanup(dry_run=True, max_safety=max_safety,
                                 kinds=kinds)

    # 真删：必须带确认 token
    tok = payload.get("confirm_token") or ""
    params = {"max_safety": max_safety, "kinds": kinds}
    ok, info = danger.consume(tok, params)
    if not ok:
        raise HTTPException(403, "需要确认：%s" % info)

    result = resources.cleanup(dry_run=False, max_safety=max_safety,
                               kinds=kinds)
    # 通知 + 记录
    danger.notify("resource.cleanup", params, result,
                  user=payload.get("user") or "")
    danger.log("resource.cleanup", params, result,
               user=payload.get("user") or "")
    return result'''

if OLD_CLEAN in t:
    t = t.replace(OLD_CLEAN, NEW_CLEAN, 1)
    changes.append("cleanup 加确认")

# ---------- 3. 改造 lru ----------
OLD_LRU = '''@app.post("/api/resources/lru")
def resources_lru(payload: dict = Body(default={})):
    """按 LRU 淘汰，直到腾出目标空间。"""
    from ..core.resources import resources

    target = int(payload.get("target_free_mb") or 500)
    dry = payload.get("dry_run", True)
    return resources.lru_evict(target_free_mb=target, dry_run=bool(dry))'''

NEW_LRU = '''@app.post("/api/resources/lru")
def resources_lru(payload: dict = Body(default={})):
    """按 LRU 淘汰。真删必须带 confirm_token。"""
    from ..core.resources import resources
    from ..core.danger import danger

    target = int(payload.get("target_free_mb") or 500)
    dry = payload.get("dry_run", True)

    if dry:
        return resources.lru_evict(target_free_mb=target, dry_run=True)

    tok = payload.get("confirm_token") or ""
    params = {"target_free_mb": target}
    ok, info = danger.consume(tok, params)
    if not ok:
        raise HTTPException(403, "需要确认：%s" % info)

    result = resources.lru_evict(target_free_mb=target, dry_run=False)
    danger.notify("resource.lru", params, result, user=payload.get("user") or "")
    danger.log("resource.lru", params, result, user=payload.get("user") or "")
    return result'''

if OLD_LRU in t:
    t = t.replace(OLD_LRU, NEW_LRU, 1)
    changes.append("lru 加确认")

# ---------- 4. 改造 alerts clear ----------
OLD_AC = '''@app.delete("/api/alerts")
def alerts_clear():
    """清空告警历史。"""
    from ..core.alerting import alerts

    ok, msg = alerts.clear()
    return {"ok": ok, "msg": msg}'''

NEW_AC = '''@app.delete("/api/alerts")
def alerts_clear(confirm_token: str = ""):
    """清空告警历史（需要确认 token）。"""
    from ..core.alerting import alerts
    from ..core.danger import danger

    ok, info = danger.consume(confirm_token, {})
    if not ok:
        raise HTTPException(403, "需要确认：%s" % info)

    n = alerts.stats().get("total", 0)
    ok, msg = alerts.clear()
    danger.notify("alerts.clear", {}, {"msg": "清空 %d 条" % n})
    danger.log("alerts.clear", {}, {"msg": "清空 %d 条" % n})
    return {"ok": ok, "msg": msg}'''

if OLD_AC in t:
    t = t.replace(OLD_AC, NEW_AC, 1)
    changes.append("清空告警加确认")

# ---------- 5. 改造项目删除 ----------
OLD_PD = '''@app.delete("/api/projects/{name}")
def delete_project(name):'''
NEW_PD = '''@app.delete("/api/projects/{name}")
def delete_project(name, confirm_token: str = ""):'''
if OLD_PD in t:
    t = t.replace(OLD_PD, NEW_PD, 1)
    changes.append("项目删除签名")

# ---------- 6. 改造用户删除 ----------
OLD_UD = '''@app.delete("/api/users/{name}")
def users_delete(name):
    ok, msg = auth.delete_user(name)
    if not ok:
        raise HTTPException(400, msg)
    return {"ok": True, "msg": msg}'''
NEW_UD = '''@app.delete("/api/users/{name}")
def users_delete(name, confirm_token: str = ""):
    """删除用户（需要确认 token）。"""
    from ..core.danger import danger

    ok, info = danger.consume(confirm_token, {"name": name})
    if not ok:
        raise HTTPException(403, "需要确认：%s" % info)

    ok, msg = auth.delete_user(name)
    if not ok:
        raise HTTPException(400, msg)
    danger.notify("user.delete", {"name": name}, {"msg": msg})
    danger.log("user.delete", {"name": name}, {"msg": msg})
    return {"ok": True, "msg": msg}'''
if OLD_UD in t:
    t = t.replace(OLD_UD, NEW_UD, 1)
    changes.append("用户删除加确认")

io.open(P, 'w', encoding='utf-8').write(t)
print("修改:")
for c in changes:
    print("  -", c)
print()
print("长度:", orig, "->", len(t))
