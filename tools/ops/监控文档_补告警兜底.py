# -*- coding: utf-8 -*-
"""给 it-monitor 补文档：告警兜底（重试 / 备用渠道 / 落盘补发）。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\github-it-monitor")


def env_example():
    p = R / ".env.example"
    t = p.read_text(encoding="utf-8")
    if "FALLBACK_WEBHOOK" in t:
        print("  - .env.example 已更新")
        return
    t = t.rstrip("\n") + """

# ---- 告警兜底（2026-12-06 加）----
# 备选渠道：主渠道重试全失败时用（比如另一个钉钉群 / 飞书机器人）
#FALLBACK_WEBHOOK=
# 主渠道重试次数（含首次共 1+N 次）
ALERT_RETRY_TIMES=2
# 两条渠道都失败时，告警落盘等网络恢复补发（每 5 分钟自动补发一次）
ALERT_BACKLOG_MAX=500
"""
    p.write_text(t, encoding="utf-8")
    print("  ✅ .env.example 加了告警兜底配置")


def ops_manual():
    p = R / "docs/运维手册.md"
    t = p.read_text(encoding="utf-8")
    if "告警兜底" in t:
        print("  - 运维手册 已更新")
        return
    section = """
### 告警兜底（2026-12-06 加）

**问题**：钉钉 webhook 抖动一次，这条告警就永久丢了；
如果钉钉整体挂了，监控系统就彻底静默 —— 而它存在的意义就是通知。

```
① 主渠道重试     DINGTALK_WEBHOOK 失败重试 ALERT_RETRY_TIMES 次（默认 2，1s 递增退避）
② 备用渠道       FALLBACK_WEBHOOK（可配另一个群/飞书机器人）
③ 落盘补发       两条都失败 → 写 alerts_backlog.jsonl（上限 ALERT_BACKLOG_MAX=500）
                 每 5 分钟自动补发一次；全部补发成功则删除队列文件
```

指标里能看到兜底有没有生效：

```bash
curl -s http://127.0.0.1:5000/metrics | grep alerts_total
# result="sent"      主渠道直接成功
# result="fallback"  走了备用渠道（说明主渠道有问题）
# result="failed"    两条都失败（已落盘）
curl -s http://127.0.0.1:5000/metrics | grep backlog
# it_monitor_alert_backlog_size 积压条数，长期 >0 说明渠道一直不通
```

**注意**：落盘队列在 `alerts_backlog.jsonl`（已在 .gitignore），
如果积压一直不降，先查 `journalctl -u it-monitor | grep 告警`。
"""
    anchor = "\n### 自检（停摆告警）"
    if anchor in t:
        t = t.replace(anchor, section + anchor, 1)
        p.write_text(t, encoding="utf-8")
        print("  ✅ 运维手册：加了「告警兜底」小节")
    else:
        print("  ⚠️ 运维手册：没找到自检小节锚点，跳过")


def file_guide():
    p = R / "docs/文件说明.md"
    t = p.read_text(encoding="utf-8")
    if "send_webhook_alert" in t and "三层兜底" in t:
        print("  - 文件说明 已更新")
        return
    old = "| `self_check` | 每 5 分钟自检：停摆告警 / 恢复通知 / 不重复推 |"
    new = ("| `self_check` | 每 5 分钟自检：停摆告警 / 恢复通知 / 不重复推 |\n"
           "| `send_webhook_alert` / `_post_webhook_once` / `_post_webhook_with_retry` | 告警三层兜底：重试 → 备用渠道 → 落盘 |\n"
           "| `_backlog_append` / `retry_backlog` | 落盘队列（alerts_backlog.jsonl）+ 每 5 分钟补发 |")
    if old in t:
        t = t.replace(old, new, 1)
        p.write_text(t, encoding="utf-8")
        print("  ✅ 文件说明：补了告警兜底函数")
    else:
        print("  ⚠️ 文件说明：没找到 self_check 行")


def evaluation():
    p = R / "docs/水平评估.md"
    t = p.read_text(encoding="utf-8")
    if "告警三层兜底" in t:
        print("  - 水平评估 已更新")
        return
    t = t.replace(
        "| 可观测性 | **6.5 / 10** | 已加 `/metrics`（10 个指标）+ 自检停摆告警（2026-12-06）；仍无 access log / trace id |",
        "| 可观测性 | **7 / 10** | `/metrics`（10 组指标）+ 自检停摆告警 + **告警三层兜底**（重试/备用/落盘补发）；仍无 access log / trace id |")
    t = t.replace("**综合：6.9 / 10**", "**综合：7.1 / 10**")
    t = t.replace("**仍缺**：Nginx access_log（D14）、trace id、告警成功率的长期趋势（需要 Prometheus 侧存储）。",
                  "**告警可靠性（2026-12-06 补）**：主渠道重试 → 备用渠道 → 落盘补发（每 5 分钟），\n"
                  "告警不会再因为钉钉抖动而静默丢失；积压条数有指标可看。\n\n"
                  "**仍缺**：Nginx access_log（D14）、trace id、告警成功率的长期趋势（需要 Prometheus 侧存储）。")
    p.write_text(t, encoding="utf-8")
    print("  ✅ 水平评估：可观测性 6.5→7，综合 6.9→7.1")


def main():
    env_example()
    ops_manual()
    file_guide()
    evaluation()
    return 0


if __name__ == "__main__":
    sys.exit(main())
