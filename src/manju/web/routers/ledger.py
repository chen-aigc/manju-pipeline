# -*- coding: utf-8 -*-
"""账本与告警路由：成本查询 / 用量聚合 / 多机上报 / 告警。

从 server.py 搬来（第 4 步）。这一组的特点：
    · 主要读 SQLite 用量库（core/usage_db.py）与成本模块（core/cost.py）
    · 唯一的写接口是 /api/usage/report（多机上报，靠 SPEND_REPORT_KEY 鉴权）
    · 告警配置落在内存里，所以状态局部在本模块

为什么不改逻辑：
    账本已经有两套测试盯着（test_usage_db 15 个 / test_cost 11 个），
    这里的搬运只改 HTTP 层归属，不动记账逻辑。
"""
import time
from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import JSONResponse

from ... import config
from ..paths import projects_dir
from ..state import manager

def _daily_from_usage(days: int = 7) -> dict:
    """从 usage.db 算「今日 / 最近 N 天 / 累计」。

    为什么不直接用 spend.json 的 daily：
        那是「汇总账 + 未知成本的上限估算」，比真实花费偏高。
        实测同一时刻两个来源差 ¥12.74（¥26.85 vs ¥14.12），
        用户看到两个不一样的「累计花费」会不知道该信哪个。
        查不到真实金额的调用就不计——不编一个上限出来。
    """
    from ...core import usage_db

    try:
        with usage_db._LOCK:
            c = usage_db._conn()
            rows = c.execute(
                "SELECT substr(ts,1,10) AS day, COUNT(*) AS n, "
                "SUM(cost_micro) AS cost FROM calls "
                "GROUP BY substr(ts,1,10) ORDER BY day DESC LIMIT ?",
                (max(1, min(365, int(days))),)).fetchall()
            tot = c.execute(
                "SELECT COUNT(*) AS n, SUM(cost_micro) AS cost "
                "FROM calls").fetchone()
    except Exception:  # noqa: BLE001
        return {"today": 0.0, "days": [], "total": 0.0}

    import time as _t
    today_str = _t.strftime("%Y-%m-%d")
    out_days = []
    today = 0.0
    for r in rows:
        amt = round((r["cost"] or 0) / 1e6, 4)
        out_days.append({"date": r["day"], "amount": amt,
                         "calls": r["n"] or 0})
        if r["day"] == today_str:
            today = amt

    return {
        "today": today,
        "days": out_days,
        "total": round((tot["cost"] or 0) / 1e6, 4),
        "calls": tot["n"] or 0,
    }

router = APIRouter()

@router.get("/api/spend/{job_id}")
def spend_job(job_id):
    """单任务成本明细（含每镜）。"""
    from ...core.spend import spend

    return spend.job_summary(job_id)

@router.get("/api/spend/{job_id}/{shot_id}")
def spend_shot(job_id, shot_id):
    """单镜头成本明细。"""
    from ...core.spend import spend

    return spend.shot_summary(job_id, shot_id)

@router.post("/api/usage/report")
def usage_report(request: Request, payload: dict = Body(...)):
    """接收其他机器上报的成本记录。

    设计要点：
        · 这是唯一允许外部机器调用的写接口，必须校验密钥
        · 去重靠 (node, remote_id)，网络抖动重发不会把账记两遍
        · 支持批量（一次最多 200 条）

    payload:
        {"records": [{node, remote_id, ts, stage, provider, cost_micro, ...}]}
    """
    from ...core import usage_db

    # 这个接口在鉴权白名单里（子机器没有登录态），唯一的门就是这把 key。
    # 所以「没配 key」不能理解成「不校验」——那等于任何人不带凭证
    # 就能往总账里写假记录，预算告警和日限额会全部失真。
    want_key = (getattr(config, "SPEND_REPORT_KEY", "") or "").strip()
    if not want_key:
        raise HTTPException(
            403, "本机没配 SPEND_REPORT_KEY，拒绝接收外部上报。"
                 "要接收多机成本，请在 .env 里设置 SPEND_REPORT_KEY，"
                 "并在子机器上配同样的值。")
    got = (request.headers.get("X-Report-Key") or "").strip()
    if got != want_key:
        raise HTTPException(401, "上报密钥不对")

    records = payload.get("records") or []
    if not isinstance(records, list):
        raise HTTPException(400, "records 必须是数组")
    if len(records) > 200:
        raise HTTPException(400, "一次最多 200 条")

    result = usage_db.report_remote(records)
    if not result.get("ok"):
        raise HTTPException(500, result.get("error") or "写入失败")
    return {
        "ok": True,
        "inserted": result.get("inserted", 0),
        "skipped": result.get("skipped", 0),
        # 被清洗掉的字段数：字段太长被截断、金额是负数被归零等。
        # 正常上报应该是 0，持续大于 0 说明对面发的东西有问题。
        "sanitized": result.get("sanitized", 0),
    }

