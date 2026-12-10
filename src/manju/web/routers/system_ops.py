# -*- coding: utf-8 -*-
"""系统运维路由：设置 / 备份 / 风格 / 限流 / 统计 / 日志 / 维护 / 导出（拆分自 misc.py，2026-12-06）。

这些接口「出事时才看」：改配置、翻日志、看限流、做备份。
共同点是都只读 config 或写配置文件，不碰项目数据。
"""
from fastapi import APIRouter, Body, HTTPException

from ... import config
import json
from pathlib import Path
from ..helpers import EDITABLE
from ..helpers import chapter_video as _chapter_video
from ..helpers import key_status as _key_status
from ..helpers import read_json as _read_json
from ..paths import proj_dir as _proj_dir
from ..paths import projects_dir
from ..state import manager

router = APIRouter()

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
                dirs.append(f"{hist.relative_to(projects_dir())} ({n} 个)")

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
    """写回 .env（保留未知行）。

    兼容两种请求体：
        {"SCENE3D_PROVIDER": "placeholder"}           ← 扁平
        {"values": {"SCENE3D_PROVIDER": "..."} }      ← 前端 Settings.vue 的包法
    早期只认扁平，但前端一直发 {"values": {...}}，导致「点保存没反应、written 为空」——
    2026-12-09 实测发现（改 3D 实现切不过去），这里两种都收。
    """
    body = payload or {}
    if isinstance(body.get("values"), dict):
        body = body["values"]

    env_path = Path(config.ROOT) / ".env"
    values = {k: str(v) for k, v in body.items() if k in EDITABLE}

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

@router.get("/api/audit-log")
def audit_log(limit: int = 100, q: str = "", user: str = "", method: str = "",
              minutes: int = 0, failed: int = 0):
    """操作审计查询。

    参数（都可组合）：
        limit    返回条数（默认 100）
        q        接口路径子串，如 /api/settings
        user     操作人子串，如 小王
        method   方法精确匹配：POST / PUT / PATCH / DELETE
        minutes  最近多少分钟（0 = 不限）
        failed   1 = 只看失败（status >= 400）
    """
    from ...core import audit as _audit

    return {
        "items": _audit.recent(limit=limit, path_filter=q, user=user,
                               method=method, minutes=minutes,
                               only_failed=bool(failed)),
        "summary": _audit.summary(1),
    }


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
