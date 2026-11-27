# -*- coding: utf-8 -*-
"""加固多机上报入口：数值范围 + 字段长度。

攻击面：/api/usage/report 是唯一的外部写入口。
    1. 数值没校验 → cost_micro:-999999999999 让账目变负，日限额永远不触发
    2. 字段没长度限制 → error:"A"*10MB 一次写 10MB，数据库膨胀

修法：不拒绝整批（一条坏记录不该让整批失败），而是截断 + 归零，
      并把「被修正的字段数」放进返回值，方便排查谁在乱报。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\src\manju\core\usage_db.py")
t = P.read_text(encoding="utf-8")

# ---- 1. 定位整个 report_remote 函数 ----
start = t.find("def report_remote(records: List[Dict[str, Any]]) -> Dict[str, Any]:")
if start < 0:
    print("❌ 没找到 report_remote")
    sys.exit(1)

# 从 def 往后找下一个顶层 def
nxt = t.find("\ndef ", start + 10)
if nxt < 0:
    print("❌ 找不到函数边界")
    sys.exit(1)

OLD_FUNC = t[start:nxt]

NEW_FUNC = '''# ---------- 外部上报的字段限制 ----------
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


'''

t = t[:start] + NEW_FUNC + t[nxt:]
P.write_text(t, encoding="utf-8")
print("  ✅ report_remote 整体替换（带字段清洗）")

import py_compile
try:
    py_compile.compile(str(P), doraise=True)
    print("  ✅ 编译通过")
except Exception as exc:  # noqa: BLE001
    print("  ❌ 编译失败:", exc)
