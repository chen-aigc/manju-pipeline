# -*- coding: utf-8 -*-
"""给运维手册补「D19 系统安全更新：执行步骤与验收」（含新脚本引用）。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

DOC = Path(r"D:\deepseek文件区\github-it-monitor\docs\运维手册.md")

SECTION = """
### D19 执行步骤（2026-12-07 补）

**先打快照**（阿里云控制台 → 实例 → 快照），这是唯一能 100% 回滚的手段。

```bash
# 0. 记录升级前状态（升级后对比用）
uname -r > /root/pre-upgrade.txt
mysql --version >> /root/pre-upgrade.txt
systemctl is-active it-monitor mysqld nginx >> /root/pre-upgrade.txt
df -h / >> /root/pre-upgrade.txt

# 1. 看清单（只读）
dnf check-update --security

# 2. 只装安全更新（不要用 dnf update —— 那会升大版本）
dnf upgrade-minimal --security -y

# 3. 重启（内核/glibc 更新必须重启才生效）
reboot
```

**重启后跑验收脚本**（只读，全绿才算过）：

```bash
bash /www/wwwroot/deploy/post_upgrade_check.sh
```

它检查八项：系统/内核版本、剩余安全更新、四个服务状态与自启、
应用 `/health`、指标与巡检是否恢复、nginx 配置、磁盘（/boot 是否被旧内核占满）、
近 2 分钟日志有无 ERROR。任一不过返回非 0。

### 常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| 重启后网站 502 | nginx 起来了但 app 没起来 | `systemctl status it-monitor`；多半是 `.env` 或依赖问题 |
| 重启后 MySQL 连不上 | mysqld 没自启 | `systemctl enable --now mysqld` |
| 重启后宝塔面板打不开 | bt 服务没自启 | `systemctl start bt` |
| `/boot` 满了 | 旧内核堆积 | `dnf remove --oldinstallonly --setopt installonly_limit=2 kernel` |
| 巡检 `scan_total` 不涨 | 定时任务没恢复 | 看日志有无 APScheduler 报错；必要时重启服务 |
| 升级后 `dnf` 还提示有更新 | 部分更新需要重启后才可装（内核相关） | 再跑一次 `dnf upgrade-minimal --security` |

**不要做的事**：
```
· 不要在业务高峰执行（重启必然中断 1~2 分钟）
· 不要 dnf update / yum update（会升 MySQL、PHP 等大版本）
· 不要跳过快照（升级 glibc 出问题只有快照能救）
```
"""


def main():
    t = DOC.read_text(encoding="utf-8")
    if "post_upgrade_check.sh" in t:
        print("  - 已有 D19 执行步骤")
        return 0
    # 插到「系统安全更新」那节后面（那一节以「重启后确认 MySQL 也起来了」结尾）
    anchor = "systemctl status mysqld\n```\n"
    if anchor in t:
        t = t.replace(anchor, anchor + SECTION, 1)
        print("  ✅ 运维手册：补 D19 执行步骤与验收")
    else:
        t = t.rstrip("\n") + "\n\n## 十三、系统安全更新（D19 执行）\n" + SECTION
        print("  ✅ 运维手册：追加 D19 执行步骤")
    DOC.write_text(t, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
