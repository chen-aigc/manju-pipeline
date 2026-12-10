# -*- coding: utf-8 -*-
"""系统类路由：健康检查 / 全局统计 / 插件清单 / 能力探测 / GPU。

从 server.py 搬来。这一组的共同点：
    · 全是只读接口（health/fix 除外）
    · 不碰业务数据写入（不改 projects、不改账本）
    · 有缓存（健康检查 8 秒、磁盘 120 秒），所以状态局部放在本模块里

当前搬过来的（第 2 步）：
    GET  /api/health
    GET  /api/plugins
    GET  /api/capabilities
    _comfy_url / _probe_comfy / _HEALTH_CACHE / _HEALTH_TTL（只被 health 用）

还没搬（留到后续步骤，因为依赖更重）：
    GET  /api/stats     依赖多张表聚合
    GET  /api/gpu       依赖 nvidia-smi 解析
    POST /api/health/fix 依赖 integrity 修复流程
"""
import time

from fastapi import APIRouter

from ... import config
from ..paths import projects_dir
from ..state import manager

router = APIRouter()

# ---------------------------------------------------------------- 健康检查缓存
_HEALTH_CACHE = {"ts": 0.0, "data": None}
_HEALTH_TTL = 8.0          # 秒，别每次都探 ComfyUI


def _comfy_url():
    """ComfyUI 地址（兼容两种配置名）。"""
    return (getattr(config, "COMFY_URL", "")
            or getattr(config, "COMFY_HOST", "")
            or "http://127.0.0.1:8188").rstrip("/")


def _probe_comfy(timeout=0.6):
    """探 ComfyUI 是否在线。超时压到 0.6 秒，避免页面被拖住。"""
    try:
        import httpx
        with httpx.Client(timeout=timeout, trust_env=False) as c:
            return c.get(_comfy_url() + "/system_stats").status_code == 200
    except Exception:  # noqa: BLE001
        return False


@router.get("/api/health")
def health(fresh: int = 0):
    now = time.time()
    if (not fresh) and _HEALTH_CACHE["data"] is not None \
            and now - _HEALTH_CACHE["ts"] < _HEALTH_TTL:
        return _HEALTH_CACHE["data"]

    from ...plugins import registry
    out = {"ok": True, "projects_dir": str(projects_dir())}
    try:
        out["providers"] = registry.registry_snapshot()
    except Exception as exc:  # noqa: BLE001
        out["providers_error"] = str(exc)

    out["comfyui"] = _probe_comfy()
    out["llm"] = bool(config.LLM_API_KEY)
    out["running"] = manager._running
    out["jobs"] = len(manager.jobs)
    out["usage_mysql"] = _usage_mysql_status()

    # 看门狗心跳：外部监控脚本靠心跳文件判断服务是否活着；这里顺手暴露给界面/脚本
    try:
        from ...core import watchdog as _wd

        out["watchdog"] = _wd.status()
    except Exception as exc:  # noqa: BLE001
        out["watchdog_error"] = str(exc)[:120]

    # 磁盘占用（走缓存，全盘 rglob 不做第二次）
    disk = {}
    try:
        import shutil as _sh
        total, used, free = _sh.disk_usage(projects_dir())
        disk = {"total_gb": round(total / 1024 ** 3, 1),
                "free_gb": round(free / 1024 ** 3, 1)}
        prev = (_HEALTH_CACHE.get("disk") or {})
        if prev and now - prev.get("ts", 0) < 120:
            disk["projects_mb"] = prev["mb"]
        else:
            size = sum(f.stat().st_size for f in projects_dir().rglob("*")
                       if f.is_file())
            disk["projects_mb"] = round(size / 1024 / 1024, 1)
            _HEALTH_CACHE["disk"] = {"ts": now, "mb": disk["projects_mb"]}
        disk["limit_mb"] = config.PROJECT_DISK_MAX_MB
        disk["over_limit"] = disk["projects_mb"] > config.PROJECT_DISK_MAX_MB
    except Exception:  # noqa: BLE001
        pass
    out["disk"] = disk

    _HEALTH_CACHE["ts"] = now
    _HEALTH_CACHE["data"] = out
    return out


@router.get("/api/plugins")
def plugins_list():
    """插件清单 + 接口规范校验。"""
    from ...plugins import interface, registry

    registry.load_all(force=True)
    snapshot = registry.registry_snapshot()
    checks = interface.check_all()

    kinds = {}
    for kind, names in snapshot.items():
        kinds[kind] = []
        for n in names:
            errs = checks.get(f"{kind}/{n}", [])
            kinds[kind].append({"name": n, "ok": not errs, "errors": errs})

    total = sum(len(v) for v in kinds.values())
    bad = sum(1 for v in kinds.values() for x in v if not x["ok"])
    return {"kinds": kinds, "total": total, "failed": bad,
            "summary": interface.report()}


@router.get("/api/capabilities")
def capabilities():
    """能力清单：3D / 电台等扩展接口是否就绪。"""
    from ...core import extensions as ext
    from ...plugins import registry

    registry.load_all(force=True)
    snap = registry.registry_snapshot()

    p3d = ext.probe_3d()
    pradio = ext.probe_radio()

    return {
        "3d": {
            "available": p3d["available"],
            "enabled": bool(p3d["blender_exe"]),
            "blender_exe": p3d["blender_exe"],
            "scenes": p3d["scenes"],
            "video_providers": snap.get("video", []),
            "note": p3d["note"],
        },
        "radio": {
            "available": pradio["available"],
            "enabled": True,
            "tts": pradio["tts"],
            "bgm": pradio["bgm"],
            "note": pradio["note"],
        },
    }


def _usage_mysql_status():
    """MySQL 汇总镜像状态（没开镜像就只回 enabled: False）。"""
    try:
        from ...core import usage_db
        return usage_db.mysql_health()
    except Exception:  # noqa: BLE001
        return {"enabled": False}
