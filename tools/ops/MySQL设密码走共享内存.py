# -*- coding: utf-8 -*-
"""正确姿势：用 --skip-grant-tables + 共享内存 完成密码设置。

上一版失败原因（MySQL 8 的行为）：
    加 --skip-grant-tables 时，服务器会**自动关掉 TCP**（安全设计），
    于是报 `TCP/IP, --shared-memory, or --named-pipe should be configured on NT OS` 后退出。
    → 必须显式开一个本地通道：--shared-memory，然后用 `--protocol=MEMORY` 连。

另外 secure_file_priv= 空值会告警「不限制路径」，改成指定目录更干净。
"""
import os
import re
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(r"D:\mysql")
BIN = BASE / "mysql-8.0.45" / "bin"
MYSQL = BIN / "mysql.exe"
MYSQLD = BIN / "mysqld.exe"
MYINI = BASE / "my.ini"
SECURE_DIR = BASE / "secure-files"
ROOT_PW_FILE = BASE / "root-password.txt"
APP_PW_FILE = BASE / "app-password.txt"
ENV = Path(r"D:\deepseek文件区\manju\.env")


def port_open(port=3306):
    s = socket.socket()
    s.settimeout(1)
    try:
        s.connect(("127.0.0.1", port))
        return True
    except Exception:
        return False
    finally:
        s.close()


def stop():
    subprocess.run([str(MYSQL), "--protocol=TCP", "-h", "127.0.0.1", "-P", "3306",
                    "-u", "root", "-e", "SHUTDOWN;"], capture_output=True)
    for _ in range(15):
        time.sleep(1)
        if not port_open():
            return True
    subprocess.run(["taskkill", "/F", "/IM", "mysqld.exe"], capture_output=True)
    time.sleep(2)
    return not port_open()


def start(extra=None, wait=30):
    subprocess.Popen([str(MYSQLD), "--defaults-file=%s" % MYINI] + (extra or []),
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=0x00000008)
    for _ in range(wait):
        time.sleep(1)
        if port_open():
            return True
    return False


def fix_secure_file_priv():
    SECURE_DIR.mkdir(parents=True, exist_ok=True)
    t = MYINI.read_text(encoding="utf-8")
    t = t.replace("secure_file_priv=\n", "secure_file_priv=%s\n" % SECURE_DIR)
    t = t.replace("secure_file_priv=\r\n", "secure_file_priv=%s\r\n" % SECURE_DIR)
    MYINI.write_text(t, encoding="utf-8")
    print("  ✅ secure_file_priv 指向 %s（不再是不限路径）" % SECURE_DIR)


def main():
    """走 --skip-grant-tables + --shared-memory 给 root/manju 设密码，并补建 root@127.0.0.1（原来只有 localhost，TCP 连不上）。"""
    fix_secure_file_priv()

    root_pw = ROOT_PW_FILE.read_text(encoding="utf-8").strip() if ROOT_PW_FILE.exists() else ""
    app_pw = APP_PW_FILE.read_text(encoding="utf-8").strip() if APP_PW_FILE.exists() else ""
    root_pw = root_pw or secrets.token_urlsafe(18)
    app_pw = app_pw or secrets.token_urlsafe(18)

    print("  [1] 停库")
    if not stop():
        raise SystemExit("停不下来，先 taskkill /F /IM mysqld.exe")

    print("  [2] 维护模式启动（--skip-grant-tables --shared-memory）")
    subprocess.Popen([str(MYSQLD), "--defaults-file=%s" % MYINI,
                      "--skip-grant-tables", "--shared-memory"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=0x00000008)
    # 维护模式不监听 TCP，用进程存在 + 共享内存可连来判断
    ok = False
    for _ in range(30):
        time.sleep(1)
        r = subprocess.run([str(MYSQL), "--protocol=MEMORY", "-u", "root",
                            "-N", "-B", "-e", "SELECT 1;"],
                           capture_output=True, text=True)
        if r.returncode == 0:
            ok = True
            break
    if not ok:
        subprocess.run(["taskkill", "/F", "/IM", "mysqld.exe"], capture_output=True)
        raise SystemExit("维护模式连不上共享内存，看看 mysql-error.log")
    print("  ✅ 共享内存通道已通")

    print("  [3] 设密码 + 补 127.0.0.1 账号")
    sql = (
        "FLUSH PRIVILEGES;"
        "ALTER USER 'root'@'localhost' IDENTIFIED BY '%s';"
        "CREATE USER IF NOT EXISTS 'root'@'127.0.0.1' IDENTIFIED BY '%s';"
        "GRANT ALL PRIVILEGES ON *.* TO 'root'@'127.0.0.1' WITH GRANT OPTION;"
        "ALTER USER 'manju'@'localhost' IDENTIFIED BY '%s';"
        "ALTER USER 'manju'@'127.0.0.1' IDENTIFIED BY '%s';"
        "FLUSH PRIVILEGES;"
        % (root_pw, root_pw, app_pw, app_pw)
    )
    r = subprocess.run([str(MYSQL), "--protocol=MEMORY", "-u", "root", "-e", sql],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        print(r.stderr[-800:])
        subprocess.run(["taskkill", "/F", "/IM", "mysqld.exe"], capture_output=True)
        raise SystemExit("设置失败")
    ROOT_PW_FILE.write_text(root_pw, encoding="utf-8")
    APP_PW_FILE.write_text(app_pw, encoding="utf-8")
    print("  ✅ 密码已设")

    print("  [4] 正常模式重启")
    subprocess.run(["taskkill", "/F", "/IM", "mysqld.exe"], capture_output=True)
    time.sleep(3)
    if not start():
        raise SystemExit("正常模式起不来")

    print("  [5] 验证登录")
    all_ok = True
    for user, pw in (("root", root_pw), ("manju", app_pw)):
        r = subprocess.run([str(MYSQL), "--protocol=TCP", "-h", "127.0.0.1",
                            "-u", user, "-p%s" % pw, "-N", "-B", "-D", "manju",
                            "-e", "SELECT COUNT(*) FROM calls;"],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace")
        ok = r.returncode == 0
        all_ok = all_ok and ok
        print("     %s %-6s %s" % ("✅" if ok else "❌", user,
                                   ("calls=" + r.stdout.strip()) if ok
                                   else r.stderr.strip()[:90]))

    for f in (ROOT_PW_FILE, APP_PW_FILE):
        subprocess.run(["icacls", str(f), "/inheritance:r",
                        "/grant:r", "%s:F" % os.environ["USERNAME"]],
                       capture_output=True)

    if ENV.exists():
        t = ENV.read_text(encoding="utf-8")
        t = re.sub(r"^USAGE_MYSQL_PASSWORD=.*$",
                   "USAGE_MYSQL_PASSWORD=%s" % app_pw, t, flags=re.M)
        ENV.write_text(t, encoding="utf-8")
        print("  ✅ .env 已更新为新应用密码")

    print()
    print("  root 密码: %s" % ROOT_PW_FILE)
    print("  应用密码: %s（也已写入 .env）" % APP_PW_FILE)
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
