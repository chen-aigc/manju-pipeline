# -*- coding: utf-8 -*-
"""加策略 API + 回滚时按策略执行。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\web\server.py'
t = io.open(P, encoding='utf-8').read()
orig = len(t)
changes = []

# ============ 1. 加策略 API ============
ANCHOR = '@app.get("/api/resources")'

POLICY_API = '''# ---------------------------------------------------------------- 回滚策略
@app.get("/api/rollback/policy")
def rollback_policy_get():
    """当前回滚策略 + 可选策略列表。"""
    from ..core.rollback_policy import policy

    return policy.summary()


@app.post("/api/rollback/policy")
def rollback_policy_set(payload: dict = Body(...)):
    """设置回滚策略。

    payload:
        default: "block" | "wait" | "cancel" | "force"
        per_op:  {"script": "block", "shot": "wait", ...}
    """
    from ..core.rollback_policy import policy

    return {"ok": True, **policy.set(
        default=payload.get("default"),
        per_op=payload.get("per_op"),
    )}


@app.get("/api/rollback/waiting")
def rollback_waiting():
    """等待队列（wait 策略下排队的回滚）。"""
    from ..core.rollback_policy import policy

    return {"waiting": policy.list_waiting()}


@app.post("/api/rollback/waiting/{qid}/cancel")
def rollback_waiting_cancel(qid):
    """取消排队中的回滚。"""
    from ..core.rollback_policy import policy

    ok, msg = policy.cancel_waiting(qid)
    return {"ok": ok, "msg": msg}


@app.get("/api/resources")'''

if '/api/rollback/policy' not in t:
    t = t.replace(ANCHOR, POLICY_API, 1)
    changes.append("策略 API")

# ============ 2. 取消所有运行中任务的辅助函数 ============
ANCHOR2 = '# ---------------------------------------------------------------- 回滚预检查'
HELPER = '''# ---------------------------------------------------------------- 回滚辅助
def _cancel_all_running(wait_seconds=30):
    """取消所有运行中的任务，等它们停下来。

    Returns:
        (ok, msg, cancelled_ids)
    """
    from ..core.runtime import runtime

    ids = runtime.running_jobs()
    if not ids:
        return True, "没有运行中的任务", []

    cancelled = []
    for jid in ids:
        try:
            ok, msg = manager.cancel(jid)
            if ok:
                cancelled.append(jid)
        except Exception as exc:  # noqa: BLE001
            print("[回滚] 取消 %s 失败：%r" % (jid, exc))

    # 等它们真的停下来
    deadline = time.time() + wait_seconds
    while time.time() < deadline:
        if not runtime.is_busy():
            return True, "已取消 %d 个任务" % len(cancelled), cancelled
        time.sleep(0.5)

    # 超时了
    still = runtime.running_jobs()
    return False, "取消超时，仍有 %d 个任务在跑" % len(still), cancelled


# ---------------------------------------------------------------- 回滚预检查'''

if ANCHOR2 in t and '_cancel_all_running' not in t:
    t = t.replace(ANCHOR2, HELPER, 1)
    changes.append("取消辅助函数")

# ============ 3. 剧本回滚按策略执行 ============
OLD_S = '''    # 回滚前置判断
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

NEW_S = '''    # 回滚前置判断
    from ..core.rollback_guard import guard
    from ..core.rollback_policy import policy as rpolicy
    ch_dir = _chapter_dir(name, chapter)

    # 允许请求里临时指定策略
    pol = (payload or {}).get("policy") or rpolicy.get("script")
    chk = guard.script(ch_dir, version_id, policy=pol)

    if not chk.ok:
        raise HTTPException(409, {
            "detail": "回滚被拒绝",
            "blockers": chk.blockers,
            "info": chk.info,
            "policy": pol,
            "hint": "可用策略：wait（排队）/ cancel（先取消）/ force（强制）",
        })
    if chk.skip:
        return {"ok": True, "skipped": True,
                "msg": chk.skip_reason, "check": chk.to_dict()}

    # 按策略处理运行中的任务
    if chk.job_running:
        if pol == "cancel":
            ok, msg, cancelled = _cancel_all_running()
            if not ok:
                raise HTTPException(409, {
                    "detail": "取消任务失败：%s" % msg,
                    "cancelled": cancelled,
                })
            chk.info["cancelled_jobs"] = cancelled
        elif pol == "wait":
            from ..core.rollback_policy import policy as rp

            def _do_rollback():
                vm2 = VersionManager(_proj_dir(name), chapter=int(chapter))
                return vm2.rollback_script(version_id)

            qid = rp.enqueue("script.rollback",
                             {"project": name, "version": version_id},
                             _do_rollback,
                             user=(payload or {}).get("user") or "")
            return {"ok": True, "queued": True, "queue_id": qid,
                    "msg": "已排队，等任务完成后自动回滚",
                    "check": chk.to_dict()}
        # force：直接继续

    params = {"project": name, "version": version_id}
    tok = (payload or {}).get("confirm_token") or ""
    ok, info = danger.consume(tok, params)
    if not ok:
        raise HTTPException(403, "需要确认：%s" % info)

    vm = VersionManager(_proj_dir(name), chapter=int(chapter))
    ok, msg = vm.rollback_script(version_id)'''

if OLD_S in t:
    t = t.replace(OLD_S, NEW_S, 1)
    changes.append("剧本回滚按策略")

io.open(P, 'w', encoding='utf-8').write(t)
print("修改:")
for c in changes:
    print("  -", c)
print()
print("长度:", orig, "->", len(t))