@router.get("/api/usage/report/status")
def usage_report_status():
    """上报状态：本机是否在上报、队列里还有多少没发出去。"""
    from ...core import usage_db

    return {
        "enabled": usage_db.report_enabled(),
        "url": usage_db.report_url(),
        "node": usage_db.node_name(),
        "pending": usage_db.pending_reports(),
        "has_key": bool((getattr(config, "SPEND_REPORT_KEY", "") or "").strip()),
    }

@router.get("/api/usage/export.xlsx")
def export_usage_xlsx(limit: int = 5000):
    """把用量明细导出成 Excel（三张表：明细 / 按集 / 按平台）。

    为什么要这个接口：
        多台机器各自跑任务时，成本记在各自的 usage.db 里，合不起来。
        上中心数据库或者做实时上报都要改数据层，成本远高于收益。
        最轻的办法是「各自导出一份 xlsx，人工合并」——xlsx 谁都会看，
        也能直接用数据透视表算总数。

        导出的表结构和 report.xlsx 一致（都是 ExcelLog 出的），
        所以两份文件可以直接粘贴到一张表里。

    单位：usage.db 里存的是微元（1 元 = 1e6），
          ExcelLog 要的是丝（1 元 = 1e4），所以除以 100。
          实测对得上：200000 微元 → 0.20 元、4020000 → 4.02 元。
    """
    from fastapi.responses import FileResponse
    from ...core import usage_db
    from ...plugins.log.excel import ExcelLog

    rows = usage_db.query(limit=max(1, min(5000, int(limit))))

    log = ExcelLog({})
    for r in rows:
        micro = int(r.get("cost_micro") or 0)
        log.log({
            "ts": r.get("ts", ""),
            "chapter": r.get("chapter", ""),
            "stage": r.get("stage", ""),
            "shot": r.get("shot", ""),
            "provider": r.get("provider", ""),
            # model 塞进「动作」列，比留空有用
            "action": r.get("model", "") or "",
            "attempt": "",
            "status": r.get("status", ""),
            "elapsed": r.get("elapsed", 0) or 0,
            "cost_si": micro // 100,          # 微元 → 丝
            "detail": r.get("error", "") or "",
        })

    out = projects_dir() / "_usage_export.xlsx"
    try:
        log.emit(out)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, f"导出失败：{exc}")

    stamp = time.strftime("%Y%m%d_%H%M")
    return FileResponse(
        str(out),
        media_type="application/vnd.openxmlformats-officedocument"
                   ".spreadsheetml.sheet",
        filename=f"用量明细_{stamp}.xlsx")

@router.get("/api/spend")
def spend_overview(days: int = 7):
    """总览：今日、最近 N 天、所有任务的汇总。

    金额以 usage.db 为准（明细账，可追溯），
    任务分摊和预算告警仍用 spend.json（它记的是任务维度）。
    """
    from ...core.spend import spend

    spend.load_budget_from_config()
    daily = _daily_from_usage(days=days)
    budget = dict(spend.budget or {})
    # 让预算判断也用同一个数，否则「累计 ¥26」但预算按 ¥14 判，会自相矛盾
    budget["spent_yuan"] = daily.get("total", 0)
    jobs = []
    for jid in spend.all_jobs():
        j = spend.job_summary(jid)
        jobs.append({
            "job_id": jid,
            "total": j["total"],
            "shot_count": j["shot_count"],
            "avg_per_shot": j["avg_per_shot"],
            "breakdown": j["breakdown"],
        })
    jobs.sort(key=lambda x: x["total"], reverse=True)
    return {
        "daily": daily,
        "jobs": jobs[:50],
        "budget": budget,
        "alerts": spend.check_alerts(),
    }

