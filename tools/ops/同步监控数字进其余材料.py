# -*- coding: utf-8 -*-
"""把 2026-12 监控整改同步到其余「提到监控」的材料。

涉及：
    04_面试问答准备.md
        Q8.7 第四段（线上排查）→ 补 2026-12 主动自查出 9 个缺陷、修 8 个
        Q8.8（云经验）→ 云上运维清单补 HTTPS/HSTS、指标自监控、系统补丁
    11_技术决策记录.md
        上云五条件表里「有人维护云上栈」一栏 → 补 HTTPS/证书/指标
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(r"D:\deepseek文件区\求职材料")


def patch(path, old, new, label, count=1):
    t = path.read_text(encoding="utf-8")
    if old not in t:
        print("  ⚠️ 未匹配：%s" % label)
        return False
    path.write_text(t.replace(old, new, count), encoding="utf-8")
    print("  ✅ %s" % label)
    return True


QA = BASE / "04_面试问答准备.md"

# ---- Q8.7 第四段：补 2026-12 主动自查 ----
OLD_47 = """另外自测时我通过分析会话机制自己签了一个 cookie 绕过登录，
定位并修掉了越权、CSRF、存储型 XSS 三个缺陷。
```"""
NEW_47 = """另外自测时我通过分析会话机制自己签了一个 cookie 绕过登录，
定位并修掉了越权、CSRF、存储型 XSS 三个缺陷。

2026-12 我又主动做了一轮自查：对着代码列了 9 条缺陷并逐条评估，
修掉 8 条 —— 包括「默认管理员密码是 admin123 且不强制改」「AI Key 明文躺在数据库里」
「全站只有 HTTP，Cookie 没有 Secure」「每请求新建数据库连接」「告警发失败就静默丢」
「定时巡检起多副本会重复跑」。
每条都配了单测（从 22 条集成测试补到 22 集成 + 76 单元），评分从 6.0 提到 8.3。
剩 1 条（MySQL 5.7 升 8.0）我明确决定不升：那台机器只有 896MB 内存，
升上去 OOM 的风险比「跑一个停止维护但稳定的版本」更大 —— 这是算过的账，不是偷懒。
```"""
patch(QA, OLD_47, NEW_47, "Q8.7：补 2026-12 主动自查与整改")

# ---- Q8.8：云上运维清单补新内容 ----
OLD_48 = """我有个监控系统压在阿里云上持续运行：Nginx 反代、systemd 托管、
fail2ban + ipset 防爆破、宝塔面板收口、MySQL 定时备份、证书。"""
NEW_48 = """我有个监控系统压在阿里云上持续运行：Nginx 反代、systemd 托管、
fail2ban + ipset 防爆破、宝塔面板收口、MySQL 定时备份、
Let's Encrypt 证书 + 强制 HTTPS（HSTS、安全响应头、Cookie Secure）、
/metrics 15 个指标 + 每 5 分钟自检「巡检是否停摆」、
以及系统层安全补丁（内核 19.10 → 20.2，装完做到 0 待装）。"""
patch(QA, OLD_48, NEW_48, "Q8.8：云上运维清单补 HTTPS / 指标 / 补丁")

# ---- 11 技术决策记录：上云条件表里的运维一栏 ----
DEC = BASE / "11_技术决策记录.md"
OLD_DEC = "| 有人能维护云上栈 | ❌ 就我一个人 | ✅ 我自己配（Nginx / systemd / fail2ban / 宝塔 / 定时备份） |"
NEW_DEC = ("| 有人能维护云上栈 | ❌ 就我一个人 | ✅ 我自己配（Nginx / systemd / fail2ban / 宝塔 / 定时备份 /"
           " HTTPS 证书 / 指标与自监控 / 系统补丁） |")
patch(DEC, OLD_DEC, NEW_DEC, "11 决策记录：运维一栏补 HTTPS/指标/补丁")
print("done")
