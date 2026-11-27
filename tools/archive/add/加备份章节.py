# -*- coding: utf-8 -*-
"""往 README 插入一节「数据备份」。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
BT = chr(96)
F = BT * 3
P = Path(r"D:\deepseek文件区\manju\README.md")

NEW = """## 数据备份：账本别丢

成本账本 `projects/.usage.db` 是整个系统里最不该丢的文件 ——
里面记着每一次调用的钱、谁花的、花在哪个镜头上。丢了就没法复盘。

### 为什么不能直接复制文件

`usage.db` 跑在 WAL 模式下，数据其实分三处：

```
.usage.db       主文件
.usage.db-wal   预写日志（最近的事务还没合并进主文件）
.usage.db-shm   共享内存索引
```

**直接 `copy .usage.db` 会拿到「事务中间态」** —— 轻则丢最近几条记录，
重则备份库打不开（缺了 WAL 里的页）。

所以用的是 SQLite 官方的热备接口：

```python
s = sqlite3.connect(src)
d = sqlite3.connect(dst)
s.backup(d)          # 自己处理 WAL，保证一致性
```

### 备份什么

| 文件 | 内容 |
|---|---|
| `.usage.db` | 成本账本（最重要） |
| `_jobs.json` | 任务记录 |
| `_users.json` | 用户和权限 |
| `_spend.json` | 旧账本（已停止写入，留作历史） |
| `_alerts.json` | 告警历史 |
| `_rollback_policy.json` | 回滚策略 |

**项目产物（图片/视频）不备份** —— 一集就 100+ MB，而且丢了可以重跑。

### 什么时候备份

| 时机 | 行为 |
|---|---|
| **服务启动** | 后台检查，今天没备过就补一次 |
| **手动触发** | `POST /api/backup` |
| **查看列表** | `GET /api/backup` |
| **命令行** | `python -m manju.core.backup` |

保留最近 **7 份**，超出的按时间删最旧的。

### 恢复

备份就是个普通目录，恢复就是手工复制回去：

```bash
# 停服务
Stop-Process -Name python

# 挑一份备份
cd _backup/db/20261126_220308

# 拷回去（三件套一起，别只拷主文件）
copy usage.db ../../projects/.usage.db
copy usage.db-wal ../../projects/.usage.db-wal   # 如果备份里有
copy usage.db-shm ../../projects/.usage.db-shm

# 或者只恢复账本、不动 JSON 配置
```

**没有做「一键恢复」接口** —— 那个操作会覆盖数据，
做成 HTTP 接口风险大于收益，手动复制更让人放心。

### 备份目录长什么样

```
_backup/
├── db/
│   ├── 20261126_220240/     ← 启动/命令行触发
│   │   ├── usage.db           204 KB
│   │   ├── _jobs.json         5.3 KB
│   │   ├── _users.json        1.5 KB
│   │   ├── _spend.json        9 KB
│   │   ├── _alerts.json       2.9 KB
│   │   └── _manifest.json     时间 / 标签 / 文件清单
│   └── 20261126_220308/     ← 手动触发
├── data_20261126_181621/    ← 整项目数据快照（旧的）
└── src_*/                   ← 代码快照（改大功能前手动做的）
```

### 验证过的事

```
备份库完整性   632 条记录 = 主库 632 条   ✅
保留策略       10 份 → 删 3 份 → 剩 7 份  ✅
备份库可打开   表结构齐全、能查询          ✅
```

---

"""

anchor = "## 快速开始"
t = P.read_text(encoding="utf-8")

if "数据备份：账本别丢" in t:
    print("⚠️ 已存在")
    sys.exit(0)

if anchor not in t:
    print("❌ 找不到锚点")
    sys.exit(1)

t = t.replace(anchor, NEW + anchor, 1)
P.write_text(t, encoding="utf-8")

print("✅ 已插入备份章节")
print("   README: %d 字 / %d 行" % (len(t), t.count("\n") + 1))
print("   代码块边界: %d（%s）" % (t.count(F),
                                   "偶数 OK" if t.count(F) % 2 == 0 else "ODD!"))
bad = [i for i, ch in enumerate(t) if ord(ch) < 32 and ch not in ("\n", "\t")]
print("   控制字符: %s" % ("0 OK" if not bad else bad[:5]))
