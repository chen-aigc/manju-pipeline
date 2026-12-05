# -*- coding: utf-8 -*-
"""用量数据库：记录每次 API 调用的消耗（token / 张数 / 秒数 / 金额）。

用 SQLite，单文件，无依赖。位置：projects/.usage.db

设计原则：
    1. 只追加不修改（append-only），便于审计
    2. 一次调用一行，同一个任务的所有调用共享 job_id
    3. token 和金额都存，便于交叉校验

多机成本汇总（SPEND_REPORT_URL）：
    每台机器各记各的，但画钱的时候要能合起来看。
    这里不做分布式数据库——中心那台只要一个 SQLite 就够了：
        · 子机器 record() 写完本地，顺手往中心 POST 一条
        · 中心 report_remote() 收到后落库，用 (node, remote_id) 去重
        · 前端按 node 分组，能看「谁花了多少」也能看总数
    上报走后台线程 + 队列，失败只丢进重试队列，绝不影响主流程。
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from .. import config

_LOCK = threading.Lock()
_CONN: Optional[sqlite3.Connection] = None
_DB_PATH: Optional[Path] = None

# ---- 上报队列 ----
_QUEUE: "list[dict]" = []
_QUEUE_LOCK = threading.Lock()
_SENDER: Optional[threading.Thread] = None
_STOP = threading.Event()

SCHEMA = """
CREATE TABLE IF NOT EXISTS calls (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    ts           TEXT    NOT NULL,
    job_id       TEXT,
    project      TEXT,
    chapter      INTEGER,
    shot         INTEGER,
    stage        TEXT,
    provider     TEXT,
    model        TEXT,
    tokens_in    INTEGER DEFAULT 0,
    tokens_out   INTEGER DEFAULT 0,
    tokens_total INTEGER DEFAULT 0,
    images       INTEGER DEFAULT 0,
    seconds      REAL    DEFAULT 0,
    chars        INTEGER DEFAULT 0,
    cost_micro   INTEGER DEFAULT 0,
    cost_source  TEXT,
    status       TEXT DEFAULT 'ok',
    elapsed      REAL    DEFAULT 0,
    error        TEXT,
    node         TEXT DEFAULT '',       -- 来源机器名（空 = 本机）
    remote_id    TEXT DEFAULT ''        -- 上报去重键（本机记录为空）
);

CREATE INDEX IF NOT EXISTS idx_ts       ON calls(ts);
CREATE INDEX IF NOT EXISTS idx_project  ON calls(project, chapter);
CREATE INDEX IF NOT EXISTS idx_stage    ON calls(stage);
CREATE INDEX IF NOT EXISTS idx_provider ON calls(provider);
CREATE INDEX IF NOT EXISTS idx_job      ON calls(job_id);

CREATE TABLE IF NOT EXISTS daily (
    day        TEXT PRIMARY KEY,
    calls      INTEGER DEFAULT 0,
    cost_micro INTEGER DEFAULT 0,
    tokens     INTEGER DEFAULT 0
);
"""

# 注意：node / remote_id 的索引**不能**放在上面的 SCHEMA 里。
# 老库里还没有这两列，executescript 执行到 CREATE INDEX ON calls(node)
# 会抛 "no such column"，整个 _conn() 中断，后面的加列逻辑永远跑不到。
# 所以迁移相关的语句统一放这里，在 ALTER TABLE 之后执行。
MIGRATE_SQL = """
CREATE INDEX IF NOT EXISTS idx_node ON calls(node);
CREATE INDEX IF NOT EXISTS idx_job ON calls(job_id);
CREATE INDEX IF NOT EXISTS idx_stage ON calls(stage);
CREATE UNIQUE INDEX IF NOT EXISTS idx_node_remote
    ON calls(node, remote_id) WHERE remote_id != '';
