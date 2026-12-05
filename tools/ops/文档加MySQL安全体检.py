# -*- coding: utf-8 -*-
"""把 MySQL 安全体检结果写进文档（含体检表与加固前后对比）。

为什么要写：
    1) 换机器/重装时照着做一遍就是「安全加固 checklist」
    2) 面试问「你这套东西安全上做过什么」时有实物
    3) 把「为什么不开 require_secure_transport」「为什么 DB 只监听回环」这类
       决定留下来，避免半年后又纠结一遍
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

DOC = Path(r"D:\deepseek文件区\manju\docs\多机成本汇总.md")

SECTION = """
### MySQL 安全体检（2026-12-06 做的一轮）

#### 体检发现的 6 个问题（全部已修）

| # | 问题 | 风险 | 修法 |
|---|---|---|---|
| 1 | root 空密码 | 本机任何进程都能拿最高权限 | 随机 24 位密码，存 `D:\\mysql\\root-password.txt`（仅当前用户可读） |
| 2 | **33060 端口监听 0.0.0.0** | MySQL X Protocol 暴露到局域网 | my.ini 加 `mysqlx=0` |
| 3 | `.env` ACL 过松 | `Authenticated Users` 可写、`Users` 可读 —— 里面有 API key | icacls 收紧到 只当前用户 / SYSTEM / Administrators |
| 4 | `D:\\mysql\\data` 继承 D 盘宽松 ACL | 本机其它用户可读账本 | 去掉继承，只留当前用户 |
| 5 | 应用密码硬编码在仓库/文档里 | 密码进了 git 历史 | 轮换成随机串，只放 `.env` + `D:\\mysql\\app-password.txt` |
| 6 | `secure_file_priv` 未限制、`log_bin` 开着 | root 可读写任意路径 / 磁盘多一份可读数据 | 限定到 `D:\\mysql\\secure-files\\`、关掉 binlog |

#### 加固后的实测结果

```
端口        3306 → 只监听 127.0.0.1（33060 已消失）
账号        root / manju 全部有密码（caching_sha2_password，70 字符哈希）
            无匿名账号、无 host='%' 远程账号
应用账号    只有 SELECT/INSERT/UPDATE on manju.*
            DELETE 实测被拒：ERROR 1142 command denied ✅
空密码登录  实测被拒：ERROR 1045 ✅
local_infile OFF        （防 LOAD DATA 读本地文件）
secure_file_priv        D:\\mysql\\secure-files\\
general_log OFF         （不记录明文 SQL）
log_bin OFF
have_ssl YES            （自带证书，回环连接够用）
```

#### 几条有意的取舍

- **不开 `require_secure_transport`**：只监听回环，TLS 保护的是本机进程间流量，
  收益极低；真开了还要给 PyMySQL 配 CA，容易配错导致连不上。
- **不开 `skip_name_resolve`**：开了之后 `127.0.0.1` 不再映射到 `localhost` 账号，
  `root@localhost` 反而连不上（这次真踩到了）。
- **多机上报走 HTTP 8501，不走 MySQL 3306**：
  别的机器只需要能访问中心机器的 Web 端口，MySQL 永远只对本机开放。

#### 怎么复现这套加固

```powershell
# 一键体检 + 加固（幂等，可以反复跑）
python tools\\ops\\MySQL安全加固.py
python tools\\ops\\MySQL安全收尾_ACL与清密码.py
```

#### 备份与密码

```
root 密码      D:\\mysql\\root-password.txt   （icacls 限定当前用户）
应用密码       D:\\mysql\\app-password.txt     + .env 的 USAGE_MYSQL_PASSWORD
数据目录       D:\\mysql\\data\\（整个目录拷走即备份）
热备份         mysqldump -u root -p manju > D:\\mysql\\manju-备份.sql
```

> ⚠️ 旧密码曾出现在 git 历史里（已轮换失效）。如果你把这个仓库推到了公开地方，
> 请确认 `.env` 从未被提交（`.gitignore` 里已排除，推送前钩子也会拦）。
"""


def main():
    t = DOC.read_text(encoding="utf-8")
    if "MySQL 安全体检" in t:
        print("  已有安全体检章节")
        return 0
    DOC.write_text(t.rstrip() + "\n" + SECTION, encoding="utf-8")
    print("  ✅ docs/多机成本汇总.md 加了「MySQL 安全体检」一节（+%d 行）"
          % SECTION.count("\n"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
