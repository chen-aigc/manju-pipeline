# -*- coding: utf-8 -*-
"""把「按任务/按镜头/按天」的统计统一到 usage.db（单一账本）。

改造前的双账本：
    usage_db  ← 逐条明细（job_id / shot / stage / cost_micro 都有）
    spend.json ← 同样的维度又记了一遍，还带「未知成本的上限估算」

    结果同一个系统里两个「累计花费」对不上（实测 ¥26.85 vs ¥14.12），
    展示层只好改成只读 usage.db，但写入端还在双写 —— 这就是这次要清掉的设计债。

改造后：
    · usage.db 是唯一数据源
    · spend.json 不再写入（文件留着不删，避免老数据突然消失）
    · spend 的查询方法改成从 usage.db 聚合
    · _spend() 只剩「检查预算告警」这一件事

分三步：
    1. usage_db 加 4 个聚合方法（带 job_id 索引，避免全表扫）
    2. spend.py 的查询方法改成调用它们
    3. orchestrator._spend 删掉写入调用
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

n = 0


def rep(path, old, new, label):
    global n
    p = Path(path)
    t = p.read_text(encoding="utf-8")
    if old not in t:
        print("  ❌ %s" % label)
        return False
    p.write_text(t.replace(old, new, 1), encoding="utf-8")
    n += 1
    print("  ✅ %s" % label)
    return True


# ============================================================
# 1. usage_db 加索引 + 聚合方法
# ============================================================
UDB = r"D:\deepseek文件区\manju\src\manju\core\usage_db.py"

# 1a. 索引（job_id 上查询频繁，没索引会全表扫）
rep(UDB,
    'CREATE INDEX IF NOT EXISTS idx_node ON calls(node);',
    'CREATE INDEX IF NOT EXISTS idx_node ON calls(node);\n'
    'CREATE INDEX IF NOT EXISTS idx_job ON calls(job_id);\n'
    'CREATE INDEX IF NOT EXISTS idx_stage ON calls(stage);',
    "usage_db 加 job_id / stage 索引")

# 1b. 聚合方法（插在 pending_reports 之前）
AGG = '''def summary_by_job(job_id: str) -> Dict[str, Any]:
    """某个任务按阶段汇总。返回 {total_yuan, breakdown{stage: yuan}, ...}。"""
    out: Dict[str, Any] = {"total_yuan": 0.0, "breakdown": {},
                           "shot_count": 0}
    if not job_id:
        return out
    try:
        with _LOCK:
            c = _conn()
            rows = c.execute(
                "SELECT stage, SUM(cost_micro) AS cost FROM calls "
                "WHERE job_id = ? GROUP BY stage", (job_id,)).fetchall()
            shots = c.execute(
                "SELECT COUNT(DISTINCT shot) AS n FROM calls "
                "WHERE job_id = ? AND shot IS NOT NULL", (job_id,)).fetchone()
    except Exception:  # noqa: BLE001
        return out

    total_micro = 0
    for r in rows:
        yuan = round((r["cost"] or 0) / 1e6, 4)
        if yuan:
            out["breakdown"][r["stage"] or "?"] = yuan
        total_micro += r["cost"] or 0
    out["total_yuan"] = round(total_micro / 1e6, 4)
    out["shot_count"] = int(shots["n"] or 0) if shots else 0
    return out


def summary_by_shot(job_id: str, shot: int) -> Dict[str, Any]:
    """某个任务里某一镜按阶段汇总。"""
    out: Dict[str, Any] = {"total_yuan": 0.0, "breakdown": {}}
    if not job_id or shot is None:
        return out
    try:
        with _LOCK:
            c = _conn()
            rows = c.execute(
                "SELECT stage, SUM(cost_micro) AS cost FROM calls "
                "WHERE job_id = ? AND shot = ? GROUP BY stage",
                (job_id, int(shot))).fetchall()
    except Exception:  # noqa: BLE001
        return out

    total_micro = 0
    for r in rows:
        yuan = round((r["cost"] or 0) / 1e6, 4)
        if yuan:
            out["breakdown"][r["stage"] or "?"] = yuan
        total_micro += r["cost"] or 0
    out["total_yuan"] = round(total_micro / 1e6, 4)
    return out


def shot_totals_for_job(job_id: str) -> Dict[str, float]:
    """某个任务下每镜的总花费（键是 shot_017 这种 id，值和 spend 的老格式对齐）。"""
    out: Dict[str, float] = {}
    if not job_id:
        return out
    try:
        with _LOCK:
            c = _conn()
            rows = c.execute(
                "SELECT shot, SUM(cost_micro) AS cost FROM calls "
                "WHERE job_id = ? AND shot IS NOT NULL GROUP BY shot",
                (job_id,)).fetchall()
    except Exception:  # noqa: BLE001
        return out
    for r in rows:
        if r["shot"] is None:
            continue
        out["shot_%03d" % int(r["shot"])] = round((r["cost"] or 0) / 1e6, 4)
    return out


def distinct_jobs(limit: int = 200) -> List[str]:
    """有过花费记录的任务 id（按最近活跃排序）。"""
    try:
        with _LOCK:
            c = _conn()
            rows = c.execute(
                "SELECT job_id, MAX(ts) AS last FROM calls "
                "WHERE job_id != '' GROUP BY job_id "
                "ORDER BY last DESC LIMIT ?", (limit,)).fetchall()
        return [r["job_id"] for r in rows]
    except Exception:  # noqa: BLE001
        return []


def summary_by_day(days: int = 7) -> Dict[str, Any]:
    """最近 N 天每天的花费。"""
    out: Dict[str, Any] = {"today": 0.0, "days": [], "total": 0.0}
    try:
        with _LOCK:
            c = _conn()
            rows = c.execute(
                "SELECT substr(ts,1,10) AS day, SUM(cost_micro) AS cost "
                "FROM calls GROUP BY substr(ts,1,10) "
                "ORDER BY day DESC LIMIT ?", (max(1, days),)).fetchall()
    except Exception:  # noqa: BLE001
        return out

    today_str = time.strftime("%Y-%m-%d")
    total = 0.0
    for r in rows:
        amt = round((r["cost"] or 0) / 1e6, 4)
        out["days"].append({"date": r["day"], "amount": amt})
        total += amt
        if r["day"] == today_str:
            out["today"] = amt
    out["total"] = round(total, 4)
    return out


def pending_reports() -> int:'''

rep(UDB, "def pending_reports() -> int:", AGG,
    "usage_db 加 5 个聚合方法")

print()
print("共改 %d 处" % n)

import py_compile
try:
    py_compile.compile(UDB, doraise=True)
    print("  ✅ usage_db 编译通过")
except Exception as exc:  # noqa: BLE001
    print("  ❌ 编译失败:", exc)
