# -*- coding: utf-8 -*-
"""历史与质量路由：回收站 / 回滚 / 审核 / 状态体检（第 7b 步，15 个）。

回收站是软删除（可还原/彻底删/按天清）；
回滚有六重前置校验，四种策略（阻断/等待/取消/强制）；
审核是人工过片子的队列；状态体检查 state.json 是否漂移。
这些逻辑都在 core 里，这里只搬 HTTP 层。
"""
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
from ..state import manager

router = APIRouter()

@router.get("/api/trash")
def trash_list(limit: int = 100):
    """回收站列表 + 统计。"""
    from ...core.trash import trash

    return {
        "items": trash.list(limit=limit),
        "stats": trash.stats(),
    }

@router.get("/api/trash/{tid}")
def trash_get(tid):
    """回收站某条目详情。"""
    from ...core.trash import trash

    item = trash.get(tid)
    if not item:
        raise HTTPException(404, "条目不存在")
    return item

@router.post("/api/trash/{tid}/restore")
def trash_restore(tid, payload: dict = Body(default={})):
    """还原回收站条目到原位置（需要确认 token）。"""
    from ...core.trash import trash
    from ...core.danger import danger

    # 还原前置判断
    from ...core.rollback_guard import guard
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
        raise HTTPException(403, f"需要确认：{info}")

    ok, result = trash.restore(tid)
    if not ok:
        raise HTTPException(400, result)

    try:
        danger.notify("trash.restore", {"trash_id": tid},
                      {"msg": f'还原 {result.get("restored", 0)} 个文件'})
        danger.log("trash.restore", {"trash_id": tid}, result)
    except Exception:  # noqa: BLE001
        pass

    return {"ok": True, "result": result, "check": chk.to_dict()}

@router.delete("/api/trash/{tid}")
def trash_purge(tid, confirm_token: str = ""):
    """永久删除回收站条目（需要确认 token）。"""
    from ...core.trash import trash
    from ...core.danger import danger

    params = {"trash_id": tid}
    ok, info = danger.consume(confirm_token, params)
    if not ok:
        raise HTTPException(403, f"需要确认：{info}")

    ok, msg = trash.purge(tid)
    if not ok:
        raise HTTPException(400, msg)
    danger.notify("trash.purge", params, {"msg": msg})
    danger.log("trash.purge", params, {"msg": msg})
    return {"ok": True, "msg": msg}

@router.post("/api/trash/purge-expired")
def trash_purge_expired():
    """清理过期条目。"""
    from ...core.trash import trash

    result = trash.purge_expired()
    return {"ok": True, **result}

@router.delete("/api/trash")
def trash_clear(confirm_token: str = ""):
    """清空回收站（需要确认 token）。"""
    from ...core.trash import trash
    from ...core.danger import danger

    ok, info = danger.consume(confirm_token, {"action": "clear_all"})
    if not ok:
        raise HTTPException(403, f"需要确认：{info}")

    result = trash.clear()
    danger.notify("trash.clear", {}, result)
    danger.log("trash.clear", {}, result)
    return {"ok": True, **result}

@router.post("/api/rollback/check")
def rollback_check(payload: dict = Body(...)):
    """回滚前的预检查（不执行任何操作）。"""
    from ...core.rollback_guard import guard
    from ...core.runtime import runtime

    kind = (payload.get("kind") or "").strip()
    name = (payload.get("name") or "").strip()
    chapter = int(payload.get("chapter") or 1)

    # 调试信息
    debug = {
        "running_jobs": runtime.running_jobs(),
        "is_busy": runtime.is_busy(),
        "describe": runtime.describe(),
    }

    if kind == "script":
        ch_dir = _chapter_dir(name, chapter)
        chk = guard.script(ch_dir, payload.get("version") or "")
        return {"kind": kind, **chk.to_dict(), "_debug": debug}

    if kind == "shot":
        ch_dir = _chapter_dir(name, chapter)
        chk = guard.shot(ch_dir, payload.get("shot") or "",
                         payload.get("version") or "",
                         kind=payload.get("asset_kind") or "image")
        return {"kind": kind, **chk.to_dict(), "_debug": debug}

    if kind == "trash":
        from ...core.trash import trash
        item = trash.get(payload.get("trash_id") or "")
        chk = guard.trash(item)
        return {"kind": kind, **chk.to_dict(), "_debug": debug}

    if kind == "snapshot":
        from ...core.versioning import ProjectSnapshots
        ps = ProjectSnapshots(_proj_dir(name))
        manifest = ps.get(payload.get("dir") or "")
        ch_dir = _chapter_dir(name, chapter)
        chk = guard.snapshot(manifest, ch_dir)
        return {"kind": kind, **chk.to_dict(), "_debug": debug}

    raise HTTPException(400, f"未知的 kind：{kind}（可选 script/shot/trash/snapshot）")

