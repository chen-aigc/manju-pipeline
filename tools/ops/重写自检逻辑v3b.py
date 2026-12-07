# -*- coding: utf-8 -*-
"""第 4 次改 self_check：按行区间替换（前几次都是锚点找错）。

这次不再猜「结尾锚点」，而是：
    找到 `def self_check():` 的行号 → 往下找到下一个顶格 `def ` → 用它当结尾。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

APP = Path(r"D:\deepseek文件区\github-it-monitor\app.py")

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
        进程刚重启、第一轮巡检还没跑时 last_scan_ts=0 会被判成停摆。
        给一个巡检周期的宽限，避免每次重启都误报；
        但过了宽限期仍然从没巡检过（= 调度器真死了），照常告警。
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
    lines = APP.read_text(encoding="utf-8").split("\n")
    start = next(i for i, l in enumerate(lines) if l.startswith("def self_check():"))
    end = next(i for i in range(start + 1, len(lines))
               if lines[i].startswith("def "))
    old_len = end - start
    new_lines = lines[:start] + NEW_BODY.rstrip("\n").split("\n") + [""] + lines[end:]
    APP.write_text("\n".join(new_lines), encoding="utf-8")
    print("  ✅ self_check 已替换：第 %d-%d 行（%d 行）→ %d 行"
          % (start + 1, end, old_len, len(NEW_BODY.split("\n"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
