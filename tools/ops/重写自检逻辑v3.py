# -*- coding: utf-8 -*-
"""重写 self_check 的判定逻辑（第三次改，前两版都被测试抓出问题）。

前两版的错误：
    v1: `elif (not stale) and last is False` —— 恢复通知永远发不出去
    v2: 状态 None 时直接 return —— 如果巡检从来没跑过（调度器死了），
        反而永远不告警，自监控形同虚设

v3 逻辑（四句话）：
    1. 刚启动的第一个巡检周期内（进程运行 < SCAN_STALE_SECONDS 且从没巡检过）
       → 只记录，不告警（避免重启后误报）
    2. 之前不是停摆、现在停摆 → 告警一次
    3. 之前停摆、现在好了 → 发恢复通知
    4. 状态没变化 → 只更新状态，不推送（不刷屏）
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

APP = Path(r"D:\deepseek文件区\github-it-monitor\app.py")

START = 'def self_check():\n'
END = '\n\ndef get_db_connection('

NEW_BODY = '''def self_check():
    """自监控：巡检停摆就告警（监控系统自己瞎了，必须有人知道）。

    为什么不能写在巡检里：
        巡检本身停了，那段代码根本不会执行 —— 必须由独立任务来判断。

    为什么不重复告警：
        _self_check_state 记住上次状态，只推「状态变化」：
            正常 → 停摆：推一次异常
            停摆 → 正常：推一次恢复
            持续停摆：不重复推（否则每 5 分钟刷屏，人会麻木）

    为什么允许「启动宽限」：
        进程刚重启、第一轮巡检还没跑时，last_scan_ts=0 会被判成停摆。
        给一个巡检周期（SCAN_STALE_SECONDS）的宽限，避免每次重启都误报；
        但如果过了宽限期仍然从没巡检过（= 调度器真的死了），照常告警。
    """
    stale, age = scan_is_stale()
    prev = _self_check_state["stale"]
    startup_grace = (
        prev is None
        and age == float("inf")
        and (time.time() - _PROCESS_START) < SCAN_STALE_SECONDS
    )

    if startup_grace:
        _self_check_state["stale"] = stale
        log.info("[自检] 启动后首个巡检周期内，暂不判定停摆")
        return

    if stale and prev is not True:
        _self_check_state["stale"] = True
        metric_set("scan_stale_flag", 1)
        mins = "从未成功巡检过" if age == float("inf") else "已 %.0f 秒未巡检" % age
        log.warning("[自检] 巡检疑似停摆：%s（阈值 %d 秒）", mins, SCAN_STALE_SECONDS)
        send_webhook_alert(
            "监控系统自检：定时巡检疑似停摆\\n%s\\n"
            "请检查：systemctl status it-monitor / journalctl -u it-monitor -n 50"
            % mins,
            prefix="⚠️【自检异常】")
    elif (not stale) and prev is True:
        _self_check_state["stale"] = False
        metric_set("scan_stale_flag", 0)
        log.info("[自检] 巡检已恢复（%.0f 秒前刚跑过）", age)
        send_webhook_alert("监控系统自检：巡检已恢复正常",
                           prefix="✅【自检恢复】")
    else:
        _self_check_state["stale"] = stale
'''


def main():
    t = APP.read_text(encoding="utf-8")
    i = t.find(START)
    if i < 0:
        raise SystemExit("找不到 self_check")
    j = t.find(END, i)
    if j < 0:
        raise SystemExit("找不到 self_check 的结尾（下一个 def）")
    t = t[:i] + NEW_BODY + t[j:]
    APP.write_text(t, encoding="utf-8")
    print("  ✅ self_check 已重写（v3：启动宽限 + 状态变化才推）")
    print("     app.py %d 行" % len(t.split("\n")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
