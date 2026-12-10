# -*- coding: utf-8 -*-
"""任务路由（第 6 步）：提交 / 查询 / 取消 / 优先级 / 并发 / 进度。

搬过来的 10 个：
    GET    /api/jobs                      任务列表
    POST   /api/jobs                      提交任务
    GET    /api/jobs/queue                队列
    GET    /api/jobs/{id}                 详情
    DELETE /api/jobs/{id}                 删除
    POST   /api/jobs/{id}/cancel          取消
    POST   /api/jobs/{id}/priority        调优先级
    POST   /api/jobs/concurrency          调并发
    GET    /api/jobs/{id}/progress        进度
    GET    /api/jobs/{id}/progress/summary 进度汇总

依赖：
    state.manager  —— 全局唯一的 JobManager（提交/查询/取消都走它）
    core.runtime   —— 运行中任务登记（进度用）

为什么这组能先拆：
    边界干净：全部围绕 JobManager，不碰 projects 目录的增删改。
    写接口仍需人工过一遍：提交任务会真的起线程，测试用 mock provider 跑得很快。
"""
import json
from fastapi import APIRouter, Body, HTTPException, Request

from ... import config
from ..helpers import chapter_video as _chapter_video
from ..helpers import read_json as _read_json
from ..paths import projects_dir
from ..state import manager

router = APIRouter()

@router.post("/api/jobs")
def create_job(request: Request, payload: dict = Body(...)):
    # 任务归属：从鉴权中间件写入的 request.state.user 取，客户端改不了。
    # 优先用 display（「本机」「小王」这种人看的名字），没填再退回登录名。
    owner = ""
    try:
        u = getattr(getattr(request, "state", None), "user", None) if request is not None else None
        if isinstance(u, dict):
            owner = str(u.get("display") or u.get("name") or "")
        else:
            from ..deps import current_user
            owner = current_user(request) if request is not None else ""
    except Exception:  # noqa: BLE001
        owner = ""
    raw_project = payload.get("project")
    if raw_project is not None and not isinstance(raw_project, str):
        raise HTTPException(400, "项目名必须是文本")
    project = (raw_project or "").strip()
    if not project:
        raise HTTPException(400, "缺少项目名")
    # 统一名称校验（拒绝路径穿越 + shell 元字符 + 保留名）
    from ...core.validate import validate_name
    ok, why = validate_name(project, "项目名")
    if not ok:
        raise HTTPException(400, why)

    # stages 长度限制
    stages_in = payload.get("stages")
    if stages_in is not None:
        if not isinstance(stages_in, (list, tuple)):
            raise HTTPException(400, "stages 必须是数组")
        if len(stages_in) > 16:
            raise HTTPException(400, f"stages 最多 16 项（给了 {len(stages_in)}）")
        valid_stages = {"script", "image", "video", "audio", "bgm",
                        "edit", "report"}
        bad = [s for s in stages_in if s not in valid_stages]
        if bad:
            raise HTTPException(400, f'未知阶段：{bad[:3]!r}（可选 {"/".join(sorted(valid_stages))}）')

    start = int(payload.get("chapter") or 1)
    count = int(payload.get("count") or 1)
    count = max(1, min(30, count))          # 一次最多 30 集
    chapters = list(range(start, start + count))

    # 本次任务指定的引擎（可选，留空用配置默认值）
    providers = payload.get("providers")
    if providers is not None:
        if not isinstance(providers, dict):
            raise HTTPException(400, "providers 必须是对象")
        from ...plugins import registry as _reg
        _reg.load_all()
        allowed = {
            "script": set(_reg.registry_snapshot().get("script") or []),
            "image": set(_reg.registry_snapshot().get("image") or []),
            "video": set(_reg.registry_snapshot().get("video") or []),
            "tts": set(_reg.registry_snapshot().get("tts") or []),
            "bgm": set(_reg.registry_snapshot().get("bgm") or []),
            "edit": set(_reg.registry_snapshot().get("edit") or []),
        }
        bad = []
        for k, v in providers.items():
            if k not in allowed:
                bad.append(f"{k}（未知类别）")
            elif v not in allowed[k]:
                bad.append(f"{k}={v}（不存在该实现）")
        if bad:
            raise HTTPException(400, f'无效的引擎指定：{"；".join(bad)}')
        # 只保留非空值
        providers = {k: v for k, v in providers.items() if v} or None

    # 日限额检查：今天已经烧超了就不许再提交新任务。
    # 这是「事前」拦截，和熔断的「事中」中止互补——
    # 2026-11-26 那次欠费事故里，如果当时有这个检查，
    # 后面的几个任务根本不会启动。
    _limit = float(getattr(config, "DAILY_COST_LIMIT_YUAN", 0) or 0)
    if _limit > 0:
        try:
            from ...core.spend import spend as _spend
            _today = float((_spend.daily_summary(days=1) or {}).get("today") or 0)
        except Exception:  # noqa: BLE001
            _today = 0.0
        if _today >= _limit:
            raise HTTPException(429, (
                "今日已花费 ¥%.2f，超过日限额 ¥%.2f。"
                "确认要继续请在 .env 里调整 DAILY_COST_LIMIT_YUAN。"
                % (_today, _limit)))

    # 空跑保护：mock 系插件产出的是占位图和静音，写的位置却和真跑一样。
    # 如果目标项目已经存在，空跑会拿假数据覆盖真实剧本/配音/成片。
    # 这个事故真实发生过（断剑月白的 40 镜剧本和配音被一次空跑覆盖）。
    # 所以这里直接拒绝，让用户换个项目名再空跑。
    _is_dry = bool(providers) and (
        providers.get("script") == "mock"
        and providers.get("image") in ("placeholder", "mock"))
    if _is_dry:
        _proj_dir = projects_dir() / str(project)
        if _proj_dir.exists():
            raise HTTPException(409, (
                "「%s」已经有数据了，空跑会用它覆盖真实剧本和配音。"
                "空跑请用一个新项目名（比如 %s_空跑）。"
                % (project, project)))

    # 防重复提交：同项目 + 集数有交集的任务已经在跑或排队时，直接拒绝。
    #
    # 挡的是「按钮连点」「两个标签页同时点」这类误操作 ——
    # 前端会禁用按钮，但那是尽力而为；真正可靠的是后端这一层。
    # 每个重复任务都是真跑一遍（40 镜真出图），代价不小。
    try:
        with manager._lock:
            for _j in manager.jobs.values():
                if (_j.project or "") != project:
                    continue
                if _j.status not in ("queued", "running", "pending"):
                    continue
                overlap = set(_j.chapters or []) & set(chapters)
                if overlap:
                    raise HTTPException(409, (
                        "《%s》第 %s 集已经有任务在跑了（任务 %s，状态 %s）。"
                        "先等它结束，或者去任务列表里取消它。"
                        % (project,
                           "、".join(str(x) for x in sorted(overlap)),
                           _j.id, _j.status)))
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001
        # 检查本身出错不能让正常提交失败
        pass

    job = manager.submit(
        project, chapters,
        source_text=payload.get("topic") or payload.get("source_text") or "",
        target_shots=int(payload.get("target_shots") or 40),
        stages=payload.get("stages"),
        priority=payload.get("priority") or "normal",
        providers=providers,
        owner=owner,
    )
    return job.to_dict()

