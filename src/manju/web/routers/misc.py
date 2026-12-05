# -*- coding: utf-8 -*-
"""杂项路由：设置 / 备份 / 风格 / 限流 / GPU / 资源 / 电台 / 3D / 批量 / 确认 / 统计 / 日志（第 7b 步，35 个）。

按前缀划分后剩下的都在这里：设置读写、备份、调色风格、
限流状态、GPU 监控、资源扫描清理、电台与 3D 扩展、
批量操作、危险操作确认令牌、全局统计、审计日志等。
它们是「外围能力」，业务耦合最浅，所以放最后拆。
"""
import json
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
from pathlib import Path

from ..paths import projects_dir, safe_rel
from ..helpers import EDITABLE
from ..helpers import build_preview as _build_preview
from ..helpers import key_status as _key_status
from ..deps import current_user as _current_user
from ..state import manager

router = APIRouter()

@router.post("/api/health/fix")
def health_fix():
    """跑一次自动修复（建目录、装缺失依赖），返回日志。"""
    from ...setup_check import run_setup
    import contextlib
    import io

    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            code = run_setup(fix=True)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, f"体检失败：{exc}")
    return {"ok": True, "exit": code, "log": buf.getvalue()[-5000:]}

@router.post("/api/estimate")
def estimate_cost(payload: dict = Body(default={})):
    """跑之前先算这集要花多少钱。

    单价来源：
        可灵 3.0   720p $0.084/s 1080p $0.112/s 4K $0.42/s（汇率 7.15）
        可灵出图   $0.028/张
        火山 TTS   6.5 元/万字符
        剧本       DeepSeek 按 token 估、GPT-4o 级按 0.64 元/集
    未公开牌价的（即梦/Vidu/海螺）标 estimate=True，界面会提示是估值。
    """
    shots = max(1, min(500, int(payload.get("shots") or 40)))
    sec_per = max(0.5, min(15.0, float(payload.get("seconds") or 3.0)))
    waste = max(0.0, min(1.0, float(payload.get("waste") or 0) / 100.0))

    image_p = payload.get("image") or config.IMAGE_PROVIDER
    video_p = payload.get("video") or config.VIDEO_PROVIDER
    tts_p = payload.get("tts") or config.TTS_PROVIDER
    script_p = payload.get("script") or config.SCRIPT_PROVIDER
    res = (payload.get("resolution") or "1080p").lower()

    total_sec = shots * sec_per
    tries = 1.0 + waste          # 生成次数（含废片重试）

    # ---------- 剧本 ----------
    script_price = {
        "deepseek": 0.05, "qwen": 0.08, "glm": 0.02, "doubao": 0.06,
        "siliconflow": 0.15, "kimi": 0.30, "openai": 0.64,
        "ollama": 0.0, "mock": 0.0, "manual": 0.0,
    }
    script_yuan = script_price.get(script_p, 0.10)
    script_est = script_p not in ("deepseek", "openai", "glm", "ollama", "mock")

    # ---------- 图生视频（每秒） ----------
    # 可灵按分辨率不同价（官方美元价 × 7.15）
    # 可灵官方按秒计费（美元 × 7.15）；5 秒起售，所以短镜头会浪费
    kling_by_res = {"720p": 0.60, "1080p": 0.80, "4k": 3.00}
    # 可灵最短 5 秒、即梦最短 4 秒 —— 短镜头要按起售时长计费
    min_sec = 5.0 if video_p == "kling" else (4.0 if video_p == "jimeng" else 1.0)
    per_shot = max(float(sec_per), min_sec)
    billed_sec = per_shot * shots * tries

    jimeng_price = {  # 火山方舟牌价（元/秒）
        "mini": (0.26, 0.26), "fast": (0.62, 0.62),
        "seedance-2-5": (1.51, 3.74), "seedance-2-0": (0.99, 2.48),
        "seedance-1-5": (0.99, 2.48), "lite-i2v": (0.60, 0.60),
    }
    jm = config.JIMENG_MODEL or ""
    jp = jimeng_price.get("seedance-2-0", (0.99, 2.48))
    for kw, pair in jimeng_price.items():
        if kw in jm.lower():
            jp = pair
            break
    jm_price = jp[1] if res == "1080p" else jp[0]

    vid_price = {
        "null": 0.0, "manual": 0.0,
        "kling": kling_by_res.get(res, 0.80),
        "jimeng": jm_price, "vidu": 0.30, "hailuo": 0.30,
        "blender": 0.02,        # 只烧电
    }
    per_sec = vid_price.get(video_p, 0.50)
    vid_yuan = per_sec * billed_sec
    vid_est = video_p in ("vidu", "hailuo")

    # ---------- 出图：分辨率越高越贵（云端） ----------
    if image_p == "openai_image":
        base_img = float(config.OPENAI_IMAGE_PRICE or 0.20)
        per_img = base_img * {"720p": 1.0, "1080p": 1.0, "4k": 2.0}.get(res, 1.0)
    else:
        per_img = {"comfyui": 0.0325, "sdwebui": 0.03, "placeholder": 0.0,
                   "manual": 0.0, "realistic": 0.05, "sdxl": 0.08
                   }.get(image_p, 0.10)
    img_yuan = per_img * shots * tries          # 废片要重画

    # ---------- 配音 ----------
    chars = shots * 25                          # 每镜约 25 字
    if tts_p == "edge":
        tts_yuan, tts_note = 0.0, "Edge 免费"
    elif tts_p == "volc":
        tts_yuan, tts_note = chars * 6.5 / 10000, "火山 6.5 元/万字符"
    elif tts_p == "mock":
        tts_yuan, tts_note = 0.0, "静音测试"
    else:
        tts_yuan, tts_note = 0.0, "人工录音"

    # ---------- 合计 ----------
    known = script_yuan + img_yuan + vid_yuan + tts_yuan
    items = [
        {"key": "script", "label": "剧本", "yuan": round(script_yuan, 4),
         "detail": f"{script_p} · 整集一次", "estimate": script_est},
        {"key": "image", "label": "出图", "yuan": round(img_yuan, 4),
         "detail": f"{round(shots * tries)} 张 × {per_img:.4f} 元（含 {waste * 100:.0f}% 重画）",
         "estimate": image_p == "openai_image"},
        {"key": "video", "label": "图生视频", "yuan": round(vid_yuan, 4),
         "detail": f"每镜 {per_shot:.0f} 秒 × {shots} 镜 ≈ {billed_sec:.0f} 秒计费 × {per_sec:.2f} 元/秒",
         "estimate": vid_est},
        {"key": "tts", "label": "配音", "yuan": round(tts_yuan, 4),
         "detail": f"{tts_note} · 约 {chars} 字", "estimate": False},
        {"key": "bgm", "label": "背景音乐", "yuan": 0.0,
         "detail": "自动合成免费", "estimate": False},
        {"key": "edit", "label": "剪辑", "yuan": 0.0,
         "detail": "本地 FFmpeg", "estimate": False},
    ]

    has_estimate = any(i["estimate"] for i in items)
    return {
        "shots": shots,
        "seconds": sec_per,
        "total_seconds": round(total_sec, 1),
        "waste_percent": waste * 100,
        "items": items,
        "total_yuan": f"{known:.2f}",
        # 有估值项时给一个 ±25% 区间，别让人以为是精确值
        "low_yuan": f"{known * 0.75:.2f}" if has_estimate else f"{known:.2f}",
        "high_yuan": f"{known * 1.25:.2f}" if has_estimate else f"{known:.2f}",
        "per_second_yuan": f"{known / total_sec if total_sec else 0:.4f}",
        "has_estimate": has_estimate,
        "combo": {"script": script_p, "image": image_p,
                  "video": video_p, "tts": tts_p},
    }

