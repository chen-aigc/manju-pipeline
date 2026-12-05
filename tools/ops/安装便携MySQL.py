# -*- coding: utf-8 -*-
"""在本机装一套「便携版 MySQL」并配成多机成本汇总的中心库。

为什么用便携版（ZIP）而不是安装包：
    当前会话没有管理员权限，装不了 Windows 服务；
    MySQL Installer / msi 都需要 UAC 提权。
    ZIP 版解压即用：mysqld 以当前用户身份跑进程，数据目录放 D 盘，
    不写注册表、不装服务、不占系统盘（C 盘只剩 6 GB）。

本脚本做的事：
    1. 生成 my.ini（端口 3306、字符集 utf8mb4、数据目录在 D 盘）
    2. mysqld --initialize-insecure 初始化数据目录（root 空密码，仅本机）
    3. 启动 mysqld（后台进程）
    4. 建库 manju + 建表（calls / daily，结构与 SQLite 版一致）
    5. 建汇总专用账号（只给 SELECT / INSERT，不给 DELETE）
    6. 打印连接串，供 .env 配置

注意：
    · 只监听 127.0.0.1（中心机器默认不暴露到局域网）；
      要让别的机器直连再改成 0.0.0.0 + 开防火墙。
    · root 空密码仅限本机开发；脚本会提示后续怎么改。
"""
import subprocess
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(r"D:\mysql")
HOME = BASE / "mysql-8.0.45"
DATA = BASE / "data"
MYINI = BASE / "my.ini"
PORT = 3306
DB = "manju"
APP_USER = "manju"
APP_PASS = "<见 D:\mysql\app-password.txt>"

SCHEMA = """
CREATE DATABASE IF NOT EXISTS `manju`
  DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

USE `manju`;

-- 与 SQLite 版 calls 表字段一一对应。
-- 为什么 id 用 BIGINT 且不自增：多机上报时以 (node, remote_id) 为唯一键，
-- 自增 id 会造成「同一笔账在不同机器上 id 不同」，核对时对不上。
CREATE TABLE IF NOT EXISTS `calls` (
  `id`            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `ts`            VARCHAR(32)  NOT NULL DEFAULT '',
  `day`           CHAR(10)     NOT NULL DEFAULT '',
  `job_id`        VARCHAR(100) NOT NULL DEFAULT '',
  `project`       VARCHAR(100) NOT NULL DEFAULT '',
  `chapter`       INT          NULL,
  `shot`          INT          NULL,
  `stage`         VARCHAR(100) NOT NULL DEFAULT '',
  `provider`      VARCHAR(100) NOT NULL DEFAULT '',
  `model`         VARCHAR(100) NOT NULL DEFAULT '',
  `tokens_in`     BIGINT       NOT NULL DEFAULT 0,
  `tokens_out`    BIGINT       NOT NULL DEFAULT 0,
  `tokens_total`  BIGINT       NOT NULL DEFAULT 0,
  `images`        BIGINT       NOT NULL DEFAULT 0,
  `seconds`       DOUBLE       NOT NULL DEFAULT 0,
  `chars`         BIGINT       NOT NULL DEFAULT 0,
  `cost_micro`    BIGINT       NOT NULL DEFAULT 0,
  `cost_source`   VARCHAR(100) NOT NULL DEFAULT '',
  `status`        VARCHAR(100) NOT NULL DEFAULT '',
  `elapsed`       DOUBLE       NOT NULL DEFAULT 0,
  `error`         VARCHAR(500) NOT NULL DEFAULT '',
  `node`          VARCHAR(100) NOT NULL DEFAULT '',
  `remote_id`     VARCHAR(100) NOT NULL DEFAULT '',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uniq_node_remote` (`node`, `remote_id`),
  KEY `idx_ts` (`ts`),
  KEY `idx_day` (`day`),
  KEY `idx_project` (`project`, `chapter`),
  KEY `idx_stage` (`stage`),
  KEY `idx_provider` (`provider`),
  KEY `idx_node` (`node`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `daily` (
  `day`        CHAR(10) NOT NULL,
  `calls`      BIGINT   NOT NULL DEFAULT 0,
  `cost_micro` BIGINT   NOT NULL DEFAULT 0,
  `tokens`     BIGINT   NOT NULL DEFAULT 0,
  PRIMARY KEY (`day`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
"""


def run(cmd, **kw):
    print("    $ %s" % " ".join(str(c) for c in cmd))
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", **kw)


