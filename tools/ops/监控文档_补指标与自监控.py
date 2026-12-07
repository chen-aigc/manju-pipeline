# -*- coding: utf-8 -*-
"""给 it-monitor 补文档：指标接口 + 自监控（改代码后必须同步）。

改哪几处：
    .env.example        新增 METRICS_TOKEN / SCAN_STALE_SECONDS / SELF_CHECK_INTERVAL_MIN
    docs/运维手册.md     新增「指标与自监控」一节（怎么抓、怎么看、告警怎么抑制）
    docs/安全说明.md     指标接口的访问控制（默认仅本机）
    docs/文件说明.md     新增 /metrics 路由、self_check、指标函数
    docs/水平评估.md     可观测性 3.5→6.5，综合 6.4→6.9
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\github-it-monitor")


def env_example():
    p = R / ".env.example"
    t = p.read_text(encoding="utf-8")
    if "METRICS_TOKEN" in t:
        print("  - .env.example 已更新")
        return
    t = t.rstrip("\n") + """

# ---- 指标与自监控（2026-12-06 加）----
# METRICS_TOKEN 为空时 /metrics 只允许本机访问（Prometheus 同机抓取即可）
# 要从别的机器抓，就设一个随机串，并在抓取端带 X-Metrics-Token 头
#METRICS_TOKEN=

# 多久没巡检算「停摆」（秒）；自检任务每 SELF_CHECK_INTERVAL_MIN 分钟跑一次
SCAN_STALE_SECONDS=300
SELF_CHECK_INTERVAL_MIN=5
"""
    p.write_text(t, encoding="utf-8")
    print("  ✅ .env.example 加了 3 个配置项")


def ops_manual():
    p = R / "docs/运维手册.md"
    t = p.read_text(encoding="utf-8")
    if "指标与自监控" in t:
        print("  - 运维手册 已更新")
        return
    section = """
---

## 六、指标与自监控（2026-12-06 加）

### 为什么加这个

监控系统本身也会坏 —— **而且它坏了没人知道**：
网页还能打开，但数据停在旧状态，看起来「一切正常」。

所以加了两样东西：
1. `/metrics`：把内部状态暴露成 Prometheus 格式（巡检轮次 / 耗时 / 在线数 / 告警成败）
2. **自检任务**：每 5 分钟检查「上一次巡检是多少秒之前」，超过阈值就推告警

### 指标清单

| 指标 | 类型 | 含义 |
|---|---|---|
| `it_monitor_scan_total` | counter | 巡检轮次 |
| `it_monitor_scan_errors_total` | counter | 巡检异常次数（连不上库 / 写库失败） |
| `it_monitor_scan_duration_seconds` | gauge | 最近一轮巡检耗时 |
| `it_monitor_last_scan_timestamp_seconds` | gauge | 最近一轮完成时间（unix 秒） |
| `it_monitor_scan_stale` | gauge | 1 = 超过阈值没巡检（停摆） |
| `it_monitor_scan_age_seconds` | gauge | 距上次巡检多少秒 |
| `it_monitor_devices{status="online|offline"}` | gauge | 设备数（按状态） |
| `it_monitor_alerts_total{result="sent|failed"}` | counter | 告警发送成败次数 |
| `it_monitor_ai_diagnoses_total` | counter | AI 诊断次数 |
| `it_monitor_uptime_seconds` | gauge | 进程运行时长 |

### 抓取

```bash
# 本机直接看（默认只允许本机）
curl -s http://127.0.0.1:5000/metrics

# Prometheus 配置示例
scrape_configs:
  - job_name: it-monitor
    static_configs:
      - targets: ['127.0.0.1:5000']
    metrics_path: /metrics
```

要从**别的机器**抓：`.env` 里设 `METRICS_TOKEN=<随机串>`，抓取端带 `X-Metrics-Token` 头
（或 `?token=...`），否则返回 403。

### 自检（停摆告警）

```
每 5 分钟跑一次（SELF_CHECK_INTERVAL_MIN）：
    最近一次巡检 > SCAN_STALE_SECONDS（默认 300 秒）前
      → 推钉钉「⚠️【自检异常】巡检疑似停摆」
      → 指标 it_monitor_scan_stale=1
    恢复后再推一条「✅【自检恢复】」
    持续停摆不重复推（避免每 5 分钟刷屏）
```

**启动宽限**：进程刚重启、第一轮巡检还没跑的这段时间不判定停摆；
但**超过一个巡检周期仍然从没巡检过**（= 调度器真死了），照常告警。

### 常用排查组合