@router.post("/api/maintain/cleanup")
def cleanup(payload: dict = Body(default={})):
    """清理历史文件：每处 history 只留最近 keep 份；_trash 里超 7 天的删掉。"""
    keep = int(payload.get("keep") or 3)
    dry = bool(payload.get("dry_run"))
    freed = 0
    removed = 0
    dirs = []

    for proj in (projects_dir().iterdir() if projects_dir().exists() else []):
        if not proj.is_dir() or proj.name.startswith("_"):
            continue
        for hist in proj.rglob("history"):
            if not hist.is_dir():
                continue
            files = sorted(hist.glob("*"),
                           key=lambda p: p.stat().st_mtime, reverse=True)
            n = 0
            for f in files[keep:]:
                try:
                    sz = f.stat().st_size if f.is_file() else 0
                    if not dry:
                        if f.is_dir():
                            import shutil as _sh
                            _sh.rmtree(f)
                        else:
                            f.unlink()
                    freed += sz
                    removed += 1
                    n += 1
                except OSError:
                    pass
            if n:
                dirs.append(f"{hist.relative_to(PROJECTS)} ({n} 个)")

    trash = projects_dir() / "_trash"
    if trash.exists():
        import time as _t
        now = _t.time()
        for d in list(trash.iterdir()):
            try:
                if now - d.stat().st_mtime <= 7 * 86400:
                    continue
                import shutil as _sh
                sz = (sum(f.stat().st_size for f in d.rglob("*") if f.is_file())
                      if d.is_dir() else d.stat().st_size)
                if not dry:
                    if d.is_dir():
                        _sh.rmtree(d)
                    else:
                        d.unlink()
                freed += sz
                removed += 1
            except OSError:
                pass

    return {"ok": True, "dry_run": dry, "removed": removed,
            "freed_mb": round(freed / 1024 / 1024, 1),
            "dirs": dirs[:20]}

