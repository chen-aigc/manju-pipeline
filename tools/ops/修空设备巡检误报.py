# -*- coding: utf-8 -*-
"""修一个指标埋点的边界 bug：没有设备时巡检不更新 last_scan_ts。

问题（自己模拟跑出来的）：
    run_ping_scan 里 `if not devices: return` 在埋点之前就返回了，
    所以「一台设备都没配」的实例，last_scan_ts 永远是 0
    → 自检每 5 分钟都会判定「巡检停摆」并推告警 → 假告警。

    这类 bug 单测不容易发现（测试里都给了设备），
    是我手动模拟「空设备巡检」时看到的 —— 说明**交付前要跑一遍真实场景**。

修法：没有设备也算「巡检完成」，照样更新耗时和时间戳（设备数置 0）。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

APP = Path(r"D:\deepseek文件区\github-it-monitor\app.py")

OLD = """    if not devices:
        return"""
NEW = """    if not devices:
        # 一台设备都没配也要算「跑完一轮」：更新时间戳，
        # 否则自检会一直判定「停摆」并推假告警（踩过，见 commit 记录）
        metric_set("scan_duration_seconds", time.time() - t0)
        metric_set("last_scan_ts", time.time())
        metric_set("devices_online", 0)
        metric_set("devices_offline", 0)
        log.info("巡检完成：0 台设备（未配置设备）")
        return"""


def main():
    t = APP.read_text(encoding="utf-8")
    if OLD not in t:
        raise SystemExit("找不到「没有设备」的早返回，代码结构变了")
    if t.count(OLD) > 1:
        raise SystemExit("锚点不唯一")
    APP.write_text(t.replace(OLD, NEW, 1), encoding="utf-8")
    print("  ✅ 空设备巡检也会更新 last_scan_ts（不再误报停摆）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
