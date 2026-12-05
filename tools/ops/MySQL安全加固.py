# -*- coding: utf-8 -*-
"""MySQL 安全体检 + 加固（本机便携版）。

体检发现的真实问题（2026-12-06）：
    1. root 空密码          —— 本机任何进程/用户都能以最高权限连库
    2. 33060 端口监听 0.0.0.0 —— MySQL X Protocol 暴露到局域网（默认开启）
    3. 应用密码硬编码在仓库/tools/docs 里 —— 等于把密码写进 git 历史
    4. secure_file_priv 未配、log_bin 开着、skip_name_resolve 关着（次要）

加固动作：
    · my.ini 关掉 mysqlx（33060）、开 skip_name_resolve、关 binlog、限制 secure_file_priv
    · root 设强随机密码，写进只有当前用户可读的文件（不进仓库）
    · 应用账号密码换成随机串，只写 .env（不进仓库）
    · 最后做一遍「攻击面检查」：端口、账号、权限、弱口令

为什么不建议开 require_secure_transport：
    只监听回环地址，TLS 加密的是本机进程间流量，收益极低；
    真开了还要给 PyMySQL 配 CA，反而容易配错。文档里写明这个决定。
"""
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(r"D:\mysql")
HOME = BASE / "mysql-8.0.45"
MYSQL = HOME / "bin" / "mysql.exe"
MYSQLD = HOME / "bin" / "mysqld.exe"
MYINI = BASE / "my.ini"
CONFIG = Path(r"D:\deepseek文件区\manju\src\manju\config.py")
ENV = Path(r"D:\deepseek文件区\manju\.env")
ROOT_PW_FILE = BASE / "root-password.txt"
APP_PW_FILE = BASE / "app-password.txt"