@router.get("/api/jobs/{job_id}/progress")
def job_progress(job_id, full: bool = False):
    """详细进度：每阶段的每个细项（含耗时、成本、日志、ETA）。

    full=true 时返回全部细项明细；默认只返回摘要。
    """
    from ...core.progress import tracker

    snap = tracker.snapshot(job_id, include_items=full)
    if snap is None:
        raise HTTPException(404, "没有这个任务的进度记录")
    return snap

@router.get("/api/jobs/{job_id}/progress/summary")
def job_progress_summary(job_id):
    """精简进度（给轮询用，不含细项明细）。"""
    from ...core.progress import tracker

    snap = tracker.summary(job_id)
    if snap is None:
        raise HTTPException(404, "没有这个任务的进度记录")
    return snap

@router.post("/api/jobs/{job_id}/priority")
def set_job_priority(job_id, payload: dict = Body(...)):
    """调整排队中任务的优先级。"""
    pri = (payload.get("priority") or "normal").strip()
    ok, msg = manager.set_priority(job_id, pri)
    if not ok:
        raise HTTPException(400, msg)
    job = manager.get(job_id)
    return {"ok": True, "msg": msg, "job": job.to_dict() if job else None}

@router.post("/api/jobs/concurrency")
def set_concurrency(payload: dict = Body(...)):
    """动态调整并发数。"""
    n = int(payload.get("max_concurrent") or 1)
    ok, msg = manager.set_max_concurrent(n)
    return {"ok": ok, "msg": msg, "max_concurrent": manager.max_concurrent}

