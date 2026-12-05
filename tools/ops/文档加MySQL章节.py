# -*- coding: utf-8 -*-
"""给 docs/多机成本汇总.md 加一节「MySQL 中心库」，并把本机的实际配置写进去。

为什么要写进文档：
    这套东西重装/换机器时要能照着重放一遍；
    而且「为什么是镜像不是替换」这个取舍，半年后会忘。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

DOC = Path(r"D:\deepseek文件区\manju\docs\多机成本汇总.md")

SECTION = """
---

## 六、MySQL 中心库（可选，2026-12-06 加）

### 为什么加这一层

SQLite 单文件在单机上够用，但多台机器的账分散在各自的 `.usage.db` 里。
想让「所有机器的账在一个地方用 SQL 查」，有两个选择：

| 方案 | 代价 | 结论 |
|---|---|---|
| 把 SQLite 全换成 MySQL | 每台机器都要装库；断网就没法记账；60+ 个测试要改 | ❌ 不做 |
| SQLite 照旧 + 镜像到 MySQL | 多一层写入；镜像失败要能降级 | ✅ 采用 |

**所以 MySQL 只是「汇总视图」**：本地 SQLite 仍是每台机器的事实源，
MySQL 里是「中心机器 + 所有上报机器」的合并数据，用来做报表和对账。

### 本机现状（这台已经装好了）

```
MySQL 8.0.45 便携版（ZIP 解压，不装服务、不写注册表）
  位置    D:\\mysql\\mysql-8.0.45\\bin\\mysqld.exe
  配置    D:\\mysql\\my.ini
  数据    D:\\mysql\\data\\
  监听    127.0.0.1:3306（只本机，不暴露局域网）
  库名    manju（表 calls / daily，字段与 SQLite 版一一对应）
  账号    manju / <见 D:\mysql\app-password.txt>（只有 SELECT/INSERT/UPDATE，故意不给 DELETE）
  root    空密码（仅本机开发用，要自己改）
  自启    启动文件夹快捷方式 → tools/launch/启动MySQL.bat
```

**为什么用便携版**：装 Windows 服务需要管理员权限，便携版解压即用，
进程以当前用户身份跑，数据全在 D 盘，不占系统盘。

> ⚠️ 路径必须全英文。之前放 `D:\\deepseek文件区\\_mysql\\` 时
> mysqld 报 `Can't create directory` / `Can't find error-message file`
> —— 它对非 ASCII 路径的 basedir/datadir 处理有问题。

### 本机 .env 配置

```ini
USAGE_MYSQL=1
USAGE_MYSQL_HOST=127.0.0.1
USAGE_MYSQL_PORT=3306
USAGE_MYSQL_USER=manju
USAGE_MYSQL_PASSWORD=<见 D:\mysql\app-password.txt>
USAGE_MYSQL_DB=manju

# 作为中心机器，必须配一个上报密钥，否则 /api/usage/report 会 403
SPEND_REPORT_KEY=<32 位随机串>
SPEND_NODE_NAME=DESKTOP-BIJNDT6
```

子机器（别的工作站）这样配：

```ini
SPEND_REPORT_URL=http://<中心机器IP>:8501
SPEND_REPORT_KEY=<和中心机器一致>
SPEND_NODE_NAME=家-台式
# 子机器不需要 USAGE_MYSQL
```

### 常用操作

```powershell
# 起 MySQL（已在跑会直接退出）
tools\\launch\\启动MySQL.bat

# 把本机 SQLite 历史账本同步进 MySQL（幂等，可重复跑）
python tools\\ops\\同步账本到MySQL.py

# 验证多机上报链路（会插入一条 test-node-ops 测试数据，验完自动清理）
python tools\\ops\\验证MySQL汇总链路.py
python tools\\ops\\清理MySQL测试数据.py

# 命令行查账
D:\\mysql\\mysql-8.0.45\\bin\\mysql.exe -u manju -p -D manju
```

### 几条常查的 SQL

```sql
-- 总共花了多少
SELECT COUNT(*) AS calls, ROUND(SUM(cost_micro)/1e6, 2) AS yuan FROM calls;

-- 按机器
SELECT node, COUNT(*) AS calls, ROUND(SUM(cost_micro)/1e6, 2) AS yuan
FROM calls GROUP BY node ORDER BY yuan DESC;

-- 按阶段（出图 / 出视频 / 配音 …）
SELECT stage, COUNT(*) AS calls, ROUND(SUM(cost_micro)/1e6, 2) AS yuan
FROM calls GROUP BY stage ORDER BY yuan DESC;

-- 最近 7 天
SELECT day, calls, ROUND(cost_micro/1e6, 2) AS yuan
FROM daily ORDER BY day DESC LIMIT 7;

-- 哪个模型最贵
SELECT provider, model, COUNT(*) AS calls,
       ROUND(SUM(cost_micro)/1e6, 2) AS yuan
FROM calls GROUP BY provider, model ORDER BY yuan DESC LIMIT 10;
```

### 镜像怎么保证不拖垮记账

- 写入点在 `core/usage_db.py`：`record()` 和 `report_remote()` 各一处
- 连接懒建、复用；**连不上一次后本进程不再重试**（`_MYSQL_FAILED`），
  避免每条账都卡 3 秒超时
- 所有异常都吞掉只打日志 —— 和现有的上报线程同一个容错原则：
  **记账/汇总不能拖垮跑任务**
- 去重：MySQL 侧 `(node, remote_id)` 唯一键 + `INSERT IGNORE`，
  网络重发不会记两遍（SQLite 那边本来就是 `INSERT OR IGNORE`）
- 健康状态：`usage_db.mysql_health()` 可看是否连得上、有多少行

### 备份

MySQL 的数据就是 `D:\\mysql\\data\\` 整个目录。
冷备份：停 mysqld 后拷走；热备份可用 `mysqldump`：

```powershell
D:\\mysql\\mysql-8.0.45\\bin\\mysqldump.exe -u manju -p manju > D:\\mysql\\manju-备份.sql
```
"""


def main():
    t = DOC.read_text(encoding="utf-8")
    if "MySQL 中心库" in t:
        print("  已有 MySQL 章节，跳过")
        return 0
    DOC.write_text(t.rstrip() + "\n" + SECTION, encoding="utf-8")
    print("  ✅ docs/多机成本汇总.md 加了「MySQL 中心库」一节（+%d 行）"
          % SECTION.count("\n"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