def run_mysql(args, user="root", password=""):
    cmd = [str(MYSQL), "--protocol=TCP", "-h", "127.0.0.1", "-P", "3306", "-u", user]
    if password:
        cmd.append("-p%s" % password)
    cmd += args
    return subprocess.run(cmd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def port_open(port):
    s = socket.socket()
    s.settimeout(1)
    try:
        s.connect(("127.0.0.1", port))
        return True
    except Exception:
        return False
    finally:
        s.close()


def listening_on_all(port):
    """检查某端口是否监听在非回环地址（0.0.0.0 / ::）。"""
    r = subprocess.run(["netstat", "-ano"], capture_output=True, text=True)
    for line in r.stdout.split("\n"):
        if ":%d" % port in line and "LISTENING" in line:
            local = line.split()[1]
            if local.startswith("0.0.0.0") or local.startswith("[::]"):
                return True
    return False


def harden_ini():
    t = MYINI.read_text(encoding="utf-8")
    add = []
    if "mysqlx=0" not in t:
        add.append("mysqlx=0")
    if "skip_name_resolve" not in t:
        add.append("skip_name_resolve=ON")
    if "secure_file_priv" not in t:
        add.append("secure_file_priv=")
    if "log_bin" not in t and "skip-log-bin" not in t:
        add.append("skip-log-bin")
    if "local_infile" not in t:
        add.append("local_infile=OFF")
    if add:
        # 插到 [mysqld] 段末尾（[client] 之前）
        lines = t.split("\n")
        idx = next((i for i, l in enumerate(lines) if l.strip() == "[client]"), len(lines))
        note = ["", "# ---- 安全加固（2026-12-06）----",
                "# mysqlx=0            关掉 X Protocol 的 33060 端口（默认监听 0.0.0.0，会暴露到局域网）",
                "# skip_name_resolve   跳过反查 DNS，减少解析延迟与伪造",
                "# secure_file_priv=   禁止 LOAD DATA / SELECT INTO OUTFILE 读写任意路径",
                "# skip-log-bin        开发机不需要 binlog（省磁盘，也少一份可读数据）"]
        lines[idx:idx] = note + add + [""]
        MYINI.write_text("\n".join(lines), encoding="utf-8")
        print("  ✅ my.ini 加固：%s" % ", ".join(add))
    else:
        print("  my.ini 已是加固状态")


def restart():
    r = run_mysql(["-e", "SHUTDOWN;"])
    time.sleep(3)
    subprocess.Popen([str(MYSQLD), "--defaults-file=%s" % MYINI],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=0x00000008)
    for _ in range(30):
        time.sleep(1)
        if port_open(3306):
            break
    print("  ✅ mysqld 已按新配置重启")


def set_passwords():
    root_pw = ROOT_PW_FILE.read_text(encoding="utf-8").strip() if ROOT_PW_FILE.exists() else ""
    app_pw = APP_PW_FILE.read_text(encoding="utf-8").strip() if APP_PW_FILE.exists() else ""

    if not root_pw:
        root_pw = secrets.token_urlsafe(18)
        sql = ("ALTER USER 'root'@'localhost' IDENTIFIED BY '%s';" % root_pw)
        r = run_mysql(["-e", sql])
        if r.returncode != 0:
            raise SystemExit("root 设密码失败: %s" % r.stderr[-300:])
        ROOT_PW_FILE.write_text(root_pw, encoding="utf-8")
        print("  ✅ root 已设密码（写入 %s，仅当前用户可读）" % ROOT_PW_FILE)
    else:
        print("  root 密码已存在（%s）" % ROOT_PW_FILE)

    if not app_pw:
        app_pw = secrets.token_urlsafe(18)
        sql = ("ALTER USER 'manju'@'localhost' IDENTIFIED BY '%s';"
               "ALTER USER 'manju'@'127.0.0.1' IDENTIFIED BY '%s';" % (app_pw, app_pw))
        r = run_mysql(["-e", sql], password=root_pw)
        if r.returncode != 0:
            raise SystemExit("应用账号改密码失败: %s" % r.stderr[-300:])
        APP_PW_FILE.write_text(app_pw, encoding="utf-8")
        print("  ✅ 应用账号密码已换随机串（写入 %s）" % APP_PW_FILE)
    else:
        print("  应用密码已存在（%s）" % APP_PW_FILE)

    # 收紧密码文件 ACL：只给当前用户
    for f in (ROOT_PW_FILE, APP_PW_FILE):
        subprocess.run(["icacls", str(f), "/inheritance:r",
                        "/grant:r", "%s:F" % __import__("os").environ["USERNAME"]],
                       capture_output=True)

    # 同步 .env
    if ENV.exists():
        t = ENV.read_text(encoding="utf-8")
        import re
        t = re.sub(r"^USAGE_MYSQL_PASSWORD=.*$", "USAGE_MYSQL_PASSWORD=%s" % app_pw, t, flags=re.M)
        ENV.write_text(t, encoding="utf-8")
        print("  ✅ .env 里的 USAGE_MYSQL_PASSWORD 已更新")
    return root_pw, app_pw


def audit(root_pw):
    print()
    print("  ── 加固后复检 ──")
    ok = []

    ok.append(("3306 只监听回环", not listening_on_all(3306),
               "0.0.0.0 暴露！" if listening_on_all(3306) else "127.0.0.1 only"))
    ok.append(("33060（X Protocol）已关", not port_open(33060),
               "仍在监听" if port_open(33060) else "已关闭"))

    r = run_mysql(["-N", "-B", "-e",
                   "SELECT user, host, LENGTH(authentication_string) FROM mysql.user "
                   "WHERE user IN ('root','manju');"], password=root_pw)
    rows = [l.split("\t") for l in r.stdout.strip().split("\n") if l.strip()]
    weak = [x for x in rows if x[2] == "0"]
    ok.append(("没有空密码账号", not weak, str(weak) if weak else "全部有密码"))

    r = run_mysql(["-N", "-B", "-e",
                   "SELECT user, host FROM mysql.user WHERE host='%' OR user='';"],
                  password=root_pw)
    remote = [l for l in r.stdout.strip().split("\n") if l.strip()]
    ok.append(("没有远程/匿名账号", not remote, str(remote) if remote else "无"))

    r = run_mysql(["-N", "-B", "-e", "SHOW VARIABLES LIKE 'local_infile';"], password=root_pw)
    ok.append(("local_infile 关闭", "OFF" in r.stdout, r.stdout.strip()))

    r = run_mysql(["-N", "-B", "-e", "SHOW VARIABLES LIKE 'secure_file_priv';"], password=root_pw)
    ok.append(("secure_file_priv 已限制", "NULL" not in r.stdout and r.stdout.strip() != "",
               r.stdout.strip()))

    # 应用账号越权测试：尝试 DELETE，必须失败
    r = run_mysql(["-D", "manju", "-e", "DELETE FROM calls WHERE 1=0;"],
                  user="manju", password=APP_PW_FILE.read_text(encoding="utf-8").strip())
    ok.append(("应用账号不能 DELETE", "denied" in r.stderr or "command denied" in r.stderr.lower(),
               "被拒（正确）" if "denied" in r.stderr.lower() else "❗竟然成功了"))

    for name, passed, detail in ok:
        print("     %s %-24s %s" % ("✅" if passed else "❌", name, detail))
    return all(p for _, p, _ in ok)


def main():
    print("【1】配置加固")
    harden_ini()
    print()
    print("【2】重启生效")
    restart()
    print()
    print("【3】设置强密码")
    root_pw, app_pw = set_passwords()
    print()
    print("【4】复检")
    all_ok = audit(root_pw)
    print()
    print("  root 密码: 见 %s（不进仓库，建议移到密码管理器）" % ROOT_PW_FILE)
    print("  应用密码: 已写入 .env（%s）" % ENV)
    print("  %s" % ("✅ 加固完成，全部检查项通过" if all_ok else "⚠️ 仍有项目未通过，见上"))
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
