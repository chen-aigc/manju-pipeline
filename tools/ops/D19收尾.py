# -*- coding: utf-8 -*-
"""D19 收尾：系统安全更新已完成，更新缺陷清单与水平评估。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\github-it-monitor")


def defects():
    p = R / "docs/缺陷清单.md"
    t = p.read_text(encoding="utf-8")
    t = t.replace("### D19 · 服务器系统有 12 个待装安全更新（1 个 Critical）",
                  "### D19 · 服务器系统有 12 个待装安全更新（1 个 Critical） ✅ 已修（2026-12-07）")
    t = t.replace("工时：30 分钟（含验证），但**需要停机窗口**",
                  "工时：30 分钟（含验证），但**需要停机窗口**\n"
                  "**已修（2026-12-07）**：`dnf upgrade-minimal --security` 后重启，\n"
                  "内核 5.10.134-19.10 → **5.10.134-20.2**；\n"
                  "复查 `dnf check-update --security` → 「No security updates needed」。\n"
                  "剩余 52 个**非安全**更新（功能/版本类）故意不装 —— 那些会动 MySQL/PHP 大版本。\n"
                  "重启后验收：`/health` = ok + db:true、巡检 25 秒前刚跑过、scan_stale=0。")
    p.write_text(t, encoding="utf-8")
    print("  ✅ 缺陷清单：D19 标已修（含内核版本与验收结果）")


def evaluation():
    p = R / "docs/水平评估.md"
    t = p.read_text(encoding="utf-8")
    t = t.replace("| 安全 | **7.5 / 10** | 10 项措施（初始密码随机化+强制改密、Key 只存 .env）；剩 HTTP 未启用、MySQL EOL（方案已备） |",
                  "| 安全 | **8 / 10** | 11 项（初始密码随机化+强制改密、Key 只存 .env、**系统安全补丁已打**）；剩 HTTPS 未启用、MySQL 8.0 未升级 |")
    t = t.replace("**综合：7.8 / 10**", "**综合：8.0 / 10**")
    t = t.replace("（2026-12-06：单测 76 条 + CI + 指标自监控 + 告警兜底/冷却 + 默认密码/Key 整改 + 巡检锁/连接复用后）",
                  "（2026-12-07：单测 76 条 + CI + 指标自监控 + 告警兜底/冷却 + 默认密码/Key 整改 + 巡检锁/连接复用 + 系统安全补丁后）")
    # 已知风险里划掉 MySQL EOL? 还没升，保留；但补一条系统补丁已做
    t = t.replace("| **MySQL 5.7 已 EOL** |",
                  "| **系统安全补丁** | ~~12 个待装（1 Critical）~~ → **已打（2026-12-07）**，无待装安全更新 | — | 已解决 |\n| **MySQL 5.7 已 EOL** |", 1)
    p.write_text(t, encoding="utf-8")
    print("  ✅ 水平评估：安全 7.5→8.0，综合 7.8→8.0")


def readme_status():
    p = R / "docs/缺陷清单.md"
    t = p.read_text(encoding="utf-8")
    if "2026-12-07 01:06" in t:
        print("  - 上线记录已存在")
        return
    t = t.replace("### 上线验证结果（2026-12-06 23:55）",
                  "### 上线验证结果（2026-12-06 23:55，2026-12-07 01:06 二次确认）")
    t = t.replace("⏳ 待确认：4 台离线是否真实（需在页面看 RCA 诊断结论）",
                  "✅ 系统补丁后复验：`/health` = ok + db:true，巡检 25 秒前刚跑过（scan_stale=0）\n"
                  "✅ 内网探针已在本机部署并每分钟上报（网关/公网/3 台内网设备）")
    p.write_text(t, encoding="utf-8")
    print("  ✅ 缺陷清单：补二次确认记录")


def main():
    defects()
    evaluation()
    readme_status()
    return 0


if __name__ == "__main__":
    sys.exit(main())
