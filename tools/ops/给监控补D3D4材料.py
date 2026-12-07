# -*- coding: utf-8 -*-
"""D2/D3 配套：nginx HTTPS 模板 + MySQL 8.0 升级手册（D4）。

D2 的代码改完了（Key 只存 .env），但 D3/D4 有一半在服务器上：
    · D3：代码侧加了 COOKIE_SECURE 开关；服务器侧要配 443 + 证书 + 跳转
    · D4：升级 MySQL 要停机窗口，只能给「可执行的手册 + 预检脚本」

所以这里产出：
    deploy/nginx-https.conf.example   443 站点 + 301 跳转 + HSTS + 安全头（贴进 server{}）
    deploy/check_mysql_upgrade.sh     升级前预检（版本/字符集/认证插件/备份）
    docs/MySQL升级8.0.md              升级步骤 + 回滚方案 + 验证清单
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\github-it-monitor")

NGINX = r'''# ==========================================================================
# HTTPS 站点配置参考（D3）
# ==========================================================================
# 用法：把下面两段贴进你现有的 nginx 站点配置（宝塔：网站 → 配置文件）
#      1) 80 端口那段用于「强制跳 HTTPS」
#      2) 443 端口那段是真正的站点
#
# 前置：
#   certbot certonly --nginx -d your-domain.com     # 或用宝塔面板申请
#   证书路径按实际改（下面用 Let's Encrypt 的默认路径）
#
# 配完检查：
#   nginx -t && nginx -s reload
#   curl -sI http://your-domain.com | grep -i location      # 应 301 → https
#   curl -sI https://your-domain.com | grep -i strict       # 应有 HSTS
# ==========================================================================

# ---------- 1) 80：只做跳转 ----------
server {
    listen 80;
    server_name your-domain.com;

    # 保留 Let's Encrypt 续期验证路径
    location /.well-known/acme-challenge/ {
        root /www/wwwroot/acme;
    }

    location / {
        return 301 https://$host$request_uri;
    }
}

# ---------- 2) 443：真正的站点 ----------
server {
    listen 443 ssl http2;
    server_name your-domain.com;

    ssl_certificate     /etc/letsencrypt/live/your-domain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/your-domain.com/privkey.pem;
    ssl_protocols       TLSv1.2 TLSv1.3;
    ssl_ciphers         HIGH:!aNULL:!MD5;
    ssl_session_cache   shared:SSL:10m;
    ssl_session_timeout 10m;

    # ---- 安全响应头（原来一个都没有）----
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header Referrer-Policy "strict-origin-when-cross-origin" always;

    # ---- 请求体上限（大请求在 nginx 就挡掉，不浪费后端线程）----
    client_max_body_size 2m;

    # ---- 访问日志（出事了要能查谁请求了什么）----
    access_log /www/wwwlogs/it-monitor.access.log;
    error_log  /www/wwwlogs/it-monitor.error.log;

    # ---- 限流（沿用原来的策略）----
    limit_req  zone=one burst=20 nodelay;
    limit_conn addr 20;

    # ---- 静态与反代 ----
    location / {
        proxy_pass http://127.0.0.1:5000;
        include /www/server/panel/vhost/nginx/proxy/it-monitor/proxy_params.conf;
    }

    # ---- 指标接口：只允许本机抓取（Prometheus 同机）----
    location = /metrics {
        allow 127.0.0.1;
        deny all;
        proxy_pass http://127.0.0.1:5000;
        include /www/server/panel/vhost/nginx/proxy/it-monitor/proxy_params.conf;
    }
}
'''

CHECK_SH = r'''#!/bin/bash
# ==========================================================================
# MySQL 升级 8.0 之前的预检（D4）
# ==========================================================================
# 用法：bash check_mysql_upgrade.sh
#      只读检查，不改任何东西。
#
# 为什么需要预检：
#   5.7 → 8.0 变了三件事，踩了就起不来：
#   ① 默认认证插件 mysql_native_password → caching_sha2_password
#      （PyMySQL 1.x 支持，但如果你还在用 0.9 就会连不上）
#   ② 保留字新增（比如 rank / groups / system），老 SQL 可能直接报错
#   ③ 默认字符集 utf8mb4_0900_ai_ci（排序规则不同，唯一键可能冲突）
# ==========================================================================
set -uo pipefail

DB_USER="${DB_USER:-root}"
DB_NAME="${DB_NAME:-hotel_system}"

red()  { printf '\033[31m%s\033[0m\n' "$*"; }
grn()  { printf '\033[32m%s\033[0m\n' "$*"; }
yel()  { printf '\033[33m%s\033[0m\n' "$*"; }

echo "===== 1) 当前版本 ====="
VER=$(mysql -u"$DB_USER" -p -N -e "SELECT VERSION();" 2>/dev/null)
if [ -z "$VER" ]; then
  red "连不上 MySQL（检查 DB_USER / 密码）"
  exit 1
fi
echo "  $VER"
case "$VER" in
  5.7.*) grn "  → 可升级到 8.0" ;;
  8.*)   yel "  → 已经是 8.x，无需升级" ;;
  *)     yel "  → 未预期的版本，先确认来源" ;;
esac

echo
echo "===== 2) 用户认证插件（8.0 默认 caching_sha2_password）====="
mysql -u"$DB_USER" -p -e \
  "SELECT user, host, plugin FROM mysql.user WHERE user NOT LIKE 'mysql.%';" 2>/dev/null

echo
echo "===== 3) 库表字符集/排序规则 ====="
mysql -u"$DB_USER" -p -e \
  "SELECT table_name, table_collation FROM information_schema.tables
   WHERE table_schema='$DB_NAME' LIMIT 20;" 2>/dev/null

echo
echo "===== 4) 可能踩到 8.0 保留字的列名 ====="
mysql -u"$DB_USER" -p -e \
  "SELECT table_name, column_name FROM information_schema.columns
   WHERE table_schema='$DB_NAME'
     AND column_name IN ('rank','groups','system','window','cume_dist','resource');" 2>/dev/null \
  | tail -n +2 | while read -r line; do yel "  注意: $line"; done

echo
echo "===== 5) 应用侧驱动版本 ====="
python3 - <<'PY' 2>/dev/null || echo "  （没装 python3，跳过）"
import pymysql
print("  PyMySQL", pymysql.__version__, "（>=1.0 才稳支持 caching_sha2_password）")
PY

echo
echo "===== 6) 备份是否就绪（升级前必须有一次可回滚的备份）====="
if [ -d /www/backup/db ]; then
  ls -1t /www/backup/db | head -3 | sed 's/^/  /'
  grn "  → 有备份目录，确认最新一份是今天备份的"
else
  red "  → 没有 /www/backup/db，先跑一次 backup_db.sh"
fi

echo
echo "预检完成。下一步：docs/MySQL升级8.0.md"
'''

DOC = r'''# MySQL 8.0 升级手册（缺陷 D4）

**为什么升**：MySQL 5.7 已停止官方支持，不再有安全补丁；遇到 CVE 只能靠运气。
**风险等级**：中高（要停机窗口、要回滚预案、可能踩认证插件/字符集/保留字）。
**预计耗时**：30~60 分钟（含备份与验证）。

> 我（AI）只能改代码和写手册，**升级必须在服务器上人工执行**。
> 下面每一步都能验证，出问题按「回滚」章节退回 5.7。

---

## 一、升级前（预检 + 备份）

```bash
cd /www/wwwroot
bash deploy/check_mysql_upgrade.sh        # 只读预检：版本/插件/字符集/保留字
/www/wwwroot/backup_db.sh                # 必须有一次当天备份
ls -lh /www/backup/db | head -3
```

**预检要重点看三件事**：

| 检查项 | 期望 | 不符合怎么办 |
|---|---|---|
| 用户认证插件 | `mysql_native_password` 或已迁移 | 升级后 8.0 默认 `caching_sha2_password`，PyMySQL ≥1.0 支持；老驱动要升级 |
| 表排序规则 | `utf8mb4_general_ci` / `utf8mb4_unicode_ci` | 8.0 默认 `utf8mb4_0900_ai_ci`，唯一键可能冲突 → 升级时显式 `--default-collation` |
| 保留字列名 | 无 `rank/groups/system/window` 等 | 有就先改列名（或升级后用反引号） |

## 二、升级步骤（停机窗口内）

```bash
# 1. 停应用（避免升级过程中写入）
systemctl stop it-monitor

# 2. 再备份一次库（升级前的最终快照）
mysqldump -u<user> -p --single-transaction --routines --triggers <db> \
  > /www/backup/db/pre-8.0-$(date +%Y%m%d_%H%M).sql

# 3. 装 8.0（宝塔：软件商店 → MySQL 8.0；命令行：包管理器对应 mysql-server-8.0）
#    注意不要同时卸 5.7 —— 让安装器做原地升级

# 4. 启动并升级系统表
systemctl start mysqld
mysql_upgrade -u<user> -p       # 8.0 会自动跑，但手动跑一次确认

# 5. 验证版本
mysql -u<user> -p -e "SELECT VERSION();"
```

## 三、升级后验证（按顺序）

```bash
# ① 表都还在、行数对得上
mysql -u<user> -p -e "SELECT table_name, table_rows FROM information_schema.tables
                      WHERE table_schema='<db>';"

# ② 应用能连上（认证插件兼容性）
cd /www/wwwroot && python3 -c "import app; print('import ok')"

# ③ 服务起来且健康检查含 db:true
systemctl start it-monitor
curl -s http://127.0.0.1:5000/health      # 期望 {"status":"ok","db":true}

# ④ 冒烟用例全过
export BASE_URL=http://127.0.0.1 TEST_PASSWORD=<密码>
pytest -m smoke -v

# ⑤ 观察 10 分钟：巡检是否照常 1 分钟一轮
curl -s http://127.0.0.1:5000/metrics | grep -E "scan_total|scan_age"
```

## 四、回滚（升级失败时）

```bash
systemctl stop it-monitor
systemctl stop mysqld

# 装回 5.7（宝塔软链切换 / 包管理器对应版本）
systemctl start mysqld

# 用升级前的快照恢复
mysql -u<user> -p <db> < /www/backup/db/pre-8.0-<时间戳>.sql

systemctl start it-monitor
curl -s http://127.0.0.1:5000/health
```

**回滚的前提**：升级前那份 `pre-8.0-*.sql` 必须成功（检查文件大小 > 0）。

## 五、升级完成后要改的东西

```
· requirements.txt 里 PyMySQL 保持 >=1.0（现在锁 1.2.4，兼容）
· .env 里如果写了旧的连接参数（如 ssl_mode），确认 8.0 下仍然有效
· docs/缺陷清单.md 把 D4 标成已修
· docs/水平评估.md 的「已知风险」删掉 MySQL EOL 那条
```

## 六、为什么不能「顺手升级」

```
· 8.0 默认认证插件变了 → 老驱动连不上，服务直接 500
· 默认排序规则变了   → 唯一键/联合索引可能冲突
· 有保留字列名       → 老 SQL 直接报语法错
任何一条踩中，都是在停机窗口里才发现，所以先预检、先备份、留回滚。
```
'''


def main():
    # 1) nginx HTTPS 模板
    p = R / "deploy/nginx-https.conf.example"
    if not p.exists():
        p.write_text(NGINX, encoding="utf-8")
        print("  ✅ deploy/nginx-https.conf.example（443 + 跳转 + HSTS + 安全头）")
    else:
        print("  - nginx 模板已存在")

    # 2) MySQL 预检脚本
    p = R / "deploy/check_mysql_upgrade.sh"
    if not p.exists():
        p.write_text(CHECK_SH, encoding="utf-8")
        print("  ✅ deploy/check_mysql_upgrade.sh（升级前只读预检）")
    else:
        print("  - 预检脚本已存在")

    # 3) 升级手册
    p = R / "docs/MySQL升级8.0.md"
    if not p.exists():
        p.write_text(DOC, encoding="utf-8")
        print("  ✅ docs/MySQL升级8.0.md（步骤 + 验证 + 回滚）")
    else:
        print("  - 升级手册已存在")

    # 4) .env.example 补 COOKIE_SECURE
    p = R / ".env.example"
    t = p.read_text(encoding="utf-8")
    if "COOKIE_SECURE" not in t:
        t = t.rstrip("\n") + """

# ---- HTTPS（D3）----
# 上了 HTTPS 后设 1：Cookie 加 Secure 标记，只在加密连接里发送
COOKIE_SECURE=0
"""
        p.write_text(t, encoding="utf-8")
        print("  ✅ .env.example 加了 COOKIE_SECURE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
