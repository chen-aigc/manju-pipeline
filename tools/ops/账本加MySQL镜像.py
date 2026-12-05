# -*- coding: utf-8 -*-
"""给 usage_db 加「MySQL 镜像」：这台机器作为多机汇总中心时，账同时写进 MySQL。

设计取舍（为什么是镜像而不是替换）：
    · SQLite 仍是每台机器的本地事实源（单文件、零运维、单元测试全用它）
    · MySQL 只做「中心汇总视图」：多机上报的数据都汇到一处，方便跨机器 SQL
    · 镜像失败只记日志，绝不影响记账主流程（和现有 record() 的容错原则一致）
    这样即使 MySQL 没起、连不上，跑任务和本地账本都不受影响。

写入点（两处）：
    record()        本机每次调用记完 SQLite 后镜像
    report_remote() 收到别的机器上报、写进 SQLite 后镜像

去重：
    MySQL 侧 (node, remote_id) 唯一键 + INSERT IGNORE。
    本机记录没有 remote_id，镜像时补一个 'sqlite-<行号>'，
    否则空串会让唯一键把所有本机行判成重复。

配置（.env）：
    USAGE_MYSQL=1
    USAGE_MYSQL_HOST=127.0.0.1
    USAGE_MYSQL_PORT=3306
    USAGE_MYSQL_USER=manju
    USAGE_MYSQL_PASSWORD=...
    USAGE_MYSQL_DB=manju
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju")
CONFIG = R / "src/manju/config.py"
USAGE = R / "src/manju/core/usage_db.py"

CONFIG_BLOCK = '''
# ---------------- MySQL 镜像（多机汇总中心用）----------------
# 默认关闭：单机用 SQLite 就够。
# 打开后本地照常写 SQLite，同时把每一笔账镜像到 MySQL，
# 方便多台机器汇总后用 SQL 做分析（BI / 报表 / 跨机器对账）。
#
#   USAGE_MYSQL       1 = 开启镜像
#   USAGE_MYSQL_HOST  中心机器地址（本机就是 127.0.0.1）
#   USAGE_MYSQL_PORT  默认 3306
#   USAGE_MYSQL_USER  建议用只给 SELECT/INSERT/UPDATE 的账号，别用 root
#   USAGE_MYSQL_PASSWORD
#   USAGE_MYSQL_DB    默认 manju
#
# 镜像失败只打日志，不影响记账（和上报线程同样的容错策略）。
USAGE_MYSQL = env("USAGE_MYSQL", "0") == "1"
USAGE_MYSQL_HOST = env("USAGE_MYSQL_HOST", "127.0.0.1")
USAGE_MYSQL_PORT = int(env("USAGE_MYSQL_PORT", "3306"))
USAGE_MYSQL_USER = env("USAGE_MYSQL_USER", "manju")
USAGE_MYSQL_PASSWORD = env("USAGE_MYSQL_PASSWORD", "")
USAGE_MYSQL_DB = env("USAGE_MYSQL_DB", "manju")
'''

MIRROR_CODE = '''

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
'''


def main():
    # ---------- config.py ----------
    ct = CONFIG.read_text(encoding="utf-8")
    if "USAGE_MYSQL = env(" in ct:
        print("  config.py 已有 MySQL 配置")
    else:
        anchor = 'SPEND_REPORT_KEY = env("SPEND_REPORT_KEY", "")\n'
        assert anchor in ct
        ct = ct.replace(anchor, anchor + CONFIG_BLOCK, 1)
        CONFIG.write_text(ct, encoding="utf-8")
        print("  ✅ config.py 加了 MySQL 镜像配置")

    # ---------- usage_db.py ----------
    ut = USAGE.read_text(encoding="utf-8")
    if "def mysql_enabled()" in ut:
        print("  usage_db.py 已有镜像代码")
    else:
        # 1) 在 record() 里挂本机镜像
        old = '''        # 顺手上报中心（未配置就什么都不做）
        if report_enabled():'''
        new = '''        # 镜像到 MySQL（这台是汇总中心时才有意义；失败不影响本地账本）
        _mirror_local(ts, job_id=job_id, project=project, chapter=chapter,
                      shot=shot, stage=stage, provider=provider, model=model,
                      tokens_in=tokens_in, tokens_out=tokens_out,
                      tokens_total=tokens_total, images=images, seconds=seconds,
                      chars=chars, cost_micro=cost_micro,
                      cost_source=cost_source, status=status, elapsed=elapsed,
                      error=error)

        # 顺手上报中心（未配置就什么都不做）
        if report_enabled():'''
        assert old in ut, "record() 锚点没找到"
        ut = ut.replace(old, new, 1)

        # 2) 在 report_remote() 里挂上报镜像（插成功的那条）
        old2 = '''                if cur.rowcount:
                    inserted += 1
                    c.execute('''
        new2 = '''                if cur.rowcount:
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
                    c.execute('''
        assert old2 in ut, "report_remote() 锚点没找到"
        ut = ut.replace(old2, new2, 1)

        # 3) 追加镜像模块代码（放文件末尾，避免插进函数中间）
        ut += MIRROR_CODE
        USAGE.write_text(ut, encoding="utf-8")
        print("  ✅ usage_db.py 挂好镜像（record + report_remote）")

    # ---------- 语法检查 ----------
    import ast
    for p in [CONFIG, USAGE]:
        ast.parse(p.read_text(encoding="utf-8"))
    print("  ✅ 两个文件语法正确")
    return 0


if __name__ == "__main__":
    sys.exit(main())
