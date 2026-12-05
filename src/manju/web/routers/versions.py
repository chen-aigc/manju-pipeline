# -*- coding: utf-8 -*-
"""版本与快照路由（第 5 步，12 个路由）。

搬过来的：
    /api/versions/{name}/{chapter}                      版本总览
    /api/versions/{name}/{chapter}/script               剧本版本：读 / 归档
    /api/versions/{name}/{chapter}/script/{id}          读某个版本
    /api/versions/{name}/{chapter}/script/{a}/diff/{b}  两版对比
    /api/versions/{name}/{chapter}/script/{id}/rollback 回滚到某版
    /api/versions/{name}/{chapter}/shots/{shot_id}      镜头变体：列出 / 选中
    /api/snapshots/{name}                               项目快照：列 / 建
    /api/snapshots/{name}/{dir}/restore|delete          恢复 / 删除

依赖：
    core/versioning.py   VersionManager   剧本版本 + 镜头变体
    core/snapshots.py    ProjectSnapshots 整项目快照
    paths.proj_dir / chapter_dir          路径（从 server.py 搬来的）
    state.cancel_all_running              回滚/恢复前先停任务，避免边写边读

为什么不改逻辑：
    回滚有多重校验（版本 / 完整性 / 内容 / 运行态），那套在 core 里；
    这里只搬 HTTP 层。tests/test_versioning.py 11 个用例盯着版本部分。
"""
from fastapi import APIRouter, Body, HTTPException

from ...core.versioning import ProjectSnapshots, VersionManager
from ..paths import chapter_dir as _chapter_dir
from ..paths import proj_dir as _proj_dir
from ..state import cancel_all_running as _cancel_all_running

router = APIRouter()

@router.get("/api/versions/{name}/{chapter}")
def versions_overview(name, chapter):
    """版本总览：剧本版本、镜头变体、快照。"""
    from ...core.versioning import VersionManager

    proj = _proj_dir(name)
    vm = VersionManager(proj, chapter=int(chapter))
    return vm.overview()

@router.get("/api/versions/{name}/{chapter}/script")
def versions_script(name, chapter):
    """剧本版本列表。"""
    from ...core.versioning import VersionManager

    vm = VersionManager(_proj_dir(name), chapter=int(chapter))
    return {"versions": vm.list_script_versions()}

@router.post("/api/versions/{name}/{chapter}/script/archive")
def versions_script_archive(name, chapter, payload: dict = Body(default={})):
    """手动归档当前剧本。"""
    from ...core.versioning import VersionManager

    vm = VersionManager(_proj_dir(name), chapter=int(chapter))
    meta = vm.archive_script(
        reason=payload.get("reason") or "手动归档",
        source=payload.get("source") or "")
    if not meta:
        raise HTTPException(404, "剧本文件不存在")
    return {"ok": True, "version": meta}

@router.get("/api/versions/{name}/{chapter}/script/{version_id}")
def versions_script_read(name, chapter, version_id):
    """读某个版本的剧本内容。"""
    from ...core.versioning import VersionManager

    vm = VersionManager(_proj_dir(name), chapter=int(chapter))
    fv = vm.file_versions("script.json")
    content = fv.read(version_id)
    if content is None:
        raise HTTPException(404, "版本不存在")
    return {"version": version_id, "content": content}

@router.get("/api/versions/{name}/{chapter}/script/{va}/diff/{vb}")
def versions_script_diff(name, chapter, va, vb):
    """两个版本的差异。"""
    from ...core.versioning import VersionManager

    vm = VersionManager(_proj_dir(name), chapter=int(chapter))
    fv = vm.file_versions("script.json")
    return {"diff": fv.diff(va, vb)}

@router.post("/api/versions/{name}/{chapter}/script/{version_id}/rollback")
def versions_script_rollback(name, chapter, version_id, payload: dict = Body(default={})):
    """回滚剧本到某版本（需要确认 token）。"""
    from ...core.versioning import VersionManager
    from ...core.danger import danger

    # 回滚前置判断
    from ...core.rollback_guard import guard
    from ...core.rollback_policy import policy as rpolicy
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
                    "detail": f"取消任务失败：{msg}",
                    "cancelled": cancelled,
                })
            chk.info["cancelled_jobs"] = cancelled
        elif pol == "wait":
            from ...core.rollback_policy import policy as rp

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
        raise HTTPException(403, f"需要确认：{info}")

    vm = VersionManager(_proj_dir(name), chapter=int(chapter))
    ok, msg = vm.rollback_script(version_id)
    if not ok:
        raise HTTPException(400, msg)
    danger.notify("script.rollback", params, {"msg": msg})
    danger.log("script.rollback", params, {"msg": msg})
    return {"ok": True, "msg": msg, "check": chk.to_dict()}