@router.get("/api/stats")
def global_stats():
    """首页概览：项目数、集数、成片数、累计成本。"""
    projects = 0
    chapters = 0
    videos_total = 0
    todos_total = 0
    chars_total = 0
    cost_si = 0          # 用整数丝累计，避免浮点误差

    if projects_dir().exists():
        for d in projects_dir().iterdir():
            if not d.is_dir() or d.name.startswith("_"):
                continue
            projects += 1
            mem = _read_json(d / "memory.json", {}) or {}
            chars_total += len(mem.get("characters") or {})

            for ch in d.glob("chapter_*"):
                chapters += 1
                num = ch.name.replace("chapter_", "")
                try:
                    num = int(num)
                except ValueError:
                    continue
                if _chapter_video(ch, d.name, num) is not None:
                    videos_total += 1
                todos = _read_json(ch / "manual_todo" / "todos.json", []) or []
                todos_total += len(todos)
                c = _read_json(ch / "cost.json", {}) or {}
                summary = c.get("summary") or {}
                try:
                    cost_si += int(round(float(
                        summary.get("total_min_yuan") or 0) * 10000))
                except (TypeError, ValueError):
                    pass

    return {
        "projects": projects,
        "chapters": chapters,
        "videos": videos_total,
        "characters": chars_total,
        "todos": todos_total,
        "cost_yuan": f"{cost_si / 10000.0:.4f}",
    }

@router.post("/api/confirm/request")
def confirm_request(request: Request, payload: dict = Body(...)):
    """申请危险操作的确认 token（不会执行任何操作）。"""
    from ...core.danger import danger, OPS

    op = (payload.get("op") or "").strip()
    params = payload.get("params") or {}
    if not op:
        raise HTTPException(400, f'缺少 op（可选：{", ".join(OPS)}）')

    # 按操作类型生成预览
    preview = _build_preview(op, params)
    result, err = danger.request(op, params, user=_current_user(request),
                                 preview=preview)
    if result is None:
        raise HTTPException(400, err)
    return result

@router.post("/api/confirm/verify")
def confirm_verify(payload: dict = Body(...)):
    """校验 token（不消费）。"""
    from ...core.danger import danger

    tok = payload.get("token") or ""
    ok, info = danger.verify(tok, payload.get("params"))
    return {"ok": ok, "info": info}

@router.get("/api/confirm/pending")
def confirm_pending():
    """当前挂起的确认。"""
    from ...core.danger import danger
    return {"pending": danger.pending()}

@router.get("/api/confirm/history")
def confirm_history(limit: int = 50):
    """危险操作历史。"""
    from ...core.danger import danger
    return {"history": danger.history(limit)}

@router.post("/api/confirm/cancel")
def confirm_cancel(payload: dict = Body(...)):
    from ...core.danger import danger
    ok, msg = danger.cancel(payload.get("token") or "")
    return {"ok": ok, "msg": msg}

@router.get("/api/batch/ops")
def batch_ops_list():
    """可用的批量操作。"""
    from ...core.assets_mgr import BatchOps
    return {"ops": [{"name": k, "desc": v}
                    for k, v in BatchOps.OPS.items()]}

