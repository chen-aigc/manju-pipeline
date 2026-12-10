# -*- coding: utf-8 -*-
"""操作审计：谁在什么时候、用哪个接口、做成了没有（追加写 JSONL）。

为什么需要（补「多人协作」那一层）：
    多人用一套系统时，出问题第一句话是「这是谁改的」。
    日志页记的是任务执行，不是「人操作」；用户/权限体系只回答「能不能做」，
    回答不了「做过什么」。审计表补的就是这一块：
        ts / user / method / path / status / ms / ip

设计取舍：
    · 中间件统一记，不在每个接口里手写 —— 漏一个口子就等于没审计
    · 只记「写操作」（POST/PUT/PATCH/DELETE）+ /api/ 前缀，读请求量大且无意义
    · 不记请求体：里面有密码、token、剧本正文，落盘就是事故
    · JSONL 追加 + 单文件超 5MB 轮转，够用；上量再换 SQLite/中心库
"""
import json
import os
import threading
import time
from pathlib import Path

_LOCK = threading.Lock()
MAX_BYTES = 5 * 1024 * 1024      # 单文件 5MB 轮转，避免无限增长
MAX_READ = 500                   # 一次最多读这么多行（接口限流保护）


def _log_path() -> Path:
    """审计文件位置：默认 logs/audit.jsonl，可用 MANJU_AUDIT_LOG 覆盖（测试用）。"""
    env = os.environ.get("MANJU_AUDIT_LOG")
    if env:
        return Path(env)
    root = Path(os.environ.get("MANJU_ROOT") or Path(__file__).resolve().parents[3])
    return root / "logs" / "audit.jsonl"


def record(user, method, path, status, ms=0, ip=""):
    """追加一条审计记录（失败也不抛异常：审计不能拖垮业务请求）。"""
    row = {
        "ts": round(time.time(), 3),
        "user": str(user or "匿名")[:64],
        "method": str(method or "")[:8],
        "path": str(path or "")[:300],
        "status": int(status or 0),
        "ms": int(ms or 0),
        "ip": str(ip or "")[:64],
    }
    try:
        p = _log_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        with _LOCK:
            try:
                if p.exists() and p.stat().st_size > MAX_BYTES:
                    bak = p.with_suffix(".1.jsonl")
                    if bak.exists():
                        bak.unlink()
                    p.rename(bak)
            except OSError:
                pass
            with p.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        return row
    except Exception:  # noqa: BLE001
        return None


def recent(limit=100, path_filter="", user="", method="", minutes=0,
           only_failed=False):
    """读最近的审计记录（倒序）。坏行跳过，不因一行损坏读不出来。"""
    p = _log_path()
    if not p.exists():
        return []
    try:
        lines = p.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    cutoff = time.time() - int(minutes or 0) * 60 if minutes else 0
    method = str(method or "").upper()
    user = str(user or "")
    out = []
    for line in reversed(lines[-MAX_READ:]):
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except Exception:  # noqa: BLE001
            continue
        if path_filter and path_filter not in str(row.get("path", "")):
            continue
        if user and user not in str(row.get("user", "")):
            continue
        if method and str(row.get("method", "")).upper() != method:
            continue
        if cutoff and float(row.get("ts") or 0) < cutoff:
            continue
        if only_failed and int(row.get("status") or 0) < 400:
            continue
        out.append(row)
        if len(out) >= int(limit or 100):
            break
    return out


def summary(days=1):
    """粗粒度汇总：按用户统计写操作次数与失败数（给「谁在干活」用）。"""
    cutoff = time.time() - max(1, int(days)) * 86400
    p = _log_path()
    if not p.exists():
        return {"total": 0, "by_user": {}, "failed": 0}
    total = 0
    failed = 0
    by_user = {}
    for line in p.read_text(encoding="utf-8").splitlines()[-MAX_READ:]:
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except Exception:  # noqa: BLE001
            continue
        if float(row.get("ts") or 0) < cutoff:
            continue
        total += 1
        u = row.get("user") or "匿名"
        by_user[u] = by_user.get(u, 0) + 1
        if int(row.get("status") or 0) >= 400:
            failed += 1
    return {"total": total, "by_user": by_user, "failed": failed}