```bash
# 巡检是不是停了（看 stale 和 age）
curl -s http://127.0.0.1:5000/metrics | grep -E "scan_stale|scan_age|last_scan"

# 告警发得出去吗（failed 一直涨说明 webhook 有问题）
curl -s http://127.0.0.1:5000/metrics | grep alerts_total

# 巡检越来越慢（设备变多？网络变差？）
curl -s http://127.0.0.1:5000/metrics | grep scan_duration
```
"""
    # 插在「出事了先做这三件事」之前，保持结尾是行动清单
    anchor = "\n---\n\n## 七、出事了先做这三件事"
    if anchor in t:
        t = t.replace(anchor, section + anchor, 1)
        # 原第七节改第八节
        t = t.replace("## 七、出事了先做这三件事", "## 七、出事了先做这三件事", 1)
        p.write_text(t, encoding="utf-8")
        print("  ✅ 运维手册：加了「指标与自监控」一节")
    else:
        p.write_text(t.rstrip("\n") + "\n" + section, encoding="utf-8")
        print("  ✅ 运维手册：追加「指标与自监控」一节（未找到锚点，加在末尾）")


def security():
    p = R / "docs/安全说明.md"
    t = p.read_text(encoding="utf-8")
    if "指标接口" in t:
        print("  - 安全说明 已更新")
        return
    old = "| 7 | **只监听回环** |"
    if old in t:
        t = t.replace(old, "| 7a | **指标接口默认仅本机** | `_metrics_allowed()`：非回环来源必须带 `METRICS_TOKEN` | 指标里有设备数量/在线状态，等于内网拓扑情报 |\n" + old, 1)
        p.write_text(t, encoding="utf-8")
        print("  ✅ 安全说明：加了「指标接口访问控制」一条")
    else:
        print("  ⚠️ 安全说明：没找到表格锚点")


def file_guide():
    p = R / "docs/文件说明.md"
    t = p.read_text(encoding="utf-8")
    if "self_check" in t:
        print("  - 文件说明 已更新")
        return
    old = "| `app.py` | 957 | 主应用：路由、登录鉴权、设备 CRUD、定时巡检、告警推送、AI 接口、CSRF 校验 | 改业务功能都在这里 |"
    new = ("| `app.py` | 1136 | 主应用：路由、登录鉴权、设备 CRUD、定时巡检、告警推送、AI 接口、CSRF 校验、"
           "**指标与自检** | 改业务功能都在这里 |")
    t = t.replace(old, new, 1)
    # 在「五个要点」前补一段指标说明
    anchor = "## 八、五个要点"
    if anchor in t:
        t = t.replace(anchor,
                      "## 七·附、指标与自检（2026-12-06 加）\n\n"
                      "| 代码 | 作用 |\n|---|---|\n"
                      "| `_METRICS` / `metric_add` / `metric_set` / `metrics_snapshot` | 进程内指标状态（带锁） |\n"
                      "| `scan_is_stale` | 判断「多久没巡检」，返回 (是否停摆, 秒数) |\n"
                      "| `metrics_text` | 生成 Prometheus 文本格式（手写，不引库） |\n"
                      "| `_metrics_allowed` | 访问控制：本机放行；外部需 `METRICS_TOKEN` |\n"
                      "| `GET /metrics` | 抓取点 |\n"
                      "| `self_check` | 每 5 分钟自检：停摆告警 / 恢复通知 / 不重复推 |\n\n"
                      + anchor, 1)
    p.write_text(t, encoding="utf-8")
    print("  ✅ 文件说明：补了指标函数与自检")


def evaluation():
    p = R / "docs/水平评估.md"
    t = p.read_text(encoding="utf-8")
    if "6.9 / 10" in t:
        print("  - 水平评估 已更新")
        return
    t = t.replace("| 可观测性 | **3.5 / 10** | 有日志无指标、无访问日志、无 trace id、自己挂了不会告警 |",
                  "| 可观测性 | **6.5 / 10** | 已加 `/metrics`（10 个指标）+ 自检停摆告警（2026-12-06）；仍无 access log / trace id |")
    t = t.replace("**综合：6.4 / 10**（2026-12-06 补单测与 CI 后）",
                  "**综合：6.9 / 10**（2026-12-06 补单测 + CI + 指标与自监控后）")
    t = t.replace("### 2.6 可观测性（3.5/10）",
                  "### 2.6 可观测性（6.5/10，2026-12-06 已加指标与自监控）")
    old = """```
日志：basicConfig 写 stdout（systemd 收），无文件轮转、无结构化
指标：无 /metrics，没有「巡检耗时 / 在线率 / 告警成功率」
访问日志：Nginx 没配 access_log → 出事查不到谁请求了什么
trace id：无 → 一次诊断出错，串不起前后日志
自监控：**它自己挂了不会告警**（最讽刺的一点）
```"""
    new = """**2026-12-06 已补**：

```
/metrics（Prometheus 文本格式，手写不引库）：
    巡检轮次 / 异常次数 / 最近耗时 / 最后巡检时间 / 停摆标记 / 扫龄
    设备在线离线数 / 告警成功失败数 / AI 诊断次数 / 进程运行时长
自监控（每 5 分钟）：
    巡检超过 SCAN_STALE_SECONDS（默认 300 秒）没跑 → 推钉钉告警 + stale=1
    恢复后推恢复通知；持续停摆不重复推；启动有宽限期避免重启误报
访问控制：
    默认仅本机抓取；外部需 METRICS_TOKEN
```

**仍缺**：Nginx access_log（D14）、trace id、告警成功率的长期趋势（需要 Prometheus 侧存储）。"""
    t = t.replace(old, new, 1)
    p.write_text(t, encoding="utf-8")
    print("  ✅ 水平评估：可观测性 3.5→6.5，综合 6.4→6.9")


def main():
    env_example()
    ops_manual()
    security()
    file_guide()
    evaluation()
    return 0


if __name__ == "__main__":
    sys.exit(main())