@router.post("/api/batch/{name}/{chapter}/preview")
def batch_preview(name, chapter, payload: dict = Body(...)):
    """预览批量操作影响。"""
    from ...core.assets_mgr import BatchOps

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

@router.post("/api/batch/{name}/{chapter}/execute")
def batch_execute(request: Request, name, chapter,
                  payload: dict = Body(...)):
    """执行批量操作。

    delete 需要 confirm_token。
    """
    from ...core.assets_mgr import BatchOps
    from ...core.danger import danger

    d = _chapter_dir(name, chapter)
    op = payload.get("op") or ""
    shots = [int(x) for x in (payload.get("shots") or [])]
    extra = payload.get("extra") or {}

    if not op:
        raise HTTPException(400, "缺少 op")
    if not shots:
        raise HTTPException(400, "缺少 shots")

    # 删除和选用版本都需要确认（会覆盖当前文件）
    if op in ("delete", "choose"):
        tok = payload.get("confirm_token") or ""
        params = {"project": name, "chapter": int(chapter),
                  "shots": sorted(shots)}
        ok, info = danger.consume(tok, params)
        if not ok:
            raise HTTPException(403, f"需要确认：{info}")

    bo = BatchOps(d, _proj_dir(name))
    result = bo.execute(op, shots, extra=extra,
                        user=_current_user(request))

    # 通知
    try:
        danger.notify("batch." + op,
                      {"project": name, "chapter": chapter,
                       "shots": shots},
                      {"msg": f'成功 {len(result.get("success") or [])}，失败 {len(result.get("failed") or [])}',
                       "freed_mb": result.get("freed_mb", 0)})
        danger.log("batch." + op, {"shots": shots}, result)
    except Exception:  # noqa: BLE001
        pass

    return result

@router.get("/api/3d/scenes")
def scenes_3d():
    """列出可用的 3D 场景与渲染器。"""
    from ...core.extensions import probe_3d
    from ...plugins import registry as reg

    reg.load_all(force=True)
    snap = reg.registry_snapshot()
    info = probe_3d()

    renderers = []
    for name in snap.get("scene3d", []):
        cls = reg.get_class("scene3d", name)
        if not cls:
            continue
        try:
            inst = cls()
            renderers.append({
                "name": name,
                "available": bool(inst.available()),
                "engines": inst.supported_engines()
                if hasattr(inst, "supported_engines") else [],
            })
        except Exception as exc:  # noqa: BLE001
            renderers.append({"name": name, "available": False,
                              "error": str(exc)[:100]})

    return {
        "available": info["available"],
        "blender_exe": info["blender_exe"],
        "note": info["note"],
        "scenes": info["scenes"],
        "renderers": renderers,
    }

