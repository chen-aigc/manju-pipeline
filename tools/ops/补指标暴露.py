# -*- coding: utf-8 -*-
"""把新增的计数器补进 /metrics 输出（之前只记账、没暴露）。

漏了这些：
    it_monitor_scan_skipped_total      多副本抢锁失败跳过的轮次（D5）
    it_monitor_alerts_suppressed_total 被冷却抑制的告警数（D6）
    it_monitor_db_reconnects_total     数据库断连重建次数（D8）
    it_monitor_alert_backlog_size      告警落盘积压条数
    it_monitor_scan_stale_flag         自检判定结果（0/1）
    alerts_total{result=fallback|dropped}
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

APP = Path(r"D:\deepseek文件区\github-it-monitor\app.py")

OLD = '''        "# HELP it_monitor_scan_errors_total 巡检异常次数",
        "# TYPE it_monitor_scan_errors_total counter",
        "it_monitor_scan_errors_total %d" % snap["scan_errors_total"],'''
NEW = '''        "# HELP it_monitor_scan_errors_total 巡检异常次数",
        "# TYPE it_monitor_scan_errors_total counter",
        "it_monitor_scan_errors_total %d" % snap["scan_errors_total"],
        "# HELP it_monitor_scan_skipped_total 抢不到巡检锁而跳过的轮次（多副本）",
        "# TYPE it_monitor_scan_skipped_total counter",
        "it_monitor_scan_skipped_total %d" % snap.get("scan_skipped_total", 0),'''

OLD2 = '''        'it_monitor_alerts_total{result="failed"} %d' % snap["alerts_failed_total"],'''
NEW2 = '''        'it_monitor_alerts_total{result="failed"} %d' % snap["alerts_failed_total"],
        'it_monitor_alerts_total{result="fallback"} %d' % snap.get("alerts_fallback_total", 0),
        'it_monitor_alerts_total{result="dropped"} %d' % snap.get("alerts_dropped_total", 0),
        "# HELP it_monitor_alert_backlog_size 告警落盘积压条数（长期>0 = 渠道一直不通）",
        "# TYPE it_monitor_alert_backlog_size gauge",
        "it_monitor_alert_backlog_size %d" % snap.get("alert_backlog_size", 0),
        "# HELP it_monitor_alerts_suppressed_total 被冷却抑制的重复告警数",
        "# TYPE it_monitor_alerts_suppressed_total counter",
        "it_monitor_alerts_suppressed_total %d" % snap.get("alerts_suppressed_total", 0),
        "# HELP it_monitor_db_reconnects_total 数据库断连后自动重建连接次数",
        "# TYPE it_monitor_db_reconnects_total counter",
        "it_monitor_db_reconnects_total %d" % snap.get("db_reconnects_total", 0),
        "# HELP it_monitor_scan_stale_flag 自检判定（1=判定过停摆）",
        "# TYPE it_monitor_scan_stale_flag gauge",
        "it_monitor_scan_stale_flag %d" % snap.get("scan_stale_flag", 0),'''


def main():
    t = APP.read_text(encoding="utf-8")
    if "it_monitor_scan_skipped_total" in t:
        print("  - 已补过")
        return 0
    if OLD not in t or OLD2 not in t:
        raise SystemExit("锚点未匹配")
    t = t.replace(OLD, NEW, 1).replace(OLD2, NEW2, 1)
    APP.write_text(t, encoding="utf-8")
    print("  ✅ /metrics 补 7 个计数器/仪表")
    return 0


if __name__ == "__main__":
    sys.exit(main())
