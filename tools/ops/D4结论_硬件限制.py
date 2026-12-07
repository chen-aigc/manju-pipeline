# -*- coding: utf-8 -*-
"""D4 结论修正：这台 896MB 的 ECS 不适合升 MySQL 8.0（硬件限制，非技术能力问题）。

2026-12-07 02:08 预检实测数据：
    Mem total 896MB / used 563MB / available 332MB
    Swap  2048MB / 已用 291MB
    磁盘 /dev/vda3 30G / 已用 11G (39%)
    PyMySQL 1.0.2（驱动版本够，8.0 的 caching_sha2_password 支持没问题）

判断：
    1. 双实例并行方案直接否决 —— 只剩 332MB 可用，再起一个 mysqld 必然 OOM。
    2. 原地升级 8.0 风险也高：8.0 的 performance_schema + 默认 buffer pool 比 5.7 重，
       896MB 上跑起来大概率要把 innodb_buffer_pool_size 压到 128M、
       关掉 performance_schema 才勉强，属于「勉强能跑」而不是「该这么用」。
    3. 结论：D4 从「待升级」改成「风险接受 + 给替代路径」，
       并把它写进水平评估的诚实清单。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\github-it-monitor")

BLOCK = """
### D4 执行结论（2026-12-07 02:08 预检后）

**结论：这台机器上不做升级。** 不是做不了，是不该做 —— 硬件不够。

```
预检实测：
  内存    total 896MB / used 563MB / available 332MB
  Swap    2048MB（已用 291MB，说明内存已经紧张）
  磁盘    30G / 已用 11G（39%）
  PyMySQL 1.0.2（驱动够新，8.0 的 caching_sha2_password 支持没问题）
```

两条路都堵：

| 方案 | 结论 |
|---|---|
| 双实例并行（新建 8.0 在 3307，验证后切换） | ❌ 只剩 332MB，再起一个 mysqld 必 OOM。**这是最安全的方案，但硬件不允许** |
| 原地升级（5.7 → 8.0） | ⚠️ 8.0 的 performance_schema 和默认 buffer pool 比 5.7 重；896MB 上要压到 128M buffer pool + 关 performance_schema 才勉强，属于「能跑」不是「该这么用」 |

### 替代方案（按性价比排序）

```
① 不升，接受风险（当前选择）
   · 3306 只监听本机（已确认应用走 127.0.0.1），不对外暴露
   · 系统层安全补丁已打完（D19）
   · 记录在案：MySQL 5.7 无官方补丁，属于「已知可接受风险」
   · 触发重评的条件：换 2C4G 及以上实例，或迁云数据库

② 迁阿里云 RDS MySQL 8.0（最省心的长期方案）
   · 补丁、备份、主从都由云厂商管
   · 成本：入门规格约 ¥60~100/月
   · 迁移：mysqldump 导出 → RDS 导入 → .env 改 DB_HOST → 重启验证
   · 这一步在现有 896MB ECS 上完全可行（不用在本机跑 8.0）

③ 换实例时顺手升 8.0
   · 买新 ECS（2C4G）→ 装 8.0 → 导数据 → 切 DNS/内网地址
   · 比在旧机器上原地升级安全得多
```

### 这件事的工程意义

```
「升级到受支持的版本」是对的，但**升级的收益必须大于风险**。
在 896MB 的机器上强行升 8.0，最可能的结果是：
    升级当天顺利 → 某天流量稍高 → OOM killer 杀掉 mysqld → 监控系统连带挂掉
这比「跑一个 EOL 但稳定的 5.7」更糟。

正确动作不是「硬上」，而是**把风险显式记录 + 给出触发重评的条件**。
```

"""


def defects():
    p = R / "docs/缺陷清单.md"
    t = p.read_text(encoding="utf-8")
    t = t.replace("### D4 · MySQL 5.7 已 EOL（无安全补丁） ⚠️ 方案与预检已备（需停机窗口）",
                  "### D4 · MySQL 5.7 已 EOL（无安全补丁） ⚠️ 已评估：本机硬件不适合，改为风险接受 + 替代路径")
    t = t.replace("**升级必须在服务器上人工执行**，AI 无法代劳。",
                  "**升级必须在服务器上人工执行**，AI 无法代劳。\n" + BLOCK)
    p.write_text(t, encoding="utf-8")
    print("  ✅ 缺陷清单：D4 补执行结论（硬件限制 + 三条替代方案）")


def evaluation():
    p = R / "docs/水平评估.md"
    t = p.read_text(encoding="utf-8")
    t = t.replace("| **系统安全补丁** |",
                  "| **MySQL 5.7 EOL** | 已评估：896MB 内存不允许双实例，原地升级风险高 | **不升是对的**：升级收益 < OOM 风险 | 换 2C4G 实例或迁 RDS 时再升（见缺陷清单 D4 结论） |\n| **系统安全补丁** |", 1)
    p.write_text(t, encoding="utf-8")
    print("  ✅ 水平评估：把 MySQL 的决定写进风险表（含判断依据）")


def main():
    defects()
    evaluation()
    return 0


if __name__ == "__main__":
    sys.exit(main())
