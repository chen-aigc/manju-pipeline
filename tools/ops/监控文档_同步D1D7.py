# -*- coding: utf-8 -*-
"""同步 D1/D7 的文档（缺陷清单 / 安全说明 / 运维手册 / 水平评估 / README）。

必须同步的原因：
    · 缺陷清单是「还剩什么没修」的行动依据，修完不划掉就会重复排查
    · 运维手册要写「初始密码在哪拿、首次登录会强制改密」，
      否则运维第一次部署会被 403 拦住却不知道原因
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\github-it-monitor")


def defects():
    p = R / "docs/缺陷清单.md"
    t = p.read_text(encoding="utf-8")
    t = t.replace("### D1 · 默认管理员密码是 `admin123`，且没有强制改密",
                  "### D1 · 默认管理员密码是 `admin123`，且没有强制改密 ✅ 已修（2026-12-06）")
    t = t.replace("工时：2~3 小时（要动 app.py 初始化 + 登录流程 + 前端跳转）",
                  "工时：2~3 小时（要动 app.py 初始化 + 登录流程 + 前端跳转）\n"
                  "**已修**：无 `INIT_ADMIN_PASSWORD` 时随机生成 16 位密码写 `.admin_password`(0600)；\n"
                  "首次登录 `must_change=1`，除改密/登出/健康/指标外接口全 403；改密后自动清除。")
    t = t.replace("### D7 · deploy.sh 没有 `set -e`",
                  "### D7 · deploy.sh 没有 `set -e` ✅ 已修（2026-12-06）")
    t = t.replace("工时：20 分钟",
                  "工时：20 分钟 → **已修**：加 `set -euo pipefail`，并把 14 处「预期可能失败」的\n"
                  "命令改成 if 块或 `|| true`（否则允许失败的语句会反过来中止发布）", 1)
    p.write_text(t, encoding="utf-8")
    print("  ✅ 缺陷清单：D1、D7 标记已修")


def ops_manual():
    p = R / "docs/运维手册.md"
    t = p.read_text(encoding="utf-8")
    if "初始密码" in t:
        print("  - 运维手册 已更新")
        return
    section = """
---

## 七、部署后第一次登录（2026-12-06 起强制改密）

```
1. 服务第一次启动时：
   配了 INIT_ADMIN_PASSWORD → 用它
   没配 → 随机生成 16 位密码，写在 /www/wwwroot/.admin_password（权限 0600）
         journalctl -u it-monitor | grep 初始管理员密码   能看到路径

2. 用这个密码登录后：
   除「改密 / 登出 / 健康检查 / 指标」外的接口全部返回 403
   前端会强制弹出「修改安全密码」框（关不掉）
   改完自动退出，用新密码重新登录

3. 为什么这么设计：
   老版本默认密码是 admin123 —— 忘改就等于后台裸奔。
   随机密码 + 强制改密，是让「忘记配置」不再导致弱口令。
```

**兼容老部署**：`sys_config` 里没有 `must_change` 时视为 0，不会把现有系统锁死。
如果线上还在用 `admin123`，升级后能照常登录，但**建议立刻在后台改密**。

"""
    anchor = "\n---\n\n## 七、出事了先做这三件事"
    if anchor in t:
        t = t.replace(anchor, section + anchor, 1)
        p.write_text(t, encoding="utf-8")
        print("  ✅ 运维手册：加了「部署后第一次登录」")
    else:
        print("  ⚠️ 运维手册：锚点未匹配")


def security():
    p = R / "docs/安全说明.md"
    t = p.read_text(encoding="utf-8")
    if "初始密码随机" in t:
        print("  - 安全说明 已更新")
        return
    t = t.replace("| 1 | **会话密钥随机化** |",
                  "| 1a | **初始密码随机化 + 强制改密** | `_generate_initial_password()`：无 `INIT_ADMIN_PASSWORD` 时随机生成，写 0600 文件；首次登录 403 拦截直至改密 | 默认密码 `admin123` = 忘改就裸奔 |\n| 1 | **会话密钥随机化** |", 1)
    # 已知风险表里 admin123 那条改成已解决
    t = t.replace("| **`INIT_ADMIN_PASSWORD` 有默认值** | 初始化时用 `admin123` | 忘改就是弱口令 | 首次登录强制改密（已做提示，未强制） |",
                  "| ~~`INIT_ADMIN_PASSWORD` 默认 admin123~~ | **已修（2026-12-06）** | — | 随机生成 + 首次登录强制改密 |")
    p.write_text(t, encoding="utf-8")
    print("  ✅ 安全说明：补「初始密码随机化」并划掉旧风险")


def evaluation():
    p = R / "docs/水平评估.md"
    t = p.read_text(encoding="utf-8")
    if "初始密码随机化" in t:
        print("  - 水平评估 已更新")
        return
    t = t.replace("| 安全 | **5 / 10** | 8 项措施到位，但 HTTP、默认密码、Key 明文三个硬伤 |",
                  "| 安全 | **6.5 / 10** | 9 项措施（含**初始密码随机化 + 强制改密**）；仍是 HTTP、Key 明文两个硬伤 |")
    t = t.replace("**综合：7.1 / 10**", "**综合：7.3 / 10**")
    t = t.replace("| **D1** |", "| ~~**D1**~~ 已修 |", 1) if "| **D1** |" in t else t
    t = t.replace("**三个硬伤**：\n```\n默认密码 admin123（忘改 = 后台裸奔）\nHTTP（登录密码明文过公网）\nMySQL 5.7 已 EOL\n```",
                  "**两个硬伤（2026-12-06 修掉一个）**：\n```\n~~默认密码 admin123~~ → 已改为「随机生成 + 首次登录强制改密」\nHTTP（登录密码明文过公网）\nMySQL 5.7 已 EOL\n```")
    p.write_text(t, encoding="utf-8")
    print("  ✅ 水平评估：安全 5→6.5，综合 7.1→7.3")


def main():
    defects()
    ops_manual()
    security()
    evaluation()
    return 0


if __name__ == "__main__":
    sys.exit(main())