@router.get("/api/rollback/policy")
def rollback_policy_get():
    """当前回滚策略 + 可选策略列表。"""
    from ...core.rollback_policy import policy

    return policy.summary()

@router.post("/api/rollback/policy")
def rollback_policy_set(payload: dict = Body(...)):
    """设置回滚策略。

    payload:
        default: "block" | "wait" | "cancel" | "force"
        per_op:  {"script": "block", "shot": "wait", ...}
    """
    from ...core.rollback_policy import policy

    return {"ok": True, **policy.set(
        default=payload.get("default"),
        per_op=payload.get("per_op"),
    )}

@router.get("/api/rollback/waiting")
def rollback_waiting():
    """等待队列（wait 策略下排队的回滚）。"""
    from ...core.rollback_policy import policy

    return {"waiting": policy.list_waiting()}

@router.post("/api/rollback/waiting/{qid}/cancel")
def rollback_waiting_cancel(qid):
    """取消排队中的回滚。"""
    from ...core.rollback_policy import policy

    ok, msg = policy.cancel_waiting(qid)
    return {"ok": ok, "msg": msg}

@router.get("/api/review/{name}/{chapter}")
def review_list(name, chapter):
    """读这一集的废图标记。"""
    from ...core.review import BadShots

    d = _chapter_dir(name, chapter)
    try:
        items = BadShots(d).all()
    except Exception as exc:  # noqa: BLE001
        # 标记文件坏了不该让审核页整个打不开
        return {"items": [], "count": 0, "error": str(exc)[:200]}
    return {"items": items, "count": len(items)}

@router.get("/api/statecheck/{name}/{chapter}")
def state_check(name, chapter):
    """状态体检：核对 state.json 的记录和磁盘实际文件是否一致。

    为什么需要（2026-11-27 真实事故）：
        断剑月白第 1 集的 state.json 是 11-20 的旧版（41 项），
        而 11-26 真实跑完写的是 114 项 —— 22 个配音项在记录里查不到。
        数据文件没丢，但下次重跑会以为「没做过」而重复生成：
        出图一项 ¥0.20，视频一项 ¥4，整集重跑可能几十上百块。

    自动备份解决不了这个 —— 备份只能回滚，不会告诉你「现在这份是旧的」。
    """
    from ...core.state_check import check_chapter

    d = _chapter_dir(name, chapter)
    r = check_chapter(d)
    r["project"] = name
    return r

