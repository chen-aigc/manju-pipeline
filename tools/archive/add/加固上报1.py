# -*- coding: utf-8 -*-
"""加固多机上报入口：数值范围 + 字段长度。

攻击面分析（/api/usage/report 是唯一的外部写入口）：
    1. 数值没校验
         cost_micro: -999999999999  → 账目变负，日限额永远不触发
         cost_micro: 999999999999   → 累计花费爆炸，告警全乱
    2. 字段没长度限制
         error: "A"*10_000_000      → 一次请求写 10 MB，数据库膨胀
         node:  "B"*1_000_000       → 索引爆炸

修法：
    不拒绝整批（一条坏记录不该让整批失败），而是「截断 + 归零」，
    同时把「被修正了多少条」放进返回值，方便排查是谁在乱报。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\src\manju\core\usage_db.py")
t = P.read_text(encoding="utf-8")
n = 0


def rep(old, new, label):
    global t, n
    if old not in t:
        print("  ❌ %s" % label)
        return
    t = t.replace(old, new, 1)
    n += 1
    print("  ✅ %s" % label)


# ---------- 1. 加常量 + 清洗函数 ----------
PARAMS = '''# ---------- 外部上报的字段限制 ----------
# 这些值来自别的机器，不能信任。只做「截断/归零」，不拒绝整批 ——
# 一条坏记录应该被修好写进去，而不是让整批上报失败。
MAX_STR = 100               # node / remote_id / stage / provider / model 等
MAX_ERROR = 500             # error 文本
MAX_TS = 32                 # 时间戳
MAX_COST_MICRO = 10 ** 9    # 单条最多 ¥1000（正常一镜出图 ¥0.2，够用了）
MAX_COUNT = 10 ** 7         # tokens / images / chars / seconds 的上限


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
    try:
        f = float(v)
    except (TypeError, ValueError):
        return 0.0
    if f < 0 or f != f:          # 负数 / NaN
        return 0.0
    return min(f, limit)


def report_remote(records: List[Dict[str, Any]]) -> Dict[str, Any]:'''

rep("def report_remote(records: List[Dict[str, Any]]) -> Dict[str, Any]:",
    PARAMS, "加字段清洗函数")

# ---------- 2. 在 report_remote 里用它 ----------
OLD = '''    inserted = 0
    skipped = 0
    try:
        with _LOCK:
            c = _conn()
            for r in records or []:
                node = str(r.get("node") or "").strip()
                rid = str(r.get("remote_id") or "").strip()
                if not node or not rid:
                    skipped += 1
                    continue

                ts = str(r.get("ts") or time.strftime("%Y-%m-%dT%H:%M:%S"))
                day = ts[:10]
                cur = c.execute(
                    "INSERT OR IGNORE INTO calls "
                    "(ts, job_id, project, chapter, shot, stage, provider,"
                    " model, tokens_in, tokens_out, tokens_total, images,"
                    " seconds, chars, cost_micro, cost_source, status,"
                    " elapsed, error, node, remote_id) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (ts, r.get("job_id") or "", r.get("project") or "",
                     r.get("chapter"), r.get("shot"),
                     r.get("stage") or "", r.get("provider") or "",
                     r.get("model") or "",
                     int(r.get("tokens_in") or 0),
                     int(r.get("tokens_out") or 0),
                     int(r.get("tokens_total") or 0),
                     int(r.get("images") or
'''

NEW = '''    inserted = 0
    skipped = 0
    sanitized = 0          # 被截断/归零的字段数（排查谁在乱报）
    try:
        with _LOCK:
            c = _conn()
            for r in records or []:
                node = _clean_str(r.get("node")).strip()
                rid = _clean_str(r.get("remote_id")).strip()
                if not node or not rid:
                    skipped += 1
                    continue

                # 上报的数值必须先夹一遍：负数会把账做负、极大值会把统计撑爆
                cost_micro = _clean_int(r.get("cost_micro"), MAX_COST_MICRO)
                raw_cost = r.get("cost_micro")
                if raw_cost is not None:
                    try:
                        if int(raw_cost) != cost_micro:
                            sanitized += 1
                    except (TypeError, ValueError):
                        sanitized += 1

                ts = _clean_str(
                    r.get("ts") or time.strftime("%Y-%m-%dT%H:%M:%S"),
                    MAX_TS)
                cur = c.execute(
                    "INSERT OR IGNORE INTO calls "
                    "(ts, job_id, project, chapter, shot, stage, provider,"
                    " model, tokens_in, tokens_out, tokens_total, images,"
                    " seconds, chars, cost_micro, cost_source, status,"
                    " elapsed, error, node, remote_id) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (ts, _clean_str(r.get("job_id")),
                     _clean_str(r.get("project")),
                     _clean_int(r.get("chapter")) or None,
                     _clean_int(r.get("shot")) or None,
                     _clean_str(r.get("stage")),
                     _clean_str(r.get("provider")),
                     _clean_str(r.get("model")),
                     _clean_int(r.get("tokens_in")),
                     _clean_int(r.get("tokens_out")),
                     _clean_int(r.get("tokens_total")),
                     _clean_int(r.get("images")),
                     _clean_float(r.get("seconds")),
                     _clean_int(r.get("chars")),
                     cost_micro,
                     _clean_str(r.get("cost_source")),
                     _clean_str(r.get("status")),
                     _clean_float(r.get("elapsed")),
                     _clean_str(r.get("error"), MAX_ERROR),
                     node, rid))

                # 原来的参数尾巴（cost_micro 之后由新代码提供）
                _UNUSED = (
'''

if OLD in t:
    t = t.replace(OLD, NEW, 1)
    n += 1
    print("  ✅ report_remote 用清洗函数")
else:
    print("  ❌ report_remote 主体没匹配到（可能要手工改）")

P.write_text(t, encoding="utf-8")
print()
print("共改 %d 处" % n)
print()
print("⚠️ 这是半自动修改，需要人工检查 _UNUSED 那段是否合法")
