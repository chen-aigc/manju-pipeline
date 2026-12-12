# -*- coding: utf-8 -*-
"""外部门控脚本：检查服务心跳与任务失败，出问题发飞书。

为什么必须是「外部」脚本：
    进程自己死了写不了心跳，也发不了「我死了」的通知。
    这个脚本要放到 Windows 计划任务 / cron / 另一台机器上跑，才真正有意义。

用法：
    # 检查一次（适合计划任务，每 5 分钟跑一次）
    python tools\\ops\\监控看门狗.py

    # 持续守护（本机常驻，30 秒检查一次）
    python tools\\ops\\监控看门狗.py --loop

退出码：默认 0（检查完成即成功，异常通过日志/飞书表达）；
        加 --strict 则 1 = 发现异常（给上层脚本判断用）
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def _recent_failed_jobs(max_age_sec=1800):
    """从 JobManager 的持久化文件里找最近失败的任务。"""
    try:
        from manju.web.jobs import STATE_FILE  # type: ignore[attr-defined]
        p = Path(STATE_FILE)
    except Exception:  # noqa: BLE001
        p = ROOT / "projects" / "_jobs.json"
    if not p.exists():
        return []
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return []
    jobs = raw if isinstance(raw, list) else (raw.get("jobs") or [])
    now = time.time()
    failed = []
    for j in jobs:
        if str(j.get("status")) != "failed":
            continue
        ts = float(j.get("finished_ts") or j.get("created_ts") or 0)
        if now - ts <= max_age_sec:
            failed.append(j)
    return failed


def check_once(stale_after=180, max_fail_age=1800):
    """检查一次：心跳 + 最近失败任务。返回 (ok, 消息列表)。"""
    from manju.core import watchdog

    msgs = []
    ok = True

    r = watchdog.check_and_alert(stale_after=stale_after)
    st = r.get("status") or {}

    # 跳变检测：掉线 / 恢复各记一次，恢复时报「离线了多久」
    tr = watchdog.track_transition(bool(st.get("alive")))
    if tr.get("transition") == "recovered":
        msgs.append("✅ 服务已恢复：离线约 %d 秒" % int(tr.get("down_seconds") or 0))
        try:
            from manju import notify as _notify

            _notify.send("✅ 服务已恢复",
                         "漫剧管线服务恢复在线（离线约 %d 秒）" % int(tr.get("down_seconds") or 0),
                         "info")
        except Exception:  # noqa: BLE001
            pass
    elif tr.get("transition") == "offline":
        msgs.append("⚠️ 服务刚掉线")

    if r.get("alerted"):
        ok = False
        msgs.append("服务心跳超时：age=%s 秒（已发告警 sent=%s）" % (st.get("age"), r.get("sent")))
    elif not st.get("alive"):
        ok = False
        msgs.append("服务心跳异常：%s（age=%s 秒）" % (st.get("reason"), st.get("age")))
    else:
        msgs.append("服务正常：心跳 age=%s 秒，运行中任务 %s 个" % (st.get("age"), st.get("jobs_running")))

    failed = _recent_failed_jobs(max_fail_age)
    if failed:
        msgs.append("最近 %d 秒内有 %d 个任务失败：%s" % (
            max_fail_age, len(failed), "、".join(str(j.get("id")) for j in failed[:5])))
        # 任务失败不算「服务离线」，退出码仍为 0；但会打印出来（并已由 core/alerting 发过告警）
    return ok, msgs


def main(argv=None):
    ap = argparse.ArgumentParser(description="服务看门狗（心跳 + 失败任务）")
    ap.add_argument("--loop", action="store_true", help="常驻循环检查")
    ap.add_argument("--interval", type=int, default=30, help="循环间隔秒")
    ap.add_argument("--stale-after", type=int, default=180, help="心跳超时阈值秒")
    ap.add_argument("--strict", action="store_true",
                    help="发现异常时返回退出码 1（默认返回 0，异常靠日志/飞书表达）")
    ap.add_argument("--max-fail-age", type=int, default=1800, help="失败任务回溯秒数")
    args = ap.parse_args(argv)

    while True:
        ok, msgs = check_once(args.stale_after, args.max_fail_age)
        stamp = time.strftime("%H:%M:%S")
        for m in msgs:
            print("[%s] %s" % (stamp, m), flush=True)
        if not args.loop:
            # 默认 0：计划任务里「返回 1」会被当成任务失败，容易误判；
            # 真正的告警已经通过日志 + 飞书发出去了。需要脚本层面信号用 --strict。
            if args.strict:
                return 0 if ok else 1
            return 0
        time.sleep(max(5, args.interval))


if __name__ == "__main__":
    sys.exit(main())