@router.post("/api/review/{name}/{chapter}/{shot_id}")
def review_toggle(name, chapter, shot_id: int, payload: dict = Body(default={})):
    """标记 / 取消标记某一镜。

    payload:
        bad    : true 标记、false 取消；不传则「有就取消、没有就标记」
        reason : 备注（可选，最长 120 字）
    """
    from ...core.review import BadShots

    d = _chapter_dir(name, chapter)
    if shot_id < 1:
        raise HTTPException(400, "镜号必须 ≥ 1")

    # 镜号不能超出剧本范围 —— 否则前端一误点就在文件里留垃圾
    try:
        script = _read_json(d / "script.json", None)
        total = len((script or {}).get("shots") or [])
        if total and shot_id > total:
            raise HTTPException(400, f"本集只有 {total} 镜，没有第 {shot_id} 镜")
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001
        pass

    bs = BadShots(d)
    want = payload.get("bad")
    reason = payload.get("reason") or ""
    try:
        if want is None:
            marked, items = bs.toggle(shot_id, reason)
        elif want:
            items = bs.mark(shot_id, reason)
            marked = True
        else:
            items = bs.unmark(shot_id)
            marked = False
    except Exception as exc:  # noqa: BLE001
        # 落盘失败必须报错，不能让前端以为标上了
        raise HTTPException(500, f"保存失败：{exc}") from exc

    return {"ok": True, "shot": shot_id, "marked": marked,
            "items": items, "count": len(items)}

@router.delete("/api/review/{name}/{chapter}")
def review_clear(name, chapter):
    """清空这一集的全部废图标记。"""
    from ...core.review import BadShots

    d = _chapter_dir(name, chapter)
    try:
        BadShots(d).clear()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, f"清空失败：{exc}") from exc
    return {"ok": True, "items": [], "count": 0}

@router.get("/api/audit/{name}/{chapter}")
def get_audit(name, chapter: int):
    """一次性返回这一集的全部质量审核结果。

    三份报告分别来自不同机制，放在一起看才有意义：
        consistency_report.json  像素指纹对基准（找出整体明暗异常）
        cluster_audit.json       批内聚类（找出「和同批角色不像」的那几镜）
        characters/ 目录         哪些角色有三视图、哪些只有单张

    为什么合在一个接口返回：
        前端要同时展示这三块，分三次请求既慢又容易拿到不一致的快照。
        这里读的是同一时刻的磁盘文件，至少保证前后一致。
    """
    d = _proj_dir(name) / (f"chapter_{int(chapter):03d}")

    consistency = _read_json(d / "consistency_report.json", None)
    cluster = _read_json(d / "cluster_audit.json", None)

    # 角色三视图状态
    # 定妆照目录有两个可能的叫法：characters（新）和 chars（旧项目）
    # 两边都要看，否则老项目会显示「角色数 0」。
    chars = []
    chars_dir = None
    for cand in ("characters", "chars"):
        p = d / cand
        if p.exists():
            chars_dir = p
            break
    if chars_dir is not None:
        try:
            from ...core.char_views import find_views, VIEW_SUFFIXES
            seen = set()
            # 1) 子目录形式的角色
            for p in chars_dir.iterdir():
                if p.is_dir():
                    seen.add(p.name)
            # 2) 平铺文件形式的角色（取文件名第一段）
            for p in chars_dir.iterdir():
                if not p.is_file():
                    continue
                if p.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
                    continue
                stem = p.stem
                # 跳过自动生成的拼图和对比图
                if stem.endswith("_sheet") or stem.startswith("_"):
                    continue
                # 去掉 _三视图_front 之类的后缀
                for suffix in VIEW_SUFFIXES:
                    for sep in ("_三视图_", "_", " "):
                        tag = sep + suffix
                        if stem.endswith(tag):
                            stem = stem[:-len(tag)]
                            break
                base = stem.split("_")[0]
                if base:
                    seen.add(base)

            for cname in sorted(seen):
                views = find_views(chars_dir, cname)
                sheet = None
                for cand in (chars_dir / cname / (f"{cname}_sheet.png"),
                             chars_dir / (f"{cname}_sheet.png")):
                    if cand.exists():
                        sheet = cand
                        break
                chars.append({
                    "name": cname,
                    "dir": chars_dir.name,
                    "views": sorted(views.keys()),
                    "has_sheet": bool(sheet),
                    "sheet_path": str(sheet) if sheet else "",
                })
        except Exception as exc:  # noqa: BLE001
            chars = [{"error": str(exc)[:120]}]

    return {
        "project": name,
        "chapter": chapter,
        "consistency": consistency,
        "cluster": cluster,
        "characters": chars,
    }