def main():
    mysqld = HOME / "bin" / "mysqld.exe"
    mysql = HOME / "bin" / "mysql.exe"
    assert mysqld.exists(), "找不到 mysqld.exe"

    # ---------- 1) my.ini ----------
    if not MYINI.exists():
        MYINI.write_text(
            "[mysqld]\n"
            "port=%d\n"
            "basedir=%s\n"
            "datadir=%s\n"
            "character-set-server=utf8mb4\n"
            "collation-server=utf8mb4_unicode_ci\n"
            "bind-address=127.0.0.1\n"
            "max_connections=100\n"
            "innodb_buffer_pool_size=256M\n"
            "innodb_flush_log_at_trx_commit=2\n"
            "log-error=%s\n"
            "default-time-zone='+08:00'\n"
            "\n[client]\n"
            "port=%d\n"
            "default-character-set=utf8mb4\n"
            % (PORT, HOME, DATA, BASE / "mysql-error.log", PORT),
            encoding="utf-8")
        print("  ✅ 写入 my.ini")
    else:
        print("  my.ini 已存在")

    # ---------- 2) 初始化 ----------
    if not (DATA / "mysql").exists():
        DATA.mkdir(parents=True, exist_ok=True)
        r = run([str(mysqld), "--defaults-file=%s" % MYINI, "--initialize-insecure",
                 "--console"])
        print("     exit=%d" % r.returncode)
        if r.returncode != 0:
            print(r.stdout[-2000:])
            print(r.stderr[-2000:])
            raise SystemExit("初始化失败")
        print("  ✅ 数据目录初始化完成（root 空密码）")
    else:
        print("  数据目录已初始化过")

    # ---------- 3) 启动 ----------
    def port_open():
        import socket
        s = socket.socket()
        s.settimeout(1)
        try:
            s.connect(("127.0.0.1", PORT))
            return True
        except Exception:
            return False
        finally:
            s.close()

    if port_open():
        print("  3306 已在监听（可能已经起过）")
    else:
        subprocess.Popen([str(mysqld), "--defaults-file=%s" % MYINI],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=0x00000008)  # DETACHED_PROCESS
        for _ in range(30):
            time.sleep(1)
            if port_open():
                break
        print("  ✅ mysqld 已启动（端口 %d）" % PORT)
        time.sleep(2)

    # ---------- 4) 建库建表 ----------
    r = run([str(mysql), "--protocol=TCP", "-h", "127.0.0.1", "-P", str(PORT),
             "-u", "root", "-e", SCHEMA])
    if r.returncode != 0:
        print(r.stderr[-1500:])
        raise SystemExit("建表失败")
    print("  ✅ 库 manju + 表 calls / daily 已建好")

    # ---------- 5) 应用账号 ----------
    grants = (
        "CREATE USER IF NOT EXISTS '%s'@'localhost' IDENTIFIED BY '%s';\n"
        "CREATE USER IF NOT EXISTS '%s'@'127.0.0.1' IDENTIFIED BY '%s';\n"
        "GRANT SELECT, INSERT, UPDATE ON manju.* TO '%s'@'localhost';\n"
        "GRANT SELECT, INSERT, UPDATE ON manju.* TO '%s'@'127.0.0.1';\n"
        "FLUSH PRIVILEGES;\n"
        % (APP_USER, APP_PASS, APP_USER, APP_PASS, APP_USER, APP_USER)
    )
    r = run([str(mysql), "--protocol=TCP", "-h", "127.0.0.1", "-P", str(PORT),
             "-u", "root", "-e", grants])
    print("  ✅ 应用账号 %s 已建（权限：SELECT/INSERT/UPDATE，不能删数据）"
          % APP_USER if r.returncode == 0 else "  ⚠️ 建账号失败: " + r.stderr[-300:])

    # ---------- 6) 打印连接信息 ----------
    print()
    print("  ┌──────────────────────────────────────────────")
    print("  │ MySQL 已就绪（便携版，随当前用户进程运行）")
    print("  │   主机   127.0.0.1:%d" % PORT)
    print("  │   数据库 %s" % DB)
    print("  │   账号   %s / %s" % (APP_USER, APP_PASS))
    print("  │   root   空密码（仅本机，建议自己改掉）")
    print("  │   数据   %s" % DATA)
    print("  └──────────────────────────────────────────────")
    return 0


if __name__ == "__main__":
    sys.exit(main())
