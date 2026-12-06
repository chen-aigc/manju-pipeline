# -*- coding: utf-8 -*-
"""扩展能力路由：3D 渲染 / 电台 / 资源扫描 / GPU 监控（拆分自 misc.py，2026-12-06）。

这一组依赖外部程序或硬件（blender、ffmpeg、显卡），
装没装、能不能用都通过 probe 判断；不可用时返回 available=false 而不是报错。
"""
from fastapi import APIRouter, Body, HTTPException, Request

from ... import config
from pathlib import Path
from ..deps import current_user as _current_user
from ...core.danger import danger
from ..paths import proj_dir as _proj_dir

router = APIRouter()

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