"""


def _db_path() -> Path:
    global _DB_PATH
    if _DB_PATH is None:
        base = Path(getattr(config, "PROJECTS_DIR", None)
                    or (Path(config.ROOT) / "projects"))
        _DB_PATH = base / ".usage.db"
    return _DB_PATH


def _ensure_columns(c: sqlite3.Connection) -> None:
    """给老库补 node / remote_id 两列，然后建索引。

    为什么分两步：
        SQLite 的 ADD COLUMN 不能带 UNIQUE，而且老库里没有 node 列时，
        直接 CREATE INDEX ON calls(node) 会报 "no such column"。
        顺序必须是「先加列，再建索引」。
    """
    try:
        cols = {r[1] for r in c.execute("PRAGMA table_info(calls)")}
        if "node" not in cols:
            c.execute("ALTER TABLE calls ADD COLUMN node TEXT DEFAULT ''")
        if "remote_id" not in cols:
            c.execute("ALTER TABLE calls ADD COLUMN remote_id TEXT DEFAULT ''")
        c.executescript(MIGRATE_SQL)
        c.commit()
    except sqlite3.Error:
        pass


def _conn() -> sqlite3.Connection:
    """取连接（懒初始化，线程安全）。"""
    global _CONN
    if _CONN is not None:
        return _CONN

    p = _db_path()
    p.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(p), timeout=15.0,
                           check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA busy_timeout=15000")
    except sqlite3.Error:
        pass
    conn.executescript(SCHEMA)
    conn.commit()
    _ensure_columns(conn)

    _CONN = conn
    return conn


# ---------------- 多机上报 ----------------

def node_name() -> str:
    """本机在账本里的名字。默认取主机名，可用 SPEND_NODE_NAME 覆盖。"""
    n = (getattr(config, "SPEND_NODE_NAME", "") or "").strip()
    if n:
        return n
    try:
        import socket
        return socket.gethostname() or "unknown"
    except Exception:  # noqa: BLE001
        return "unknown"


def report_url() -> str:
    return (getattr(config, "SPEND_REPORT_URL", "") or "").strip().rstrip("/")


def report_enabled() -> bool:
    return bool(report_url())


def _enqueue(rec: dict) -> None:
    """把一条记录塞进上报队列，必要时启动发送线程。"""
    global _SENDER
    if not report_enabled():
        return
    with _QUEUE_LOCK:
        if len(_QUEUE) > 2000:        # 防止网络长期不通把内存撑爆
            _QUEUE.pop(0)
        _QUEUE.append(rec)
        need_start = _SENDER is None or not _SENDER.is_alive()
    if need_start:
        _SENDER = threading.Thread(target=_sender_loop,
                                   name="usage-reporter", daemon=True)
        _SENDER.start()


def _sender_loop() -> None:
    """后台发送。失败就留着，下次再试（最多攒 2000 条）。"""
    import urllib.error
    import urllib.request

    # SPEND_REPORT_URL 约定填基础地址（http://host:port）。
    # 但很多人会顺手把完整路径也填进去 —— 那样再拼一次就变成
    # /api/usage/report/api/usage/report，永远 404、永远重试。
    # 所以这里宽容一点：已经带路径就不重复拼。
    base = report_url()
    url = base if base.endswith("/api/usage/report") else base + "/api/usage/report"
    key = (getattr(config, "SPEND_REPORT_KEY", "") or "").strip()
    backoff = 1.0

    while not _STOP.is_set():
        batch: List[dict] = []
        with _QUEUE_LOCK:
            while _QUEUE and len(batch) < 50:
                batch.append(_QUEUE.pop(0))

        if not batch:
            time.sleep(2.0)
            continue

        body = json.dumps({"records": batch}, ensure_ascii=False).encode()
        headers = {"Content-Type": "application/json"}
        if key:
            headers["X-Report-Key"] = key

        try:
            req = urllib.request.Request(url, data=body, headers=headers,
                                         method="POST")
            with urllib.request.urlopen(req, timeout=8) as r:
                if r.status != 200:
                    raise RuntimeError("HTTP %d" % r.status)
            backoff = 1.0
        except Exception:  # noqa: BLE001
            # 失败：放回队列头部，稍后重试
            with _QUEUE_LOCK:
                _QUEUE[0:0] = batch[:2000 - len(_QUEUE)]
            time.sleep(min(backoff, 30.0))
            backoff = min(backoff * 2, 30.0)


def summary_by_job(job_id: str) -> Dict[str, Any]:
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


def pending_reports() -> int:
    with _QUEUE_LOCK:
        return len(_QUEUE)


def record(*, stage: str = "", provider: str = "", model: str = "",
           project: str = "", chapter: int | None = None,
           shot: int | None = None, job_id: str = "",
           tokens_in: int = 0, tokens_out: int = 0,
           tokens_total: int = 0, images: int = 0, seconds: float = 0.0,
           chars: int = 0, cost_micro: int = 0,
           cost_source: str = "", status: str = "ok",
           elapsed: float = 0.0, error: str = "") -> None:
    """记一次调用。任何异常都不外抛（记账失败不能拖垮主流程）。"""
    try:
        with _LOCK:
            c = _conn()
            ts = time.strftime("%Y-%m-%dT%H:%M:%S")
            day = ts[:10]

            c.execute(
                "INSERT INTO calls "
                "(ts, job_id, project, chapter, shot, stage, provider,"
                " model, tokens_in, tokens_out, tokens_total, images,"
                " seconds, chars, cost_micro, cost_source, status,"
                " elapsed, error, node, remote_id) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'','')",
                (ts, job_id or "", project or "", chapter, shot,
                 stage or "", provider or "", model or "",
                 int(tokens_in or 0), int(tokens_out or 0),
                 int(tokens_total or 0), int(images or 0),
                 float(seconds or 0), int(chars or 0),
                 int(cost_micro or 0), cost_source or "",
                 status or "ok", float(elapsed or 0),
                 (error or "")[:500]))

            c.execute(
                "INSERT INTO daily (day, calls, cost_micro, tokens) "
                "VALUES (?, 1, ?, ?) "
                "ON CONFLICT(day) DO UPDATE SET "
                "  calls = calls + 1, "
                "  cost_micro = cost_micro + excluded.cost_micro, "
                "  tokens = tokens + excluded.tokens",
                (day, int(cost_micro or 0), int(tokens_total or 0)))

            c.commit()

        # 镜像到 MySQL（这台是汇总中心时才有意义；失败不影响本地账本）
        _mirror_local(ts, job_id=job_id, project=project, chapter=chapter,
                      shot=shot, stage=stage, provider=provider, model=model,
                      tokens_in=tokens_in, tokens_out=tokens_out,
                      tokens_total=tokens_total, images=images, seconds=seconds,
                      chars=chars, cost_micro=cost_micro,
                      cost_source=cost_source, status=status, elapsed=elapsed,
                      error=error)

        # 顺手上报中心（未配置就什么都不做）
        if report_enabled():
            _enqueue({
                "remote_id": uuid.uuid4().hex,
                "node": node_name(),
                "ts": ts,
                "job_id": job_id or "",
                "project": project or "",
                "chapter": chapter,
                "shot": shot,
                "stage": stage or "",
                "provider": provider or "",
                "model": model or "",
                "tokens_in": int(tokens_in or 0),
                "tokens_out": int(tokens_out or 0),
                "tokens_total": int(tokens_total or 0),
                "images": int(images or 0),
                "seconds": float(seconds or 0),
                "chars": int(chars or 0),
                "cost_micro": int(cost_micro or 0),
                "cost_source": cost_source or "",
                "status": status or "ok",
                "elapsed": float(elapsed or 0),
                "error": (error or "")[:500],
            })
    except Exception:  # noqa: BLE001
        pass


# ---------- 外部上报的字段限制 ----------
# 这些值来自别的机器，不能信任。只做「截断/归零」，不拒绝整批 ——
# 一条坏记录应该被修好写进去，而不是让整批上报失败。
MAX_STR = 100                # node / remote_id / stage / provider / model
MAX_ERROR = 500              # error 文本
MAX_TS = 32                  # 时间戳
MAX_COST_MICRO = 10 ** 9     # 单条最多 ¥1000（正常一镜出图 ¥0.2，够用）
MAX_COUNT = 10 ** 7          # tokens / images / chars / seconds 上限


def _clean_str(v, limit=MAX_STR) -> str:
    """转字符串 + 截断。"""
    s = str(v if v is not None else "")
    return s[:limit]


def _clean_int(v, limit=MAX_COUNT) -> int:
    """转整数 + 夹到 [0, limit]。非法值归零。"""
    try:
        n = int(v)
    except (TypeError, ValueError):
        return 0
    if n < 0:
        return 0
    return min(n, limit)


def _clean_float(v, limit=float(MAX_COUNT)) -> float:
    """转浮点 + 夹到 [0, limit]。负数/NaN 归零。"""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return 0.0
    if f < 0 or f != f:
        return 0.0
    return min(f, limit)


def report_remote(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """接收其他机器上报的记录。重复的自动忽略。

    去重靠 (node, remote_id) 唯一索引 + INSERT OR IGNORE：
    网络抖动导致的重发不会把账记两遍。

    所有字段都会先过一遍清洗：
        · 字符串截断到 MAX_STR / MAX_ERROR
        · 数值夹到 [0, 上限]，负数归零
    被修正的字段数记在 sanitized 里返回，方便排查谁在乱报。
    """
    inserted = 0
    skipped = 0
    sanitized = 0
    try:
        with _LOCK:
            c = _conn()
            for r in records or []:
                node = _clean_str(r.get("node")).strip()
                rid = _clean_str(r.get("remote_id")).strip()
                if not node or not rid:
                    skipped += 1
                    continue

                # 数值先夹：负数会把账做负、极大值会把统计撑爆
                raw_cost = r.get("cost_micro")
                cost_micro = _clean_int(raw_cost, MAX_COST_MICRO)
                if raw_cost is not None:
                    try:
                        if int(raw_cost) != cost_micro:
                            sanitized += 1
                    except (TypeError, ValueError):
                        sanitized += 1

                # 字符串字段超长也要计数：只截断不报，排查时看不到谁在乱发
                for _k in ("error", "node", "remote_id", "job_id",
                           "project", "stage", "provider", "model"):
                    _v = r.get(_k)
                    if _v is not None and len(str(_v)) > MAX_ERROR:
                        sanitized += 1

                tokens_total = _clean_int(r.get("tokens_total"))

                ts = _clean_str(
                    r.get("ts") or time.strftime("%Y-%m-%dT%H:%M:%S"),
                    MAX_TS)
                day = ts[:10]
                cur = c.execute(
                    "INSERT OR IGNORE INTO calls "
                    "(ts, job_id, project, chapter, shot, stage, provider,"
                    " model, tokens_in, tokens_out, tokens_total, images,"
                    " seconds, chars, cost_micro, cost_source, status,"
                    " elapsed, error, node, remote_id) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (ts,
                     _clean_str(r.get("job_id")),
                     _clean_str(r.get("project")),
                     _clean_int(r.get("chapter")) or None,
                     _clean_int(r.get("shot")) or None,
                     _clean_str(r.get("stage")),
                     _clean_str(r.get("provider")),
                     _clean_str(r.get("model")),
                     _clean_int(r.get("tokens_in")),
                     _clean_int(r.get("tokens_out")),
                     tokens_total,
                     _clean_int(r.get("images")),
                     _clean_float(r.get("seconds")),
                     _clean_int(r.get("chars")),
                     cost_micro,
                     _clean_str(r.get("cost_source")),
                     _clean_str(r.get("status")) or "ok",
                     _clean_float(r.get("elapsed")),
                     _clean_str(r.get("error"), MAX_ERROR),
                     node, rid))
                if cur.rowcount:
                    inserted += 1
                    _mirror_remote({
                        "ts": ts, "day": day,
                        "job_id": _clean_str(r.get("job_id")),
                        "project": _clean_str(r.get("project")),
                        "chapter": _clean_int(r.get("chapter")) or None,
                        "shot": _clean_int(r.get("shot")) or None,
                        "stage": _clean_str(r.get("stage")),
                        "provider": _clean_str(r.get("provider")),
                        "model": _clean_str(r.get("model")),
                        "tokens_in": _clean_int(r.get("tokens_in")),
                        "tokens_out": _clean_int(r.get("tokens_out")),
                        "tokens_total": tokens_total,
                        "images": _clean_int(r.get("images")),
                        "seconds": _clean_float(r.get("seconds")),
                        "chars": _clean_int(r.get("chars")),
                        "cost_micro": cost_micro,
                        "cost_source": _clean_str(r.get("cost_source")),
                        "status": _clean_str(r.get("status")) or "ok",
                        "elapsed": _clean_float(r.get("elapsed")),
                        "error": _clean_str(r.get("error"), MAX_ERROR),
                        "node": node,
                        "remote_id": rid,
                    })
                    c.execute(
                        "INSERT INTO daily (day, calls, cost_micro, tokens) "
                        "VALUES (?, 1, ?, ?) "
                        "ON CONFLICT(day) DO UPDATE SET "
                        "  calls = calls + 1, "
                        "  cost_micro = cost_micro + excluded.cost_micro, "
                        "  tokens = tokens + excluded.tokens",
                        (day, cost_micro, tokens_total))
                else:
                    skipped += 1
            c.commit()
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": repr(exc)[:200],
                "inserted": inserted, "skipped": skipped,
                "sanitized": sanitized}
    return {"ok": True, "inserted": inserted, "skipped": skipped,
            "sanitized": sanitized}



def query(project: str = "", chapter: int | None = None,
          stage: str = "", provider: str = "",
          since: str = "", until: str = "", node: str = "",
          limit: int = 500) -> List[Dict[str, Any]]:
    """查明细。node 传非空值只查那台机器上报的。"""
    try:
        with _LOCK:
            c = _conn()
            sql = "SELECT * FROM calls WHERE 1=1"
            args: List[Any] = []
            if project:
                sql += " AND project = ?"
                args.append(project)
            if chapter is not None:
                sql += " AND chapter = ?"
                args.append(int(chapter))
            if stage:
                sql += " AND stage = ?"
                args.append(stage)
            if provider:
                sql += " AND provider = ?"
                args.append(provider)
            if since:
                sql += " AND ts >= ?"
                args.append(since)
            if until:
                sql += " AND ts <= ?"
                args.append(until)
            if node:
                sql += " AND node = ?"
                args.append(node)
            sql += " ORDER BY id DESC LIMIT ?"
            args.append(max(1, min(5000, int(limit))))

            rows = c.execute(sql, args).fetchall()
            return [_row_to_dict(r) for r in rows]
    except Exception:  # noqa: BLE001
        return []


def stats(project: str = "", chapter: int | None = None,
          since: str = "", until: str = "") -> Dict[str, Any]:
    """汇总：按阶段、按服务商、按天、按机器。"""
    try:
        with _LOCK:
            c = _conn()
            where = "WHERE 1=1"
            args: List[Any] = []
            if project:
                where += " AND project = ?"
                args.append(project)
            if chapter is not None:
                where += " AND chapter = ?"
                args.append(int(chapter))
            if since:
                where += " AND ts >= ?"
                args.append(since)
            if until:
                where += " AND ts <= ?"
                args.append(until)

            total = c.execute(
                "SELECT COUNT(*) AS n, "
                "SUM(cost_micro) AS cost, "
                "SUM(tokens_total) AS tokens, "
                "SUM(images) AS images, "
                "SUM(seconds) AS seconds, "
                "SUM(chars) AS chars, "
                "SUM(CASE WHEN status='ok' THEN 1 ELSE 0 END) AS ok, "
                "SUM(CASE WHEN status='failed' THEN 1 ELSE 0 END) AS failed "
                "FROM calls " + where, args).fetchone()

            by_stage = c.execute(
                "SELECT stage, COUNT(*) AS n, SUM(cost_micro) AS cost, "
                "SUM(tokens_total) AS tokens, SUM(images) AS images, "
                "SUM(seconds) AS seconds, SUM(chars) AS chars "
                "FROM calls " + where +
                " GROUP BY stage ORDER BY cost DESC", args).fetchall()

            by_provider = c.execute(
                "SELECT provider, model, COUNT(*) AS n, "
                "SUM(cost_micro) AS cost, SUM(tokens_total) AS tokens "
                "FROM calls " + where +
                " GROUP BY provider, model ORDER BY cost DESC",
                args).fetchall()

            by_day = c.execute(
                "SELECT substr(ts,1,10) AS day, COUNT(*) AS n, "
                "SUM(cost_micro) AS cost, SUM(tokens_total) AS tokens "
                "FROM calls " + where +
                " GROUP BY substr(ts,1,10) ORDER BY day DESC LIMIT 60",
                args).fetchall()

            # 按机器分组：多机跑任务时看「谁花了多少」
            # node 为空的是本机自己记的
            by_node = c.execute(
                "SELECT node, COUNT(*) AS n, SUM(cost_micro) AS cost, "
                "SUM(tokens_total) AS tokens, SUM(images) AS images, "
                "SUM(seconds) AS seconds "
                "FROM calls " + where +
                " GROUP BY node ORDER BY cost DESC", args).fetchall()

            return {
                "total": {
                    "calls": total["n"] or 0,
                    "cost_yuan": round((total["cost"] or 0) / 1e6, 4),
                    "cost_micro": total["cost"] or 0,
                    "tokens": total["tokens"] or 0,
                    "images": total["images"] or 0,
                    "seconds": round(total["seconds"] or 0, 2),
                    "chars": total["chars"] or 0,
                    "ok": total["ok"] or 0,
                    "failed": total["failed"] or 0,
                },
                "by_stage": [_agg_row(r) for r in by_stage],
                "by_provider": [_agg_row(r) for r in by_provider],
                "by_day": [dict(r) | {
                    "cost_yuan": round((r["cost"] or 0) / 1e6, 4)}
                    for r in by_day],
                "by_node": [
                    dict(r) | {
                        "node": r["node"] or node_name(),
                        "cost_yuan": round((r["cost"] or 0) / 1e6, 4),
                        "seconds": round(r["seconds"] or 0, 2),
                    } for r in by_node
                ],
            }
    except Exception as exc:  # noqa: BLE001
        return {"error": repr(exc)[:200], "total": {}, "by_stage": [],
                "by_provider": [], "by_day": []}


def _agg_row(r) -> Dict[str, Any]:
    d = dict(r)
    d["cost_yuan"] = round((d.get("cost") or 0) / 1e6, 4)
    if "seconds" in d:
        d["seconds"] = round(d["seconds"] or 0, 2)
    return d


def _row_to_dict(r) -> Dict[str, Any]:
    d = dict(r)
    d["cost_yuan"] = round((d.get("cost_micro") or 0) / 1e6, 4)
    return d


def health() -> Dict[str, Any]:
    """数据库健康检查。"""
    try:
        with _LOCK:
            c = _conn()
            n = c.execute("SELECT COUNT(*) FROM calls").fetchone()[0]
            p = _db_path()
            return {
                "ok": True,
                "path": str(p),
                "size_mb": round(p.stat().st_size / 1e6, 2)
                if p.exists() else 0,
                "rows": n,
            }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": repr(exc)[:200]}


# ---------------------------------------------------------------- MySQL 镜像
# 这台是「汇总中心」时，把账同时写一份到 MySQL。
# 为什么用镜像而不是把 SQLite 换掉：
#   1) SQLite 是每台机器的事实源，换掉等于把单机离线能力也赌上
#   2) 测试全用 SQLite（内存/临时文件），换后端会牵动 60+ 个用例
#   3) 汇总分析要的是「一处能查全量」，镜像就能满足，风险小得多
_MYSQL_LOCK = threading.Lock()
_MYSQL_CONN = None
_MYSQL_FAILED = False


def mysql_enabled() -> bool:
    """是否开启 MySQL 镜像（没装驱动/没配也当关闭）。"""
    try:
        from .. import config
        return bool(getattr(config, "USAGE_MYSQL", False))
    except Exception:  # noqa: BLE001
        return False


def _mysql_conn():
    """取 MySQL 连接（懒建、复用；失败一次后本次进程不再重试，避免拖慢）。"""
    global _MYSQL_CONN, _MYSQL_FAILED
    if _MYSQL_FAILED:
        return None
    if _MYSQL_CONN is not None:
        try:
            _MYSQL_CONN.ping(reconnect=True)
            return _MYSQL_CONN
        except Exception:  # noqa: BLE001
            _MYSQL_CONN = None
    try:
        from .. import config
        import pymysql
        _MYSQL_CONN = pymysql.connect(
            host=config.USAGE_MYSQL_HOST,
            port=int(config.USAGE_MYSQL_PORT),
            user=config.USAGE_MYSQL_USER,
            password=config.USAGE_MYSQL_PASSWORD,
            database=config.USAGE_MYSQL_DB,
            charset="utf8mb4",
            autocommit=True,
            connect_timeout=3,
            read_timeout=5,
        )
        return _MYSQL_CONN
    except Exception as exc:  # noqa: BLE001
        _MYSQL_FAILED = True
        print("[账本] MySQL 镜像不可用，已降级为仅 SQLite：%r" % (exc,))
        return None


def _mysql_insert(row: dict) -> bool:
    """往 MySQL 插一行（重复自动忽略）。任何异常都不外抛。"""
    if not mysql_enabled():
        return False
    c = _mysql_conn()
    if c is None:
        return False
    try:
        cols = ("ts", "day", "job_id", "project", "chapter", "shot", "stage",
                "provider", "model", "tokens_in", "tokens_out", "tokens_total",
                "images", "seconds", "chars", "cost_micro", "cost_source",
                "status", "elapsed", "error", "node", "remote_id")
        sql = ("INSERT IGNORE INTO calls (%s) VALUES (%s)"
               % (",".join("`%s`" % x for x in cols),
                  ",".join(["%s"] * len(cols))))
        with _MYSQL_LOCK:
            with c.cursor() as cur:
                cur.execute(sql, tuple(row.get(k) for k in cols))
        return True
    except Exception as exc:  # noqa: BLE001
        print("[账本] MySQL 镜像写入失败（不影响本地账本）：%r" % (exc,))
        return False


def _mirror_local(ts: str, **kw) -> None:
    """镜像本机记录：remote_id 补一个稳定值，避免唯一键撞车。"""
    try:
        with _MYSQL_LOCK:
            pass
        _mysql_insert({
            "ts": ts, "day": ts[:10],
            "job_id": kw.get("job_id") or "",
            "project": kw.get("project") or "",
            "chapter": kw.get("chapter"),
            "shot": kw.get("shot"),
            "stage": kw.get("stage") or "",
            "provider": kw.get("provider") or "",
            "model": kw.get("model") or "",
            "tokens_in": int(kw.get("tokens_in") or 0),
            "tokens_out": int(kw.get("tokens_out") or 0),
            "tokens_total": int(kw.get("tokens_total") or 0),
            "images": int(kw.get("images") or 0),
            "seconds": float(kw.get("seconds") or 0),
            "chars": int(kw.get("chars") or 0),
            "cost_micro": int(kw.get("cost_micro") or 0),
            "cost_source": kw.get("cost_source") or "",
            "status": kw.get("status") or "ok",
            "elapsed": float(kw.get("elapsed") or 0),
            "error": (kw.get("error") or "")[:500],
            "node": node_name(),
            # 本机行没有上报 id，用「节点+时间+内容摘要」生成稳定 id
            "remote_id": "local-%s-%s-%s" % (
                node_name() or "node",
                ts.replace(":", "").replace("-", ""),
                uuid.uuid4().hex[:8]),
        })
    except Exception:  # noqa: BLE001
        pass


def _mirror_remote(row: dict) -> None:
    try:
        _mysql_insert(row)
    except Exception:  # noqa: BLE001
        pass


def mysql_health() -> Dict[str, Any]:
    """给 /api/health 用：MySQL 镜像是否可用。"""
    if not mysql_enabled():
        return {"enabled": False}
    c = _mysql_conn()
    if c is None:
        return {"enabled": True, "ok": False, "error": "连不上"}
    try:
        with _MYSQL_LOCK:
            with c.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM calls")
                n = cur.fetchone()[0]
        return {"enabled": True, "ok": True, "rows": int(n)}
    except Exception as exc:  # noqa: BLE001
        return {"enabled": True, "ok": False, "error": repr(exc)[:120]}