@router.get("/api/versions/{name}/{chapter}/shots/{shot_id}")
def versions_shot(name, chapter, shot_id, kind: str = "image"):
    """某镜头的所有版本。"""
    from ...core.versioning import VersionManager

    vm = VersionManager(_proj_dir(name), chapter=int(chapter))
    sv = vm.shot_versions(kind)
    return {
        "shot_id": shot_id,
        "kind": kind,
        "versions": sv.list(shot_id),
        "chosen": sv.chosen(shot_id),
    }

@router.post("/api/versions/{name}/{chapter}/shots/{shot_id}/choose")
def versions_shot_choose(name, chapter, shot_id, payload: dict = Body(...)):
    """选用某版本（需要确认 token）。"""
    from ...core.versioning import VersionManager
    from ...core.danger import danger

    ver = (payload.get("version") or "").strip()
    kind = payload.get("kind") or "image"
    if not ver:
        raise HTTPException(400, "缺少 version")

    params = {"project": name, "chapter": int(chapter),
              "shot": shot_id, "version": ver, "kind": kind}
    tok = payload.get("confirm_token") or ""
    ok, info = danger.consume(tok, params)
    if not ok:
        raise HTTPException(403, f"需要确认：{info}")

    vm = VersionManager(_proj_dir(name), chapter=int(chapter))
    ok, msg = vm.choose_shot_version(shot_id, ver, kind=kind)
    if not ok:
        raise HTTPException(400, msg)

    try:
        danger.notify("asset.choose", params, {"msg": msg})
        danger.log("asset.choose", params, {"msg": msg})
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "msg": msg}

@router.get("/api/snapshots/{name}")
def snapshots_list(name):
    """项目快照列表。"""
    from ...core.versioning import ProjectSnapshots

    ps = ProjectSnapshots(_proj_dir(name))
    return {"snapshots": ps.list()}

@router.post("/api/snapshots/{name}")
def snapshots_create(name, payload: dict = Body(default={})):
    """创建快照。"""
    from ...core.versioning import VersionManager

    chapter = int(payload.get("chapter") or 1)
    vm = VersionManager(_proj_dir(name), chapter=chapter)
    ok, result = vm.create_snapshot(
        name=payload.get("name") or "",
        note=payload.get("note") or "")
    if not ok:
        raise HTTPException(400, result)
    return {"ok": True, "manifest": result}

@router.post("/api/snapshots/{name}/{snapshot_dir}/restore")
def snapshots_restore(name, snapshot_dir, payload: dict = Body(default={})):
    """从快照还原（需要确认 token）。"""
    from ...core.versioning import ProjectSnapshots
    from ...core.danger import danger

    # 还原前置判断
    from ...core.rollback_guard import guard

    ps = ProjectSnapshots(_proj_dir(name))
    manifest = ps.get(snapshot_dir)
    # 这个接口的路径里没有 {chapter}，chapter 只能从请求体里拿。
    # 之前这里直接用了一个不存在的 chapter 变量，一调就 NameError → 500。
    chapter = (payload or {}).get("chapter")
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
        raise HTTPException(403, f"需要确认：{info}")

    ok, msg = ps.restore(snapshot_dir)
    if not ok:
        raise HTTPException(400, msg)
    danger.notify("snapshot.restore", params, {"msg": msg})
    danger.log("snapshot.restore", params, {"msg": msg})
    return {"ok": True, "msg": msg, "check": chk.to_dict()}

@router.delete("/api/snapshots/{name}/{snapshot_dir}")
def snapshots_delete(name, snapshot_dir, confirm_token: str = ""):
    """删除快照（需要确认 token）。"""
    from ...core.versioning import ProjectSnapshots
    from ...core.danger import danger

    params = {"project": name, "dir": snapshot_dir}
    ok, info = danger.consume(confirm_token, params)
    if not ok:
        raise HTTPException(403, f"需要确认：{info}")

    ps = ProjectSnapshots(_proj_dir(name))
    ok, msg = ps.delete(snapshot_dir)
    if not ok:
        raise HTTPException(400, msg)
    danger.notify("snapshot.delete", params, {"msg": msg})
    danger.log("snapshot.delete", params, {"msg": msg})
    return {"ok": True, "msg": msg}
