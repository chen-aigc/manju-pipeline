# -*- coding: utf-8 -*-
"""往 README 插入「多机成本汇总」章节。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
F = chr(96) * 3
P = Path(r"D:\deepseek文件区\manju\README.md")

NEW = """## 多机成本汇总：一台机器记总账

多台机器各跑各的任务时，钱记在各自的 `usage.db` 里，画账的时候合不起来。
最初想过几个方案，都不合适：

| 方案 | 问题 |
|---|---|
| 每台都装一份、定期导出 Excel 手工合 | 靠人记得导出，容易漏 |
| 全部任务都在一台跑，其他机器开浏览器 | 那台机器要同时跑出图和响应请求，会卡 |
| 上 PostgreSQL 做中心库 | 为了几万条成本记录装一套数据库服务，过度设计 |
| SQLite 放共享盘 | SQLite 官方明确说不要放网络文件系统，会锁坏 |

最后做的是**最轻的那一档**：中心机器只留一个 SQLite，子机器记完账顺手 POST 一条过去。

```
机器 B / C（子）                    机器 A（中心，只跑 DB）
  record()                              POST /api/usage/report
     ↓                                        ↓
  写本地 usage.db                        report_remote()
     ↓                                        ↓
  入队（后台线程） ───────────────────→   写中心 usage.db
                                              ↓
                                        前端「按机器」表
```

### 四个必须处理的点

**1. 重复记账**

网络抖动会让同一条记录发两次，账就翻倍。

解法：子机器给每条记录生成 `uuid` 当 `remote_id`，中心用
`UNIQUE(node, remote_id)` 索引 + `INSERT OR IGNORE` 去重。
实测重发同一个批次：第一次 `inserted: 2`，第二次 `inserted: 0, skipped: 2`。

**2. 上报不能拖垮主流程**

记账是副作用，失败了也不能让出图中断。

解法：`record()` 写完本地就返回，把记录丢进队列；
后台 daemon 线程负责发送，失败就放回队头，指数退避重试（最长 30 秒）。
队列上限 2000 条，超了丢最老的——宁可少记几笔，也不能把内存撑爆。

**3. 老库加列的顺序**

给已有的 `calls` 表加 `node` / `remote_id` 两列时踩了个坑：
如果把 `CREATE INDEX ... ON calls(node)` 写在 `SCHEMA` 里，
老库还没有 node 列，`executescript` 执行到那行就抛 `no such column`，
整个建连流程中断，后面的 `ALTER TABLE` 永远跑不到——
结果就是每次访问都报「no such column: node」。

解法：**先加列，再建索引**，迁移语句单独放 `MIGRATE_SQL`，
在 `ALTER TABLE` 之后执行。

**4. 上报接口的鉴权**

子机器没有登录态，让它带 token 不现实。

解法：这个接口走 `SPEND_REPORT_KEY` 请求头校验，
接口内部自己比对；不配 key 就允许内网直接上报（默认单机模式够用）。
它单独在白名单里，不占 RBAC 权限位。

### 前端能看到的

「用量」页多了一张「按机器」表：

| 机器 | 调用 | 出图 | 视频时长 | tokens | 花费 | 占比 |
|---|---|---|---|---|---|---|
| DESKTOP-XXX | 33 | 12 | 84.0s | 87,300 | ¥537.3922 | 99.3% |
| 笔记本B | 2 | 1 | 4.0s | 0 | ¥4.2200 | 0.7% |

顶部还有一行上报状态：开了显示「● 正在上报 到 http://… · 队列已清空」，
没开显示「○ 单机模式」并提示怎么配。

### 配置

在**子机器**的 `.env` 里加：

```bash
SPEND_REPORT_URL=http://192.168.0.102:8501
SPEND_NODE_NAME=笔记本B
# 中心如果配了密钥，这里要一致
SPEND_REPORT_KEY=
```

中心机器什么都不用配——它只提供服务端接口。

**端到端验证**（`tools/测上报链路.py`）：模拟一台子机器用独立的临时账本记两笔，
中心从 33 条变成 35 条、金额 +¥4.2200，`by_node` 里正确出现「模拟子机器B」，
而子机器自己的账本里只有那两笔孤立的记录——两边数据没有互相污染。

---

"""

anchor = "## 快速开始"
t = P.read_text(encoding="utf-8")

if "多机成本汇总" in t:
    print("⚠️ 已存在")
    sys.exit(0)

if anchor not in t:
    print("❌ 找不到锚点")
    sys.exit(1)

t = t.replace(anchor, NEW + anchor, 1)
P.write_text(t, encoding="utf-8")

print("✅ 已插入")
print("   README: %d 字 / %d 行" % (len(t), t.count("\n") + 1))
print("   代码块边界: %d（%s）" % (t.count(F),
                                   "偶数 OK" if t.count(F) % 2 == 0 else "ODD!"))
bad = [i for i, ch in enumerate(t) if ord(ch) < 32 and ch not in ("\n", "\t")]
print("   控制字符: %s" % ("0 OK" if not bad else bad[:5]))
print()
print("=== 章节 ===")
for line in t.split("\n"):
    if line.startswith("## "):
        print("  " + line)