@router.get("/api/alerts")
def alerts_all():
    """所有当前告警（成本 + 显存 + 历史）。"""
    from ...core.gpu import gpu_monitor
    from ...core.spend import spend
    from ...core.alerting import alerts

    alerts.load_from_config()
    spend.load_budget_from_config()

    # 1. 预算检查（自动产生告警）
    vram = (gpu_monitor.snapshot().get("summary") or {}).get("mem_used_mb", 0)
    budget_alerts = spend.check_alerts(vram_mb=vram)
    for a in budget_alerts:
        alerts.emit(a["kind"], "auto", a["level"], a["msg"],
                    value=a.get("value"), limit=a.get("limit"))

    # 2. 返回历史 + 统计
    return {
        "count": alerts.stats()["unacked"],
        "alerts": alerts.list(limit=100, only_unacked=True),
        "history": alerts.list(limit=200),
        "stats": alerts.stats(),
        "budget": spend.budget,
        "vram_mb": round(vram, 1),
        "config": alerts.config_summary(),
    }

@router.post("/api/alerts/ack")
def alerts_ack(payload: dict = Body(default={})):
    """确认告警（单条或全部）。"""
    from ...core.alerting import alerts

    if payload.get("all"):
        ok, msg = alerts.ack_all()
    else:
        aid = payload.get("id") or ""
        ok, msg = alerts.ack(aid)
    if not ok:
        raise HTTPException(400, msg)
    return {"ok": True, "msg": msg}

@router.post("/api/alerts/mute")
def alerts_mute(payload: dict = Body(...)):
    """静音某类告警。"""
    from ...core.alerting import alerts

    kind = payload.get("kind") or ""
    secs = int(payload.get("seconds") or 3600)
    if payload.get("unmute"):
        ok, msg = alerts.unmute(kind)
    else:
        if not kind:
            raise HTTPException(400, "缺少 kind")
        ok, msg = alerts.mute(kind, secs)
    return {"ok": ok, "msg": msg, "config": alerts.config_summary()}

@router.post("/api/alerts/config")
def alerts_config(payload: dict = Body(default={})):
    """改告警配置（级别/通道/冷却）。"""
    from ...core.alerting import alerts

    alerts.configure(
        min_level=payload.get("min_level"),
        feishu=payload.get("feishu"),
        webhook_url=payload.get("webhook_url"),
        cooldown=payload.get("cooldown"),
    )
    return {"ok": True, "config": alerts.config_summary()}

@router.post("/api/alerts/test")
def alerts_test(payload: dict = Body(default={})):
    """发一条测试告警。"""
    from ...core.alerting import alerts

    alerts.load_from_config()
    alerts.reset_cooldowns()
    r = alerts.emit(
        payload.get("kind") or "test",
        "manual_test",
        payload.get("level") or "warn",
        payload.get("message") or "【测试】这是一条测试告警",
        source="manual")
    return {"ok": True, "result": r}

@router.delete("/api/alerts")
def alerts_clear(confirm_token: str = ""):
    """清空告警历史（需要确认 token）。"""
    from ...core.alerting import alerts
    from ...core.danger import danger

    ok, info = danger.consume(confirm_token, {})
    if not ok:
        raise HTTPException(403, f"需要确认：{info}")

    n = alerts.stats().get("total", 0)
    ok, msg = alerts.clear()
    danger.notify("alerts.clear", {}, {"msg": f"清空 {n} 条"})
    danger.log("alerts.clear", {}, {"msg": f"清空 {n} 条"})
    return {"ok": ok, "msg": msg}

@router.post("/api/alerts/budget")
def set_budget(payload: dict = Body(...)):
    """修改告警阈值。"""
    from ...core.spend import spend

    spend.set_budget(
        per_shot=payload.get("per_shot") or 0,
        per_job=payload.get("per_job") or 0,
        daily=payload.get("daily") or 0,
        vram_mb=payload.get("vram_mb") or 0,
    )
    return {"ok": True, "budget": spend.budget}

@router.get("/api/usage")
def get_usage(project: str = "", chapter: int = 0,
              stage: str = "", provider: str = "",
              since: str = "", until: str = "",
              limit: int = 200):
    """用量明细 + 汇总。"""
    from ...core import usage_db

    ch = int(chapter) if chapter else None
    rows = usage_db.query(project=project, chapter=ch, stage=stage,
                          provider=provider, since=since, until=until,
                          limit=max(1, min(2000, int(limit or 200))))
    st = usage_db.stats(project=project, chapter=ch,
                        since=since, until=until)
    return {
        "rows": rows,
        "stats": st,
        "health": usage_db.health(),
    }

@router.get("/api/usage/summary")
def get_usage_summary(project: str = "", chapter: int = 0,
                      since: str = "", until: str = ""):
    """只要汇总（页面顶部卡片用）。"""
    from ...core import usage_db
    ch = int(chapter) if chapter else None
    return usage_db.stats(project=project, chapter=ch,
                          since=since, until=until)