@router.post("/api/3d/render")
def render_3d(payload: dict = Body(...)):
    """渲染一个 3D 镜头。

    payload:
        scene_path:  .blend 文件路径（或场景名）
        scene_name:  场景名（scene_path 为空时用）
        camera:      {"fps":24, "duration_sec":3,
                      "keyframes":[{"frame":0,"location":[x,y,z],
                                    "rotation":[rx,ry,rz],"lens":50}]}
        spec:        {"width":1080,"height":1920,"fps":24,
                      "samples":64,"engine":"BLENDER_EEVEE",
                      "transparent":true}
        out_name:    输出子目录名（默认 "3d"）
        dry_run:     true 只校验不渲染
    """
    from ...core.extensions import (
        CameraPath, RenderSpec, SceneAsset,
    )

    scene_path = (payload.get("scene_path") or "").strip()
    scene_name = (payload.get("scene_name") or "scene").strip()

    if not scene_path:
        raise HTTPException(400, "缺少 scene_path（.blend 文件路径）")

    scene = SceneAsset(name=scene_name, blend_path=scene_path)
    if not scene.exists():
        raise HTTPException(400, f"场景文件不存在：{scene_path}")

    # 相机
    cam_data = payload.get("camera") or {}
    camera = CameraPath(
        name=cam_data.get("name") or "default",
        fps=int(cam_data.get("fps") or 24),
        duration_sec=float(cam_data.get("duration_sec") or 3.0),
    )
    for kf in (cam_data.get("keyframes") or []):
        try:
            camera.add_keyframe(
                int(kf.get("frame", 0)),
                tuple(kf.get("location") or (0, 0, 5)),
                tuple(kf.get("rotation") or (0, 0, 0)),
                float(kf.get("lens", 50)),
            )
        except Exception:  # noqa: BLE001
            pass

    if not camera.keyframes:
        # 默认：静止相机
        camera.add_keyframe(0, (0, -5, 3), (70, 0, 0))

    # 渲染参数
    spec_data = payload.get("spec") or {}
    spec = RenderSpec(
        width=int(spec_data.get("width") or 1080),
        height=int(spec_data.get("height") or 1920),
        fps=int(spec_data.get("fps") or camera.fps),
        samples=int(spec_data.get("samples") or 64),
        engine=spec_data.get("engine") or "BLENDER_EEVEE",
        transparent=bool(spec_data.get("transparent", True)),
    )

    if payload.get("dry_run"):
        return {
            "ok": True, "dry_run": True,
            "scene": scene.name,
            "frames": int(camera.duration_sec * camera.fps),
            "resolution": f"{spec.width}x{spec.height}",
            "engine": spec.engine,
        }

    # 真正渲染
    from ...plugins import base as pbase

    out_name = (payload.get("out_name") or "3d").strip()

    try:
        from ...core.orchestrator import Orchestrator
        d = _proj_dir(payload.get("project") or "")
        orc = Orchestrator(
            payload.get("project"), int(payload.get("chapter") or 1),
            project_dir=d)
        orc.bind_job(payload.get("job_id") or "")
        result = orc.render_3d(scene, camera, spec, out_name=out_name)
    except pbase.ProviderError as exc:
        raise HTTPException(500, f"3D 渲染失败：{exc}")
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, f"3D 渲染异常：{exc!r}")

    return {
        "ok": True,
        "frames": result.data.get("frames", 0) if result.data else 0,
        "duration": result.duration,
        "frames_dir": str(result.frames_dir) if result.frames_dir else None,
        "video": str(result.video) if result.video else None,
        "data": result.data,
    }

@router.get("/api/radio/providers")
def radio_providers():
    """可用的电台渲染器。"""
    from ...plugins import registry as reg

    reg.load_all(force=True)
    snap = reg.registry_snapshot()

    out = []
    for name in snap.get("radio", []):
        cls = reg.get_class("radio", name)
        if not cls:
            continue
        try:
            inst = cls()
            out.append({"name": name, "available": bool(inst.available())})
        except Exception as exc:  # noqa: BLE001
            out.append({"name": name, "available": False,
                        "error": str(exc)[:100]})
    return {"providers": out, "count": len(out)}

@router.post("/api/radio/render")
def render_radio(payload: dict = Body(...)):
    """渲染一期电台。

    payload:
        script: {"title":"", "host":"", "voice":"",
                 "bgm":"", "bgm_volume":0.25,
                 "segments":[{"kind":"speech","text":"...","voice":""},
                             {"kind":"silence","duration":1.0}]}
        out_name: 输出子目录名（默认 "radio"）
        dry_run:  true 只校验不渲染
    """
    from ...core.extensions import RadioPipeline

    script_data = payload.get("script") or {}
    if not isinstance(script_data, dict):
        raise HTTPException(400, "script 必须是对象")

    # 用 RadioPipeline.from_dict 构造脚本
    try:
        script = RadioPipeline.from_dict(script_data)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"script 格式错误：{exc!r}")

    segs = script.segments
    if not segs:
        raise HTTPException(400, "segments 不能为空")
    if len(segs) > 200:
        raise HTTPException(400, "segments 最多 200 段")

    if payload.get("dry_run"):
        return {
            "ok": True, "dry_run": True,
            "title": script.title,
            "segments": len(segs),
            "estimated_duration": round(script.total_duration_estimate(), 1),
        }

    out_name = (payload.get("out_name") or "radio").strip()

    try:
        from ...core.orchestrator import Orchestrator
        d = _proj_dir(payload.get("project") or "")
        orc = Orchestrator(
            payload.get("project"), int(payload.get("chapter") or 1),
            project_dir=d)
        orc.bind_job(payload.get("job_id") or "")
        result = orc.render_radio(script, out_name=out_name)
    except Exception as exc:  # noqa: BLE001
        import traceback
        tb = traceback.format_exc()
        print("[电台] 渲染失败:\n%s" % tb)
        raise HTTPException(500, "电台渲染失败：%r\n%s"
                            % (exc, tb.split("\n")[-3:]
                               if False else tb[-600:]))

    return {
        "ok": True,
        "audio": str(result.audio) if result.audio else None,
        "subtitle": str(result.subtitle) if result.subtitle else None,
        "duration": result.duration,
        "segments": result.segments,
    }

