# -*- coding: utf-8 -*-
"""任务辅助流程路由：批量操作 / 危险操作确认 / 进度 / 成本预估 / 健康修复（拆分自 misc.py，2026-12-06）。

这些是「跑任务时的辅助动作」：批量预览与执行、二次确认令牌、
进度聚合、提交前估成本、修复健康检查发现的小问题。
"""
from fastapi import APIRouter, Body, HTTPException, Request

from ... import config
from ..deps import current_user as _current_user
from ...core.danger import danger
from ..helpers import build_preview as _build_preview
from ..paths import chapter_dir as _chapter_dir
from ..paths import proj_dir as _proj_dir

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

@router.post("/api/confirm/request")
def confirm_request(request: Request, payload: dict = Body(...)):
    """申请危险操作的确认 token（不会执行任何操作）。"""
    from ...core.danger import OPS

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

    tok = payload.get("token") or ""
    ok, info = danger.verify(tok, payload.get("params"))
    return {"ok": ok, "info": info}

@router.get("/api/confirm/pending")
def confirm_pending():
    """当前挂起的确认。"""
    return {"pending": danger.pending()}

@router.get("/api/confirm/history")
def confirm_history(limit: int = 50):
    """危险操作历史。"""
    return {"history": danger.history(limit)}

@router.post("/api/confirm/cancel")
def confirm_cancel(payload: dict = Body(...)):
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
