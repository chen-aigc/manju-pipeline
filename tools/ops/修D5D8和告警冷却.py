# -*- coding: utf-8 -*-
"""D5 + D8 + D6补完：巡检加锁、连接复用、告警冷却与恢复通知。

D5 · 多实例重复巡检
    MySQL 咨询锁 GET_LOCK('it_monitor_scan', 0)：
    拿到锁的实例才巡检，其它实例本轮直接跳过（不写库、不告警）。
    为什么要锁：APScheduler 在进程内，一旦为了高可用起第二个副本，
    两台都会每 60 秒巡检一次 → 重复写库、重复告警（群里刷屏）。

D8 · 每请求新建连接
    改成线程本地复用 + use ping(reconnect=True)：
    调用方仍然写 `conn.close()`，但 close 只是「归还」，不真断开。
    好处：省连接开销；数据库重启后 ping 失败会自动重连。
    注意：只在单进程多线程场景安全（本项目就是），要多进程共享连接得用真正的连接池。

D6 补完 · 告警冷却 + 恢复通知
    离线告警：同一设备 ALERT_COOLDOWN_SECONDS（默认 600）内只推一次
              （网络抖动频繁上下线时不再刷屏），被抑制的计入 alerts_suppressed_total
    恢复通知：离线 → 在线时推一条「已恢复」（原来只报坏消息，人不确定好没好）
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

APP = Path(r"D:\deepseek文件区\github-it-monitor\app.py")

# ---------- 1) 配置项 ----------
OLD_CFG = 'SCAN_STALE_SECONDS = int(env("SCAN_STALE_SECONDS", "300"))\n'
NEW_CFG = ('SCAN_STALE_SECONDS = int(env("SCAN_STALE_SECONDS", "300"))\n'
           '# 同一设备「离线告警」的冷却时间（秒）：抖动时避免刷屏\n'
           'ALERT_COOLDOWN_SECONDS = int(env("ALERT_COOLDOWN_SECONDS", "600"))\n')

# ---------- 2) 连接复用（D8） ----------
OLD_CONN = '''def get_db_connection():
    return pymysql.connect(**DB_CONFIG)'''
NEW_CONN = '''_DB_LOCAL = threading.local()


class _PooledConnection:
    """线程本地复用的连接包装。

    为什么 close() 什么都不做：
        现有代码到处是 `finally: conn.close()`。如果真关，就等于没复用；
        这里把 close 变成「还给线程本地」，调用方代码一行都不用改。

    为什么每次取连接都 ping(reconnect=True)：
        数据库重启/连接超时后，复用到的可能是死连接；
        ping 失败会自动重连一次（D8）。
    """

    __slots__ = ("_raw",)

    def __init__(self, raw):
        self._raw = raw

    def cursor(self, *args, **kwargs):
        return self._raw.cursor(*args, **kwargs)

    def commit(self):
        return self._raw.commit()

    def rollback(self):
        return self._raw.rollback()

    def close(self):
        # 归还而不是关闭：连接留在 _DB_LOCAL 里给下一个请求用
        return None

    @property
    def raw(self):
        return self._raw


def get_db_connection():
    """取数据库连接（线程内复用 + 自动重连）。"""
    raw = getattr(_DB_LOCAL, "conn", None)
    if raw is not None:
        try:
            raw.ping(reconnect=True)
            return _PooledConnection(raw)
        except Exception as exc:  # noqa: BLE001
            log.warning("复用的数据库连接已失效，重新建立：%s", exc)
            metric_add("db_reconnects_total")
            try:
                raw.close()
            except Exception:  # noqa: BLE001
                pass
    raw = pymysql.connect(**DB_CONFIG)
    _DB_LOCAL.conn = raw
    return _PooledConnection(raw)'''

# ---------- 3) 巡检：加锁 + 冷却 + 恢复通知（D5/D6） ----------
OLD_SCAN = '''def run_ping_scan():
    t0 = time.time()
    metric_add("scan_total")
    try:
        conn = get_db_connection()
    except Exception as exc:  # noqa: BLE001
        metric_add("scan_errors_total")
        log.error("巡检无法连接数据库：%s", exc)
        return
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute("SELECT id, device_type, device_name, ip_address, port, status FROM it_devices")
            devices = cur.fetchall()
    finally:
        conn.close()

    if not devices:'''

NEW_SCAN = '''def _acquire_scan_lock(conn):
    """抢巡检锁（MySQL 咨询锁）。返回 True 表示本轮由我执行。

    为什么用 GET_LOCK 而不是文件锁：
        多副本可能不在同一台机器上，文件锁管不住；数据库是唯一共享点。
    拿不到锁直接跳过本轮 —— 宁可少跑一轮，也不要两台同时写库、同时告警。
    """
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT GET_LOCK('it_monitor_scan', 0)")
            row = cur.fetchone()
        return bool(row and row[0] == 1)
    except Exception as exc:  # noqa: BLE001
        # 连不上库/不支持 GET_LOCK：宁可继续跑，也不要整个巡检停摆
        log.warning("获取巡检锁失败（按单实例处理）：%s", exc)
        return True


def _release_scan_lock(conn):
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT RELEASE_LOCK('it_monitor_scan')")
    except Exception as exc:  # noqa: BLE001
        log.debug("释放巡检锁失败：%s", exc)


def run_ping_scan():
    t0 = time.time()
    metric_add("scan_total")
    try:
        conn = get_db_connection()
    except Exception as exc:  # noqa: BLE001
        metric_add("scan_errors_total")
        log.error("巡检无法连接数据库：%s", exc)
        return

    # D5：多副本时只允许一个实例巡检
    locked = _acquire_scan_lock(conn)
    if not locked:
        conn.close()
        metric_add("scan_skipped_total")
        log.info("巡检跳过：另一个实例正在巡检")
        return

    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute("SELECT id, device_type, device_name, ip_address, port, status FROM it_devices")
            devices = cur.fetchall()
    finally:
        _release_scan_lock(conn)
        conn.close()

    if not devices:'''

OLD_ALERTS = '''    status_map = dict(results)
    offline_alerts = []
    for dev in devices:
        new_status = status_map.get(dev["id"])
        if new_status is None:
            continue
        if new_status == "离线" and dev["status"] == "在线":
            offline_alerts.append(
                "设备：%s\\nIP：%s\\n状态：已离线！请立即检查！"
                % (dev["device_name"], dev["ip_address"])
            )'''

NEW_ALERTS = '''    status_map = dict(results)
    alerts = []
    now = time.time()
    for dev in devices:
        new_status = status_map.get(dev["id"])
        if new_status is None:
            continue
        old_status = dev["status"]

        if new_status == "离线" and old_status == "在线":
            # D6：冷却期内不重复推（网络抖动时避免刷屏）
            last = _alert_state.get(dev["id"], 0.0)
            if now - last < ALERT_COOLDOWN_SECONDS:
                metric_add("alerts_suppressed_total")
                log.info("设备 %s 离线告警被冷却抑制（%.0f 秒内已推过）",
                         dev["device_name"], now - last)
                continue
            _alert_state[dev["id"]] = now
            alerts.append(
                "设备：%s\\nIP：%s\\n状态：已离线！请立即检查！"
                % (dev["device_name"], dev["ip_address"])
            )
        elif new_status == "在线" and old_status == "离线":
            # D6：恢复也要通知（原来只报坏消息，人不知道好没好）
            alerts.append(
                "设备：%s\\nIP：%s\\n状态：已恢复在线"
                % (dev["device_name"], dev["ip_address"])
            )'''

OLD_SEND = '''    for msg in offline_alerts:
        send_webhook_alert(msg)'''
NEW_SEND = '''    for msg in alerts:
        prefix = "✅【恢复通知】" if "已恢复在线" in msg else "🚨【网络告警】"
        send_webhook_alert(msg, prefix=prefix)'''

# 记录告警时间的全局状态
OLD_METRICS_INIT = '_self_check_state = {"stale": None}   # 记住上次状态，避免每 5 分钟重复告警'
NEW_METRICS_INIT = ('_self_check_state = {"stale": None}   # 记住上次状态，避免每 5 分钟重复告警\n'
                    '_alert_state = {}                         # device_id -> 上次告警时间（冷却用）')


def main():
    t = APP.read_text(encoding="utf-8")
    if "_acquire_scan_lock" in t:
        print("  - 已改过，跳过")
        return 0

    for old, new, label in [
        (OLD_CFG, NEW_CFG, "配置：ALERT_COOLDOWN_SECONDS"),
        (OLD_METRICS_INIT, NEW_METRICS_INIT, "全局：_alert_state"),
        (OLD_CONN, NEW_CONN, "D8：连接复用 + 自动重连"),
        (OLD_SCAN, NEW_SCAN, "D5：巡检抢 MySQL 咨询锁"),
        (OLD_ALERTS, NEW_ALERTS, "D6：告警冷却 + 恢复通知"),
        (OLD_SEND, NEW_SEND, "按类型选告警前缀"),
    ]:
        if t.count(old) != 1:
            raise SystemExit("锚点异常（%s）：%d 次" % (label, t.count(old)))
        t = t.replace(old, new, 1)
        print("  ✅ %s" % label)

    APP.write_text(t, encoding="utf-8")
    print("     app.py %d 行" % len(t.split("\n")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
