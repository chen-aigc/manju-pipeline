# -*- coding: utf-8 -*-
"""第 2 步：把指标埋进巡检 / 告警 / AI 诊断，并加自检任务。

埋点：
    run_ping_scan   → scan_total、scan_errors_total、duration、last_scan_ts、设备在线/离线数
    send_webhook_alert → alerts_sent_total / alerts_failed_total（并返回 bool 供调用方判断）
    ai_diagnose     → ai_diagnoses_total

自检（新增 self_check 函数 + 调度任务）：
    超过 SCAN_STALE_SECONDS 没巡检 → stale=1 + warning + 推告警；
    恢复后推一条「已恢复」；同一状态不重复推（避免每 5 分钟刷屏）。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

APP = Path(r"D:\deepseek文件区\github-it-monitor\app.py")


def replace_once(text, old, new, label):
    if old not in text:
        print("  ⚠️ 未匹配（跳过）：%s" % label)
        return text
    if text.count(old) > 1:
        raise SystemExit("锚点不唯一：%s" % label)
    print("  ✅ %s" % label)
    return text.replace(old, new, 1)


def main():
    t = APP.read_text(encoding="utf-8")

    # ---------- 1) send_webhook_alert 记成功/失败，并返回是否成功 ----------
    old_alert = '''def send_webhook_alert(msg):
    if not WEBHOOK_URL:
        return
    data = {"msgtype": "text", "text": {"content": "🚨【网络告警】\\n" + msg}}
    try:
        requests.post(WEBHOOK_URL, json=data, timeout=3)
    except requests.RequestException as exc:
        log.warning("钉钉告警发送失败：%s", exc)'''
    new_alert = '''def send_webhook_alert(msg, prefix="🚨【网络告警】"):
    """发钉钉告警。返回是否成功（失败会记指标 + 日志，由调用方决定要不要重试）。

    为什么要返回值：原来吞掉异常只打日志，调用方完全不知道发没发出去 ——
    告警丢了没人知道，这在「监控系统自己出问题」时最致命。
    """
    if not WEBHOOK_URL:
        metric_add("alerts_failed_total")
        log.warning("未配置 DINGTALK_WEBHOOK，告警未发送：%s", msg[:80])
        return False
    data = {"msgtype": "text", "text": {"content": prefix + "\\n" + msg}}
    try:
        resp = requests.post(WEBHOOK_URL, json=data, timeout=3)
        if resp.status_code >= 400:
            raise requests.RequestException("HTTP %d" % resp.status_code)
        metric_add("alerts_sent_total")
        return True
    except requests.RequestException as exc:
        metric_add("alerts_failed_total")
        log.warning("钉钉告警发送失败：%s", exc)
        return False'''
    t = replace_once(t, old_alert, new_alert, "send_webhook_alert 记指标并返回 bool")

    # ---------- 2) run_ping_scan 埋点 ----------
    old_scan_head = '''def run_ping_scan():
    t0 = time.time()
    try:
        conn = get_db_connection()
    except Exception as exc:  # noqa: BLE001
        log.error("巡检无法连接数据库：%s", exc)
        return'''
    new_scan_head = '''def run_ping_scan():
    t0 = time.time()
    metric_add("scan_total")
    try:
        conn = get_db_connection()
    except Exception as exc:  # noqa: BLE001
        metric_add("scan_errors_total")
        log.error("巡检无法连接数据库：%s", exc)
        return'''
    t = replace_once(t, old_scan_head, new_scan_head, "run_ping_scan 计数 + 错误计数")

    old_scan_tail = '''    for msg in offline_alerts:
        send_webhook_alert(msg)

    log.info("巡检完成：%d 台设备，用时 %.1fs", len(devices), time.time() - t0)'''
    new_scan_tail = '''    for msg in offline_alerts:
        send_webhook_alert(msg)

    # 指标：耗时 / 最后巡检时间 / 设备在线离线数
    online = sum(1 for s in status_map.values() if s == "在线")
    metric_set("scan_duration_seconds", time.time() - t0)
    metric_set("last_scan_ts", time.time())
    metric_set("devices_online", online)
    metric_set("devices_offline", len(status_map) - online)

    log.info("巡检完成：%d 台设备（在线 %d / 离线 %d），用时 %.1fs",
             len(devices), online, len(status_map) - online, time.time() - t0)'''
    t = replace_once(t, old_scan_tail, new_scan_tail, "run_ping_scan 记耗时/最后时间/设备数")

    # 巡检写库失败也要计错误
    old_db_fail = '''    except Exception as exc:  # noqa: BLE001
        log.error("巡检结果写库失败：%s", exc)
        return'''
    new_db_fail = '''    except Exception as exc:  # noqa: BLE001
        metric_add("scan_errors_total")
        log.error("巡检结果写库失败：%s", exc)
        return'''
    t = replace_once(t, old_db_fail, new_db_fail, "巡检写库失败计错误")

    # ---------- 3) AI 诊断计数 ----------
    old_ai = '''    try:
        save_diagnosis(raw[:2000], result["content"], result["model"], masked)'''
    new_ai = '''    metric_add("ai_diagnoses_total")
    try:
        save_diagnosis(raw[:2000], result["content"], result["model"], masked)'''
    t = replace_once(t, old_ai, new_ai, "AI 诊断计数")

    # ---------- 4) 自检函数（放在 run_ping_scan 之后） ----------
    selfcheck = '''

def self_check():
    """自监控：巡检停摆就告警（监控系统自己瞎了，必须有人知道）。

    为什么不用「每轮巡检里判断」：
        巡检本身停了，那段代码根本不会执行 —— 必须由独立任务来判断。
    重复告警抑制：
        _self_check_state 记住上次状态，只有变化时才推，避免每 5 分钟刷屏。
    """
    stale, age = scan_is_stale()
    last = _self_check_state["stale"]

    if stale and last is not True:
        _self_check_state["stale"] = True
        mins = "从未成功巡检过" if age == float("inf") else "已 %.0f 秒未巡检" % age
        log.warning("[自检] 巡检疑似停摆：%s（阈值 %d 秒）", mins, SCAN_STALE_SECONDS)
        send_webhook_alert(
            "监控系统自检：定时巡检疑似停摆\\n%s\\n"
            "请检查：systemctl status it-monitor / journalctl -u it-monitor -n 50"
            % mins,
            prefix="⚠️【自检异常】")
        metric_set("scan_stale_flag", 1)
    elif (not stale) and last is False:
        _self_check_state["stale"] = False
        log.info("[自检] 巡检已恢复（%.0f 秒前刚跑过）", age)
        send_webhook_alert("监控系统自检：巡检已恢复正常",
                           prefix="✅【自检恢复】")
        metric_set("scan_stale_flag", 0)
    elif last is None:
        _self_check_state["stale"] = stale

'''
    anchor_scan_end = '    log.info("巡检完成：%d 台设备（在线 %d / 离线 %d），用时 %.1fs",\n             len(devices), online, len(status_map) - online, time.time() - t0)\n'
    if "def self_check()" not in t:
        t = t.replace(anchor_scan_end, anchor_scan_end + selfcheck, 1)
        print("  ✅ 新增 self_check()（停摆检测 + 恢复通知 + 不刷屏）")

    # ---------- 5) 调度任务里加自检 ----------
    old_sched = '''        scheduler.add_job(func=build_daily_digest, trigger="cron",
                          hour=2, minute=30, id="ai_digest",
                          max_instances=1, coalesce=True)'''
    new_sched = '''        scheduler.add_job(func=build_daily_digest, trigger="cron",
                          hour=2, minute=30, id="ai_digest",
                          max_instances=1, coalesce=True)
        # 自监控：每 5 分钟看一次「巡检有没有停摆」
        scheduler.add_job(func=self_check, trigger="interval",
                          minutes=SELF_CHECK_INTERVAL_MIN, id="self_check",
                          max_instances=1, coalesce=True)'''
    t = replace_once(t, old_sched, new_sched, "调度里注册自检任务")

    APP.write_text(t, encoding="utf-8")
    print("  ✅ app.py 行数: %d" % len(t.split("\n")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
