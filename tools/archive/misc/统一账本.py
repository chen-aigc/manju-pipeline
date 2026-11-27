# -*- coding: utf-8 -*-
"""把「累计花费」统一到 usage.db，去掉 spend.json 的估算口径。

背景：
    系统里有两本账，口径不同，数字对不上：
        _spend.json   ¥26.85   ← 汇总账，含「未知成本的上限估算」
        usage.db      ¥14.12   ← 明细账，只记有明确金额的调用

    `_spend` 会给「查不到真实金额」的调用记一个估算上限（比如按市场价估），
    所以它的数字偏保守偏高。结果就是同一个系统里两个地方显示不同的「累计花费」，
    用户不知道该信哪个。

    决定：**估算没用**。查不到就是查不到，不编一个上限出来。
    统一以 usage.db 为准——它每条记录都能追溯到具体调用。

改法：
    /api/spend 的 daily 段改成从 usage.db 算，
    jobs 段保留（spend.json 的按任务明细还是有用的，它记的是任务维度的分摊）。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\src\manju\web\server.py")
t = P.read_text(encoding="utf-8")

OLD = '''@app.get("/api/spend")
def spend_overview(days: int = 7):
    """总览：今日、最近 N 天、所有任务的汇总。"""
    from ..core.spend import spend

    spend.load_budget_from_config()
    daily = spend.daily_summary(days=days)
    jobs = []'''

NEW = '''def _daily_from_usage(days: int = 7) -> dict:
    """从 usage.db 算「今日 / 最近 N 天 / 累计」。

    为什么不直接用 spend.json 的 daily：
        那是「汇总账 + 未知成本的上限估算」，比真实花费偏高。
        实测同一时刻两个来源差 ¥12.74（¥26.85 vs ¥14.12），
        用户看到两个不一样的「累计花费」会不知道该信哪个。
        查不到真实金额的调用就不计——不编一个上限出来。
    """
    from ..core import usage_db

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


@app.get("/api/spend")
def spend_overview(days: int = 7):
    """总览：今日、最近 N 天、所有任务的汇总。

    金额以 usage.db 为准（明细账，可追溯），
    任务分摊和预算告警仍用 spend.json（它记的是任务维度）。
    """
    from ..core.spend import spend

    spend.load_budget_from_config()
    daily = _daily_from_usage(days=days)
    budget = dict(spend.budget or {})
    # 让预算判断也用同一个数，否则「累计 ¥26」但预算按 ¥14 判，会自相矛盾
    budget["spent_yuan"] = daily.get("total", 0)
    jobs = []'''

if 'def _daily_from_usage' in t:
    print("  ⏭ 已经改过")
elif OLD in t:
    t = t.replace(OLD, NEW, 1)
    P.write_text(t, encoding="utf-8")
    print("  ✅ 已改 /api/spend 的 daily 数据源")
else:
    print("  ❌ 没匹配到")
    sys.exit(1)

# budget 变量要返回
t = P.read_text(encoding="utf-8")
OLD2 = '''    return {
        "daily": daily,
        "jobs": jobs[:50],
        "budget": spend.budget,
        "alerts": spend.check_alerts(),
    }'''
NEW2 = '''    return {
        "daily": daily,
        "jobs": jobs[:50],
        "budget": budget,
        "alerts": spend.check_alerts(),
    }'''
if OLD2 in t:
    t = t.replace(OLD2, NEW2, 1)
    P.write_text(t, encoding="utf-8")
    print("  ✅ 返回的 budget 用统一后的值")
else:
    print("  ⚠️ budget 返回没改")