@router.get("/api/jobs")
def list_jobs(limit: int = 50):
    return manager.list(limit)

@router.get("/api/jobs/queue")
def job_queue():
    """队列状态：正在跑的任务、排队中的任务及位置。"""
    return manager.queue_state()

@router.get("/api/jobs/{job_id}")
def job_detail(job_id):
    j = manager.get(job_id)
    if not j:
        raise HTTPException(404, "任务不存在")

    data = j.to_dict()

    # 补充这一集的实时数据（state / 成本 / 日志尾巴 / 产物）
    try:
        ch = projects_dir() / j.project / (f"chapter_{j.chapter:03d}")
        if ch.exists():
            st = _read_json(ch / "state.json", {}) or {}
            items = st.get("items") or {}

            counts = {}
            for v in items.values():
                k = v.get("status", "unknown")
                counts[k] = counts.get(k, 0) + 1

            by_stage = {}
            for key, v in items.items():
                stage = key.split("_")[0]
                d = by_stage.setdefault(stage, {"done": 0, "ok": 0,
                                                "degraded": 0, "failed": 0})
                d["done"] += 1
                s = v.get("status")
                if s == "ok":
                    d["ok"] += 1
                elif s == "degraded":
                    d["degraded"] += 1
                elif s == "failed":
                    d["failed"] += 1

            cost = _read_json(ch / "cost.json", {}) or {}
            todos = _read_json(ch / "manual_todo" / "todos.json", []) or []

            events = []
            ev_path = ch / "logs" / "events.jsonl"
            if ev_path.exists():
                lines = ev_path.read_text(encoding="utf-8",
                                          errors="replace").splitlines()
                for line in lines[-40:]:
                    try:
                        events.append(json.loads(line))
                    except Exception:  # noqa: BLE001
                        continue

            video = _chapter_video(ch, j.project, j.chapter)
            data["state_counts"] = counts
            data["by_stage"] = by_stage
            data["cost"] = cost.get("summary") or {}
            data["cost_records"] = (cost.get("records") or [])[-40:]
            data["todos"] = todos
            data["events"] = events
            data["has_video"] = video is not None
            data["video_size"] = video.stat().st_size if video is not None else 0
            data["has_report"] = (ch / "report.xlsx").exists()
            data["has_pack"] = (ch / "pack").exists()
    except Exception as exc:  # noqa: BLE001
        data["enrich_error"] = str(exc)

    return data

@router.delete("/api/jobs/{job_id}")
def delete_job(job_id: str):
    """删除一条任务记录。

    清理测试残留、删掉不想要的失败任务都走这里。
    不直接改 _jobs.json 的原因：服务在跑时内存里的副本会把它覆盖回去。
    """
    ok, reason = manager.delete(job_id)
    if not ok:
        raise HTTPException(409 if "跑" in reason else 404, reason)
    return {"ok": True, "deleted": job_id}

def _owner_guard(job, request):
    """取消任务的归属校验：本人或 admin 可以取消，其他角色只允许取消自己的。

    单独抽成函数是为了可测试：鉴权开关、角色、owner 三个条件的组合不写在端点里，
    用假 request 就能覆盖（端点里混着 manager.cancel 不好断言）。
    鉴权未开启（单机）时不限制 —— 只有一个人用，限制没有意义。
    """
    from fastapi import HTTPException as _HTTPException

    from ...core.auth import auth as _auth

    if job is None or request is None or not _auth.enabled():
        return True
    user = getattr(getattr(request, "state", None), "user", None) or {}
    role = user.get("role") if isinstance(user, dict) else ""
    me = user.get("name") if isinstance(user, dict) else str(user or "")
    owner = str(getattr(job, "owner", "") or "")
    if owner and me and me != owner and role != "admin":
        raise _HTTPException(403, "只能取消自己的任务（这个任务属于 %s）" % owner)
    return True


@router.post("/api/jobs/{job_id}/cancel")
def cancel_job(job_id: str, request: Request):
    """取消任务：本人或 admin 才能取消别人的任务。

    为什么要这层：多人共用一套系统时，误取消别人的任务等于毁掉几十分钟的产出。
    鉴权关闭（单机模式）时不限制 —— 只有一个人，限制没有意义。
    """
    job = manager.get(job_id) if hasattr(manager, "get") else None
    _owner_guard(job, request)
    ok, msg = manager.cancel(job_id)
    return {"ok": ok, "message": msg}