@router.get("/api/resources")
def resources_scan():
    """扫描资源占用（磁盘、可清理项、配额告警）。"""
    from ...core.resources import resources

    extra = []
    comfy = getattr(config, "COMFY_MODELS_DIR", "")
    if comfy and Path(comfy).exists():
        extra.append(("ComfyUI 模型", comfy))

    rep = resources.summary(extra_dirs=extra)

    # 配额告警也走统一告警系统
    try:
        from ...core.alerting import alerts
        alerts.load_from_config()
        for a in rep.get("quota_alerts") or []:
            alerts.emit(a["kind"], "disk", a["level"], a["msg"],
                        value=a.get("value"), limit=a.get("limit"))
    except Exception:  # noqa: BLE001
        pass

    return rep

@router.post("/api/resources/cleanup")
def resources_cleanup(request: Request,
                      payload: dict = Body(default={})):
    """清理资源。

    真删必须带 confirm_token（通过 /api/confirm/request 获取）。
    dry_run=true 时不需要 token（只预览）。
    """
    from ...core.resources import resources
    from ...core.danger import danger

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
        raise HTTPException(403, f"需要确认：{info}")

    result = resources.cleanup(dry_run=False, max_safety=max_safety,
                               kinds=kinds,
                               user=_current_user(request))
    # 通知 + 记录
    danger.notify("resource.cleanup", params, result,
                  user=_current_user(request))
    danger.log("resource.cleanup", params, result,
               user=_current_user(request))
    return result

@router.post("/api/resources/lru")
def resources_lru(request: Request,
                  payload: dict = Body(default={})):
    """按 LRU 淘汰。真删必须带 confirm_token。"""
    from ...core.resources import resources
    from ...core.danger import danger

    target = int(payload.get("target_free_mb") or 500)
    dry = payload.get("dry_run", True)

    if dry:
        return resources.lru_evict(target_free_mb=target, dry_run=True)

    tok = payload.get("confirm_token") or ""
    params = {"target_free_mb": target}
    ok, info = danger.consume(tok, params)
    if not ok:
        raise HTTPException(403, f"需要确认：{info}")

    result = resources.lru_evict(target_free_mb=target, dry_run=False,
                                 user=_current_user(request))
    danger.notify("resource.lru", params, result, user=_current_user(request))
    danger.log("resource.lru", params, result, user=_current_user(request))
    return result

@router.post("/api/resources/policy")
def resources_policy(payload: dict = Body(default={})):
    """修改清理策略/配额。"""
    from ...core.resources import resources

    return {"ok": True, "policy": resources.set_policy(**payload)}

@router.get("/api/progress/all")
def progress_all():
    """所有正在追踪的任务。"""
    from ...core.progress import tracker

    out = []
    for jid in tracker.list_jobs():
        s = tracker.summary(jid)
        if s:
            out.append(s)
    return {"count": len(out), "jobs": out}

@router.get("/api/gpu")
def gpu_status():
    """实时 GPU 状态（显存、利用率、温度、功耗、进程）。"""
    from ...core.gpu import gpu_monitor

    snap = gpu_monitor.snapshot()

    # 显存告警
    try:
        from ...core.spend import spend
        spend.load_budget_from_config()
        vram = (snap.get("summary") or {}).get("mem_used_mb", 0)
        snap["alerts"] = spend.check_alerts(vram_mb=vram)
    except Exception:  # noqa: BLE001
        snap["alerts"] = []

    return snap

@router.get("/api/gpu/task/{job_id}")
def gpu_task_usage(job_id):
    """某任务的算力消耗。"""
    from ...core.gpu import gpu_monitor

    usage = gpu_monitor.task_usage(job_id)
    if usage is None:
        return {"active": False, "job_id": job_id}
    return {"active": True, "job_id": job_id, **usage}

