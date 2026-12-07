# -*- coding: utf-8 -*-
"""给 it-monitor 的告警加「重试 + 备用渠道 + 落盘补发」。

要解决的问题（告警渠道单点）：
    钉钉 webhook 一次抖动 → 这条告警永久丢失；
    如果钉钉整体挂了，监控系统就彻底静默 —— 而它存在的意义就是通知。

三层兜底：
    ① 主渠道重试（ALERT_RETRY_TIMES，默认 2 次，间隔 1s 递增）
    ② 备用渠道（FALLBACK_WEBHOOK，比如另一个钉钉群 / 飞书机器人）
    ③ 落盘队列（alerts_backlog.jsonl）+ 每 5 分钟补发任务
       都失败也不丢：写文件，等网络恢复后由 retry_backlog 补发

指标（新增）：
    it_monitor_alerts_total{result="sent"|"fallback"|"dropped"}
    it_monitor_alert_backlog_size
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

APP = Path(r"D:\deepseek文件区\github-it-monitor\app.py")

# ---------- 1) 配置项 ----------
OLD_CFG = 'WEBHOOK_URL = env("DINGTALK_WEBHOOK", "")\n'
NEW_CFG = '''WEBHOOK_URL = env("DINGTALK_WEBHOOK", "")
# 备用告警渠道（主渠道重试全失败时用；可为空）
FALLBACK_WEBHOOK = env("FALLBACK_WEBHOOK", "")
# 主渠道、备用渠道各重试几次（含首次共 1+N 次）
ALERT_RETRY_TIMES = int(env("ALERT_RETRY_TIMES", "2"))
# 告警落盘队列：两条渠道都失败时先存盘，等网络恢复补发，不丢告警
ALERT_BACKLOG_FILE = env("ALERT_BACKLOG_FILE",
                         os.path.join(BASE_DIR, "alerts_backlog.jsonl"))
ALERT_BACKLOG_MAX = int(env("ALERT_BACKLOG_MAX", "500"))
'''

# ---------- 2) 新实现 ----------
OLD_FUNC = '''def send_webhook_alert(msg, prefix="🚨【网络告警】"):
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

NEW_FUNC = '''def _post_webhook_once(url, text, timeout=3):
    """发一次 webhook。返回 (成功?, 错误说明)。"""
    if not url:
        return False, "未配置"
    try:
        resp = requests.post(url, json={"msgtype": "text",
                                        "text": {"content": text}}, timeout=timeout)
        if resp.status_code >= 400:
            return False, "HTTP %d" % resp.status_code
        return True, ""
    except requests.RequestException as exc:
        return False, str(exc)


def _post_webhook_with_retry(url, text):
    """主渠道：失败重试 ALERT_RETRY_TIMES 次（1s 递增退避）。

    为什么重试间隔这么短：告警的价值在「1 分钟内到」，等太久就没意义了；
    而且它跑在巡检线程里，等太久会拖慢下一轮巡检。
    """
    last_err = ""
    for attempt in range(ALERT_RETRY_TIMES + 1):
        ok, err = _post_webhook_once(url, text)
        if ok:
            if attempt:
                metric_add("alerts_retried_total")
                log.info("告警第 %d 次重试成功", attempt)
            return True
        last_err = err
        if attempt < ALERT_RETRY_TIMES:
            time.sleep(min(1.0 * (attempt + 1), 3.0))
    return False, last_err


def _backlog_append(text):
    """两条渠道都失败：写盘，等网络恢复补发（带条数上限，防止无限膨胀）。"""
    try:
        path = Path(ALERT_BACKLOG_FILE)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": time.time(), "text": text},
                               ensure_ascii=False) + "\\n")
        # 超过上限就裁掉最老的
        lines = path.read_text(encoding="utf-8").splitlines()
        if len(lines) > ALERT_BACKLOG_MAX:
            path.write_text("\\n".join(lines[-ALERT_BACKLOG_MAX:]) + "\\n",
                            encoding="utf-8")
        metric_set("alert_backlog_size", len(lines))
        return True
    except OSError as exc:
        log.error("告警落盘失败（这条告警会丢）：%s", exc)
        return False


def retry_backlog():
    """补发落盘队列（每 5 分钟一次）。成功一条删一条。"""
    path = Path(ALERT_BACKLOG_FILE)
    if not path.exists():
        return 0
    try:
        items = [l for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    except OSError:
        return 0
    if not items:
        return 0

    remain = []
    sent = 0
    for line in items:
        try:
            data = json.loads(line)
        except ValueError:
            continue          # 坏行直接丢，别卡住整个队列
        ok, _err = _post_webhook_once(WEBHOOK_URL, data.get("text", ""))
        if not ok and FALLBACK_WEBHOOK:
            ok, _err = _post_webhook_once(FALLBACK_WEBHOOK, data.get("text", ""))
        if ok:
            sent += 1
        else:
            remain.append(line)

    try:
        if remain:
            path.write_text("\\n".join(remain) + "\\n", encoding="utf-8")
        else:
            path.unlink(missing_ok=True)
    except OSError as exc:
        log.warning("补发队列回写失败：%s", exc)
    metric_set("alert_backlog_size", len(remain))
    if sent:
        log.info("告警补发成功 %d 条，剩余 %d 条", sent, len(remain))
    return sent


def send_webhook_alert(msg, prefix="🚨【网络告警】"):
    """发告警，三层兜底，返回是否「至少送达一处」。

    为什么不能只发一次：
        钉钉 webhook 抖动一次，这条告警就永久丢了 ——
        而「设备离线」这种告警丢了，等于监控失效。
    """
    text = prefix + "\\n" + msg

    if not WEBHOOK_URL and not FALLBACK_WEBHOOK:
        metric_add("alerts_failed_total")
        log.error("两个告警渠道都没配（DINGTALK_WEBHOOK / FALLBACK_WEBHOOK），"
                  "告警落盘等待补发：%s", msg[:80])
        _backlog_append(text)
        return False

    # ① 主渠道（带重试）
    if WEBHOOK_URL:
        ok = _post_webhook_with_retry(WEBHOOK_URL, text)
        if ok:
            metric_add("alerts_sent_total")
            return True

    # ② 备用渠道
    if FALLBACK_WEBHOOK:
        ok, err = _post_webhook_once(FALLBACK_WEBHOOK, text)
        if ok:
            metric_add("alerts_fallback_total")
            log.warning("主渠道失败，已通过备用渠道送达：%s", msg[:60])
            return True
        log.warning("备用渠道也失败：%s", err)

    # ③ 都失败：落盘 + 记 dropped 指标（有人看指标就能发现）
    metric_add("alerts_failed_total")
    metric_add("alerts_dropped_total")
    queued = _backlog_append(text)
    log.error("告警发送失败%s：%s", "（已落盘等待补发）" if queued else "", msg[:80])
    return False'''


def main():
    t = APP.read_text(encoding="utf-8")

    if "FALLBACK_WEBHOOK" in t:
        print("  - 配置已存在，跳过配置替换")
    else:
        if t.count(OLD_CFG) != 1:
            raise SystemExit("配置锚点异常：%d" % t.count(OLD_CFG))
        t = t.replace(OLD_CFG, NEW_CFG, 1)
        print("  ✅ 配置：FALLBACK_WEBHOOK / ALERT_RETRY_TIMES / 落盘队列")

    if "_post_webhook_once" in t:
        print("  - 函数已存在，跳过")
    else:
        if t.count(OLD_FUNC) != 1:
            raise SystemExit("函数锚点异常：%d" % t.count(OLD_FUNC))
        t = t.replace(OLD_FUNC, NEW_FUNC, 1)
        print("  ✅ 告警：重试 + 备用渠道 + 落盘补发")

    # 需要 json 模块
    if "\nimport json\n" not in t:
        t = t.replace("import os\n", "import json\nimport os\n", 1)
        print("  ✅ 补 import json")

    # 补发任务注册
    if "retry_backlog" not in t.split("scheduler.add_job")[-1] if "scheduler.add_job" in t else False:
        pass
    old_job = '''        scheduler.add_job(func=self_check, trigger="interval",
                          minutes=SELF_CHECK_INTERVAL_MIN, id="self_check",
                          max_instances=1, coalesce=True)'''
    new_job = old_job + '''
        # 补发落盘告警：网络恢复后把积压的告警发出去
        scheduler.add_job(func=retry_backlog, trigger="interval",
                          minutes=5, id="alert_backlog",
                          max_instances=1, coalesce=True)'''
    if "id=\"alert_backlog\"" not in t:
        if old_job not in t:
            raise SystemExit("自检任务锚点异常")
        t = t.replace(old_job, new_job, 1)
        print("  ✅ 调度：每 5 分钟补发落盘告警")

    APP.write_text(t, encoding="utf-8")
    print("     app.py %d 行" % len(t.split("\n")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
