# -*- coding: utf-8 -*-
"""给 it-monitor 加 /metrics + 自监控（监控系统自己瞎了要能发现）。

设计（不引第三方库，手写 Prometheus 文本格式）：
    METRICS 全局字典 + 锁，记录：
        it_monitor_scan_total                    巡检轮次
        it_monitor_scan_errors_total             巡检异常次数
        it_monitor_scan_duration_seconds         最近一轮耗时
        it_monitor_last_scan_timestamp_seconds   最近一轮完成时间（unix 秒）
        it_monitor_scan_stale                    1=超过阈值没巡检（自监控核心指标）
        it_monitor_devices{status="online|offline"}  设备数
        it_monitor_alerts_sent_total             告警发送成功
        it_monitor_alerts_failed_total           告警发送失败
        it_monitor_ai_diagnoses_total            AI 诊断次数
        it_monitor_uptime_seconds                进程运行时长

自监控（为什么需要）：
    这个系统本身是监控别人的；如果它的定时巡检线程悄悄停了，
    网页看起来一切正常（数据停在旧状态），没人会发现。
    所以加一个每 5 分钟的自检任务：
        · 超过 SCAN_STALE_SECONDS（默认 300 秒）没巡检 → 置 stale=1 + 打 warning + 推告警
        · 告警不会每 5 分钟刷屏（同一状态只推一次，恢复后再推一次）

访问控制：
    默认只允许本机访问（Prometheus 在宿主/同机抓取），
    也可以通过 METRICS_TOKEN 用 ?token= 或 X-Metrics-Token 从外部抓。
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

APP = Path(r"D:\deepseek文件区\github-it-monitor\app.py")


def insert_after(text: str, anchor: str, block: str) -> str:
    """在 anchor 之后插入 block（anchor 必须唯一）。"""
    idx = text.find(anchor)
    if idx < 0:
        raise SystemExit("找不到锚点：%r" % anchor[:60])
    if text.count(anchor) > 1:
        raise SystemExit("锚点不唯一：%r" % anchor[:60])
    pos = idx + len(anchor)
    return text[:pos] + block + text[pos:]


def main():
    t = APP.read_text(encoding="utf-8")

    # ---------- 1) 配置项 ----------
    cfg_anchor = 'PROBE_FRESH_SECONDS = int(env("PROBE_FRESH_SECONDS", "180"))\n'
    cfg_block = (
        '\n# ---- 指标与自监控（2026-12-06 加）\n'
        '# METRICS_TOKEN 为空时 /metrics 只允许本机访问（Prometheus 同机抓取即可）\n'
        'METRICS_TOKEN = env("METRICS_TOKEN", "")\n'
        '# 多久没巡检就算「停摆」（秒）；自检任务每 5 分钟跑一次\n'
        'SCAN_STALE_SECONDS = int(env("SCAN_STALE_SECONDS", "300"))\n'
        'SELF_CHECK_INTERVAL_MIN = int(env("SELF_CHECK_INTERVAL_MIN", "5"))\n'
    )
    if "SCAN_STALE_SECONDS" not in t:
        t = insert_after(t, cfg_anchor, cfg_block)

    # ---------- 2) 指标状态与工具函数 ----------
    metrics_anchor = "scheduler = None\n"
    metrics_block = '''
# --------------------------------------------------------------------------
# 指标（Prometheus 文本格式，手写不引库）
# --------------------------------------------------------------------------
_METRICS = {
    "scan_total": 0,
    "scan_errors_total": 0,
    "scan_duration_seconds": 0.0,
    "last_scan_ts": 0.0,
    "devices_online": 0,
    "devices_offline": 0,
    "alerts_sent_total": 0,
    "alerts_failed_total": 0,
    "ai_diagnoses_total": 0,
}
_METRICS_LOCK = threading.Lock()
_PROCESS_START = time.time()
_self_check_state = {"stale": None}   # 记住上次状态，避免每 5 分钟重复告警


def metric_add(key, delta=1):
    with _METRICS_LOCK:
        _METRICS[key] = _METRICS.get(key, 0) + delta


def metric_set(key, value):
    with _METRICS_LOCK:
        _METRICS[key] = value


def metrics_snapshot():
    with _METRICS_LOCK:
        return dict(_METRICS)


def scan_is_stale(now=None):
    """多久没巡检算停摆。返回 (是否停摆, 距上次巡检秒数)。"""
    now = time.time() if now is None else now
    snap = metrics_snapshot()
    last = snap.get("last_scan_ts") or 0.0
    if last <= 0:
        return True, float("inf")
    age = now - last
    return age > SCAN_STALE_SECONDS, age


def metrics_text():
    """Prometheus 文本格式。手写的原因：只暴露十来个指标，引 prometheus_client 不值当。"""
    snap = metrics_snapshot()
    stale, age = scan_is_stale()
    lines = [
        "# HELP it_monitor_scan_total 巡检轮次总数",
        "# TYPE it_monitor_scan_total counter",
        "it_monitor_scan_total %d" % snap["scan_total"],
        "# HELP it_monitor_scan_errors_total 巡检异常次数",
        "# TYPE it_monitor_scan_errors_total counter",
        "it_monitor_scan_errors_total %d" % snap["scan_errors_total"],
        "# HELP it_monitor_scan_duration_seconds 最近一轮巡检耗时",
        "# TYPE it_monitor_scan_duration_seconds gauge",
        "it_monitor_scan_duration_seconds %.3f" % snap["scan_duration_seconds"],
        "# HELP it_monitor_last_scan_timestamp_seconds 最近一轮巡检完成时间",
        "# TYPE it_monitor_last_scan_timestamp_seconds gauge",
        "it_monitor_last_scan_timestamp_seconds %.0f" % snap["last_scan_ts"],
        "# HELP it_monitor_scan_stale 是否超过阈值未巡检（1=停摆）",
        "# TYPE it_monitor_scan_stale gauge",
        "it_monitor_scan_stale %d" % (1 if stale else 0),
        "# HELP it_monitor_scan_age_seconds 距上次巡检秒数（从没跑过时无样本）",
        "# TYPE it_monitor_scan_age_seconds gauge",
        "it_monitor_scan_age_seconds %.0f" % age,
        "# HELP it_monitor_devices 设备数量（按状态）",
        "# TYPE it_monitor_devices gauge",
        'it_monitor_devices{status="online"} %d' % snap["devices_online"],
        'it_monitor_devices{status="offline"} %d' % snap["devices_offline"],
        "# HELP it_monitor_alerts_total 告警发送次数（按结果）",
        "# TYPE it_monitor_alerts_total counter",
        'it_monitor_alerts_total{result="sent"} %d' % snap["alerts_sent_total"],
        'it_monitor_alerts_total{result="failed"} %d' % snap["alerts_failed_total"],
        "# HELP it_monitor_ai_diagnoses_total AI 诊断次数",
        "# TYPE it_monitor_ai_diagnoses_total counter",
        "it_monitor_ai_diagnoses_total %d" % snap["ai_diagnoses_total"],
        "# HELP it_monitor_uptime_seconds 进程运行时长",
        "# TYPE it_monitor_uptime_seconds gauge",
        "it_monitor_uptime_seconds %.0f" % (time.time() - _PROCESS_START),
    ]
    return "\\n".join(lines) + "\\n"


def _metrics_allowed():
    """默认只允许本机；配了 METRICS_TOKEN 则允许带 token 的外部抓取。"""
    if request.remote_addr in ("127.0.0.1", "::1", None):
        return True
    if not METRICS_TOKEN:
        return False
    got = request.headers.get("X-Metrics-Token") or request.args.get("token") or ""
    return got == METRICS_TOKEN


'''
    if "_METRICS_LOCK" not in t:
        # scheduler 变量在文件末尾才定义，这里换个更稳的锚点：PROBE_FRESH_SECONDS 之后
        anchor = 'SCAN_STALE_SECONDS = int(env("SCAN_STALE_SECONDS", "300"))\n'
        t = insert_after(t, anchor, metrics_block)

    # ---------- 3) /metrics 路由（放在 /health 之后） ----------
    route_block = '''

@app.route("/metrics")
def metrics():
    """Prometheus 抓取点。默认只允许本机；见 METRICS_TOKEN。"""
    if not _metrics_allowed():
        return jsonify({"status": "error", "msg": "指标接口不允许从该来源访问"}), 403
    return app.response_class(metrics_text(), mimetype="text/plain; version=0.0.4")
'''
    if '/metrics' not in t:
        anchor_health = '    ), (200 if db_ok else 503)\n'
        t = insert_after(t, anchor_health, route_block)

    APP.write_text(t, encoding="utf-8")
    print("  ✅ app.py：配置 + 指标函数 + /metrics 路由 已插入")
    print("     行数: %d" % len(t.split("\n")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
