# -*- coding: utf-8 -*-
"""同步 D5/D6/D8 的文档状态（这一轮把代码层缺陷清空）。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\github-it-monitor")


def defects():
    p = R / "docs/缺陷清单.md"
    t = p.read_text(encoding="utf-8")
    t = t.replace("### D5 · 定时任务在进程内，多副本会重复巡检",
                  "### D5 · 定时任务在进程内，多副本会重复巡检 ✅ 已修（2026-12-06）")
    t = t.replace("工时：1~2 小时\n",
                  "工时：1~2 小时 → **已修**：巡检前抢 MySQL 咨询锁 "
                  "`GET_LOCK('it_monitor_scan', 0)`，拿不到就跳过本轮（记 `scan_skipped_total`）；"
                  "拿不到锁说明别的实例在跑，不写库也不告警\n", 1)
    t = t.replace("### D6 · 告警没有去重/抑制，且发送失败不重试 ⚠️ 部分已修（2026-12-06）",
                  "### D6 · 告警没有去重/抑制，且发送失败不重试 ✅ 已修（2026-12-06）")
    t = t.replace("  · 设备网络抖动频繁上下线 → 群里反复刷屏，人会麻木，等于告警失效  ← ⬜ 未修：尚无冷却/聚合",
                  "  · 设备网络抖动频繁上下线 → 群里反复刷屏，人会麻木，等于告警失效  ← ✅ 已修：同一设备 "
                  "ALERT_COOLDOWN_SECONDS（默认 600 秒）内只推一次；恢复在线也推一条恢复通知")
    t = t.replace("### D8 · 每请求新建 MySQL 连接，无连接池、无重连",
                  "### D8 · 每请求新建 MySQL 连接，无连接池、无重连 ✅ 已修（2026-12-06）")
    t = t.replace("工时：2 小时（改 get_db_connection 一处，但要回归全部接口）",
                  "工时：2 小时（改 get_db_connection 一处，但要回归全部接口）\n"
                  "**已修**：`get_db_connection()` 改为线程本地复用 + `ping(reconnect=True)`；\n"
                  "`close()` 变成「归还」不真断（调用方代码零改动）；断连自动重建并记 `db_reconnects_total`。\n"
                  "注意：线程本地复用只在单进程多线程下安全，多进程要用真正的连接池。")
    p.write_text(t, encoding="utf-8")
    print("  ✅ 缺陷清单：D5/D6/D8 已修")


def ops_manual():
    p = R / "docs/运维手册.md"
    t = p.read_text(encoding="utf-8")
    if "多实例" in t:
        print("  - 运维手册 已更新")
        return
    section = """
---

## 十、多实例与连接（D5/D8，2026-12-06）

**现在可以起多副本了吗？** — 巡检不会重复了，但**不推荐**：

```
· 巡检已经加 MySQL 咨询锁（GET_LOCK('it_monitor_scan', 0)）：
  同一时刻只有一个实例在巡检，其它实例记 scan_skipped_total 后跳过
· 但会话是内存态（Flask session 用 Cookie 签名，本身无共享状态）
· 定时摘要 build_daily_digest 没有加锁，多副本仍可能重复跑
结论：多副本「不会把库写坏」，但摘要任务可能需要手工停掉多余实例的调度
      （ENABLE_SCHEDULER=0 起副本）
```

**连接行为**：

```
get_db_connection() 在进程内复用连接（每线程一条），close() 只是归还
数据库重启后，下一次取连接会 ping 失败 → 自动重连（指标 db_reconnects_total）
```

相关指标：

```bash
curl -s http://127.0.0.1:5000/metrics | grep -E "scan_skipped|db_reconnects|alerts_suppressed"
```
"""
    p.write_text(t.rstrip("\n") + "\n" + section, encoding="utf-8")
    print("  ✅ 运维手册：加「多实例与连接」")


def file_guide():
    p = R / "docs/文件说明.md"
    t = p.read_text(encoding="utf-8")
    if "_acquire_scan_lock" in t:
        print("  - 文件说明 已更新")
        return
    old = "| `self_check` | 每 5 分钟自检：停摆告警 / 恢复通知 / 不重复推 |"
    new = ("| `self_check` | 每 5 分钟自检：停摆告警 / 恢复通知 / 不重复推 |\n"
           "| `_acquire_scan_lock` / `_release_scan_lock` | 巡检抢 MySQL 咨询锁（多副本防重复） |\n"
           "| `_PooledConnection` / `get_db_connection` | 线程本地连接复用 + 断连自动重连 |\n"
           "| `_alert_state` | 每设备上次告警时间（冷却用） |")
    if old in t:
        t = t.replace(old, new, 1)
        p.write_text(t, encoding="utf-8")
        print("  ✅ 文件说明：补锁与连接复用函数")
    else:
        print("  ⚠️ 文件说明：锚点未匹配")


def evaluation():
    p = R / "docs/水平评估.md"
    t = p.read_text(encoding="utf-8")
    if "**7.8 / 10**" in t:
        print("  - 水平评估 已更新")
        return
    t = t.replace("| 性能与扩展 | **4 / 10** | 每请求新建连接、进程内定时任务、单实例，扩不了 |",
                  "| 性能与扩展 | **6 / 10** | 连接复用 + 断连重连、巡检有分布式锁（可起副本）；仍单实例、无真连接池 |")
    t = t.replace("**综合：7.5 / 10**", "**综合：7.8 / 10**")
    t = t.replace("（2026-12-06：单测 70 条 + CI + 指标自监控 + 告警兜底 + 默认密码/Key 整改后）",
                  "（2026-12-06：单测 76 条 + CI + 指标自监控 + 告警兜底/冷却 + 默认密码/Key 整改 + 巡检锁/连接复用后）")
    p.write_text(t, encoding="utf-8")
    print("  ✅ 水平评估：性能扩展 4→6，综合 7.5→7.8")


def main():
    defects()
    ops_manual()
    file_guide()
    evaluation()
    return 0


if __name__ == "__main__":
    sys.exit(main())