@router.get("/api/ratelimit")
def ratelimit_status():
    """限速状态。"""
    if manager.limiter is None:
        return {"enabled": False, "config": {}}
    return {
        "enabled": True,
        "status": manager.limiter.status(),
        "config": {
            "qps": manager.limiter.qps,
            "concurrency": manager.limiter.concurrency,
            "daily": manager.limiter.daily,
            "default_qps": manager.limiter.default_qps,
            "default_concurrency": manager.limiter.default_concurrency,
            "default_daily": manager.limiter.default_daily,
        },
    }

@router.post("/api/ratelimit/reset")
def ratelimit_reset():
    """清零日配额计数（测试用）。"""
    if manager.limiter is None:
        raise HTTPException(400, "限速器未启用")
    manager.limiter.reset_daily()
    return {"ok": True}

@router.get("/api/export/{name}")
def export_project_info(name):
    """导出项目清单（给人看/存档用）。"""
    d = _proj_dir(name)
    mem = _read_json(d / "memory.json", {}) or {}
    rows = []
    for ch in sorted(d.glob("chapter_*")):
        num = ch.name.replace("chapter_", "")
        try:
            num = int(num)
        except ValueError:
            continue
        video = _chapter_video(ch, name, num)
        cost = _read_json(ch / "cost.json", {}) or {}
        todos = _read_json(ch / "manual_todo" / "todos.json", []) or []
        rows.append({
            "chapter": num,
            "video": video is not None,
            "size_mb": round(video.stat().st_size / 1048576, 2) if video is not None else 0,
            "cost_yuan": (cost.get("summary") or {}).get("total_min_yuan"),
            "todos": len(todos),
        })
    return {
        "name": name,
        "characters": list((mem.get("characters") or {}).keys()),
        "props": list((mem.get("props") or {}).keys()),
        "chapters": rows,
        "total_cost": f'{sum(float(r["cost_yuan"] or 0) for r in rows):.4f}',
    }

@router.get("/api/logs/{name}")
def project_logs(name, limit: int = 200):
    """跨集汇总日志。"""
    d = _proj_dir(name)
    events = []
    for ch in sorted(d.glob("chapter_*")):
        p = ch / "logs" / "events.jsonl"
        if not p.exists():
            continue
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                events.append(json.loads(line))
            except Exception:  # noqa: BLE001
                continue
    events.sort(key=lambda e: e.get("ts", ""))
    return {"name": name, "total": len(events), "events": events[-limit:]}

@router.get("/api/radio/schema")
def radio_schema():
    """电台稿的 schema（给前端表单用）。"""
    return {
        "fields": {
            "title": "节目标题",
            "host": "主播名",
            "voice": "主播音色（如 zh-CN-XiaoxiaoNeural）",
            "bgm": "全片垫乐文件路径",
            "bgm_volume": "垫乐音量（0~1）",
        },
        "segment_kinds": {
            "speech": "口播（填 text + 可选 voice）",
            "music":  "垫乐段落（填 music + volume + fade_in/out）",
            "sfx":    "音效（填 music 路径）",
            "silence": "静默（填 duration 秒数）",
        },
        "voice_options": [
            {"id": "zh-CN-XiaoxiaoNeural", "desc": "女声·温柔"},
            {"id": "zh-CN-XiaoyiNeural", "desc": "女声·年轻"},
            {"id": "zh-CN-YunxiNeural", "desc": "男声·清朗"},
            {"id": "zh-CN-YunjianNeural", "desc": "男声·低沉"},
            {"id": "zh-CN-YunyangNeural", "desc": "男声·新闻"},
            {"id": "zh-CN-YunxiaNeural", "desc": "男声·少年"},
        ],
    }

@router.post("/api/radio/preview")
def radio_preview(payload: dict = Body(...)):
    """电台稿预览：只做估算，不实际合成。"""
    from ...core import extensions as ext

    try:
        rs = ext.RadioPipeline.from_dict(payload)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"电台稿解析失败：{exc!r}") from exc

    return {
        "script": rs.to_dict(),
        "estimated_duration": round(rs.total_duration_estimate(), 1),
        "segment_count": len(rs.segments),
        "note": "预览只做时长估算，实际合成需要 TTS + ffmpeg",
    }

