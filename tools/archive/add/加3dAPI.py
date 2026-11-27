# -*- coding: utf-8 -*-
"""加 3D / 电台的 Web API。

新增：
    GET  /api/3d/scenes              列出可用场景
    POST /api/3d/render              渲染 3D 镜头
    GET  /api/radio/providers        可用的电台渲染器
    POST /api/radio/render           渲染电台
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\web\server.py'
t = io.open(P, encoding='utf-8').read()
orig = len(t)

ANCHOR = '@app.get("/api/resources")'

NEW_API = '''# ---------------------------------------------------------------- 3D 场景
@app.get("/api/3d/scenes")
def scenes_3d():
    """列出可用的 3D 场景与渲染器。"""
    from ..core.extensions import probe_3d
    from ..plugins import registry as reg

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


@app.post("/api/3d/render")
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
    from ..core.extensions import (
        CameraPath, RenderSpec, SceneAsset,
    )

    scene_path = (payload.get("scene_path") or "").strip()
    scene_name = (payload.get("scene_name") or "scene").strip()

    if not scene_path:
        raise HTTPException(400, "缺少 scene_path（.blend 文件路径）")

    scene = SceneAsset(name=scene_name, blend_path=scene_path)
    if not scene.exists():
        raise HTTPException(400, "场景文件不存在：%s" % scene_path)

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
            "resolution": "%dx%d" % (spec.width, spec.height),
            "engine": spec.engine,
        }

    # 真正渲染
    from ..plugins import base as pbase

    out_name = (payload.get("out_name") or "3d").strip()

    try:
        from ..core.orchestrator import Orchestrator
        d = _proj_dir(payload.get("project") or "")
        orc = Orchestrator(
            payload.get("project"), int(payload.get("chapter") or 1),
            project_dir=d)
        orc.bind_job(payload.get("job_id") or "")
        result = orc.render_3d(scene, camera, spec, out_name=out_name)
    except pbase.ProviderError as exc:
        raise HTTPException(500, "3D 渲染失败：%s" % exc)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, "3D 渲染异常：%r" % exc)

    return {
        "ok": True,
        "frames": result.data.get("frames", 0) if result.data else 0,
        "duration": result.duration,
        "frames_dir": str(result.frames_dir) if result.frames_dir else None,
        "video": str(result.video) if result.video else None,
        "data": result.data,
    }


# ---------------------------------------------------------------- 电台
@app.get("/api/radio/providers")
def radio_providers():
    """可用的电台渲染器。"""
    from ..plugins import registry as reg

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


@app.post("/api/radio/render")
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
    from ..core.extensions import RadioPipeline, RadioScript, RadioSegment

    script_data = payload.get("script") or {}
    if not isinstance(script_data, dict):
        raise HTTPException(400, "script 必须是对象")

    # 用 RadioPipeline.from_dict 构造脚本
    try:
        script = RadioPipeline.from_dict(script_data)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, "script 格式错误：%r" % exc)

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
        from ..core.orchestrator import Orchestrator
        d = _proj_dir(payload.get("project") or "")
        orc = Orchestrator(
            payload.get("project"), int(payload.get("chapter") or 1),
            project_dir=d)
        orc.bind_job(payload.get("job_id") or "")
        result = orc.render_radio(script, out_name=out_name)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, "电台渲染失败：%r" % exc)

    return {
        "ok": True,
        "audio": str(result.audio) if result.audio else None,
        "subtitle": str(result.subtitle) if result.subtitle else None,
        "duration": result.duration,
        "segments": result.segments,
    }


@app.get("/api/resources")'''

if '/api/3d/scenes' not in t:
    t = t.replace(ANCHOR, NEW_API, 1)
    print("✅ 已插入 3D / 电台 API")
else:
    print("⚠️ API 已存在")

io.open(P, 'w', encoding='utf-8').write(t)
print("server.py: %d -> %d 行" % (orig, len(t)))