@router.get("/api/settings")
def get_settings():
    from ...plugins import registry
    return {
        "values": {k: getattr(config, k, None) for k in EDITABLE},
        "providers": registry.registry_snapshot(),
        "env_path": str(config.ROOT / ".env"),
        "style_presets": getattr(config, "IMAGE_STYLE_PRESETS", {}),
        # 只给「填了没」，不给值。改密钥仍然要手动改 .env + 重启。
        "keys": _key_status(),
    }

@router.get("/api/style")
def get_style():
    """当前画风 + 可用预设。"""
    return {
        "current": getattr(config, "IMAGE_STYLE_SUFFIX", "") or "",
        "presets": getattr(config, "IMAGE_STYLE_PRESETS", {}),
    }

@router.post("/api/style")
def set_style(payload: dict = Body(...)):
    """改画风。传 preset="水墨" 用预设，或 suffix="自定义文本"。"""
    preset = str(payload.get("preset") or "").strip()
    suffix = payload.get("suffix")

    presets = getattr(config, "IMAGE_STYLE_PRESETS", {})
    if preset:
        if preset not in presets:
            raise HTTPException(400, f'未知画风：{preset}（可选 {" / ".join(presets)}）')
        suffix = presets[preset]

    suffix = (suffix or "").strip()
    # 长度限制，避免拼出超长 prompt
    if len(suffix) > 300:
        raise HTTPException(400, f"画风描述最多 300 字（给了 {len(suffix)}）")

    env_path = Path(config.ROOT) / ".env"
    lines = []
    if env_path.exists():
        lines = env_path.read_text(encoding="utf-8").splitlines()

    out = []
    seen = False
    for ln in lines:
        key = ln.split("=", 1)[0].strip() if "=" in ln else ""
        if key == "IMAGE_STYLE_SUFFIX" and not ln.lstrip().startswith("#"):
            out.append(f"IMAGE_STYLE_SUFFIX={suffix}")
            seen = True
        else:
            out.append(ln)
    if not seen:
        out.append(f"IMAGE_STYLE_SUFFIX={suffix}")

    from ...core import atomic
    atomic.atomic_write_text(env_path, "\n".join(out) + "\n")
    config.IMAGE_STYLE_SUFFIX = suffix

    return {"ok": True, "current": suffix,
            "preset": preset or None}

@router.post("/api/settings")
def set_settings(payload: dict = Body(...)):
    """写回 .env（保留未知行）。"""
    env_path = Path(config.ROOT) / ".env"
    values = {k: str(v) for k, v in (payload or {}).items() if k in EDITABLE}

    lines = []
    if env_path.exists():
        lines = env_path.read_text(encoding="utf-8").splitlines()

    seen = set()
    out = []
    for ln in lines:
        key = ln.split("=", 1)[0].strip() if "=" in ln else ""
        if key in values and not ln.lstrip().startswith("#"):
            out.append(f"{key}={values[key]}")
            seen.add(key)
        else:
            out.append(ln)
    for k, v in values.items():
        if k not in seen:
            out.append(f"{k}={v}")

    from ...core import atomic
    atomic.atomic_write_text(env_path, "\n".join(out) + "\n")

    # 热更新当前进程的配置对象（重启后彻底生效）
    for k, v in values.items():
        cur = getattr(config, k, None)
        try:
            if isinstance(cur, bool):
                setattr(config, k, v.lower() in ("1", "true", "yes"))
            elif isinstance(cur, int) and not isinstance(cur, bool):
                setattr(config, k, int(float(v)))
            elif isinstance(cur, float):
                setattr(config, k, float(v))
            else:
                setattr(config, k, v)
        except Exception:  # noqa: BLE001
            pass

    return {"ok": True, "written": values,
            "note": "部分配置需重启服务生效"}

@router.post("/api/backup")
def create_backup():
    """手动做一次备份（账本 + 关键 JSON）。"""
    from ...core import backup

    r = backup.backup_now(tag="manual")
    if not r.get("ok"):
        raise HTTPException(500, "备份失败")
    return r

@router.get("/api/backup")
def list_backups():
    """列出已有备份。"""
    from ...core import backup

    items = backup.list_backups()
    return {
        "count": len(items),
        "items": items,
        "root": str(backup.BACKUP_ROOT),
        "keep": backup.KEEP,
    }
