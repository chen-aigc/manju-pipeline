# -*- coding: utf-8 -*-
"""用 --skip-grant-tables 完成 root 密码设置 + 补 127.0.0.1 账号。

为什么走这条路（踩过的坑）：
    root 账号只建了 root@localhost。
    用 TCP 连 127.0.0.1 时，服务器看到的主机就是 '127.0.0.1'（没映射成 localhost），
    于是匹配不到账号 → Access denied。
    而本地没有管理员权限改 hosts、也不想为一个开发机折腾命名管道，
    所以用官方给的维护模式：
        停库 → 以 --skip-grant-tables 启动（不校验密码）
        → 连进去设密码 / 建 root@127.0.0.1
        → 正常重启 → 用新密码验证

安全提示：
    --skip-grant-tables 期间任何本地进程都能连（默认只监听回环，窗口期几秒）。
    这是本机开发库，可接受；正式库不要这么干。
"""
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(r"D:\mysql")
MYSQL = BASE / "mysql-8.0.45" / "bin" / "mysql.exe"
MYSQLD = BASE / "mysql-8.0.45" / "bin" / "mysqld.exe"
MYINI = BASE / "my.ini"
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


def stop_mysqld():
    subprocess.run([str(MYSQL), "--protocol=TCP", "-h", "127.0.0.1", "-P", "3306",
                    "-u", "root", "-e", "SHUTDOWN;"], capture_output=True)
    for _ in range(15):
        time.sleep(1)
        if not port_open():
            return True
    # 兜底：按进程名杀
    subprocess.run(["taskkill", "/F", "/IM", "mysqld.exe"], capture_output=True)
    time.sleep(2)
    return not port_open()


def start(extra=None):
    cmd = [str(MYSQLD), "--defaults-file=%s" % MYINI] + (extra or [])
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=0x00000008)
    for _ in range(30):
        time.sleep(1)
        if port_open():
            return True
    return False


def main():
    root_pw = ROOT_PW_FILE.read_text(encoding="utf-8").strip() if ROOT_PW_FILE.exists() else ""
    app_pw = APP_PW_FILE.read_text(encoding="utf-8").strip() if APP_PW_FILE.exists() else ""
    root_pw = root_pw or secrets.token_urlsafe(18)
    app_pw = app_pw or secrets.token_urlsafe(18)

    print("  [1] 停止 mysqld")
    if not stop_mysqld():
        raise SystemExit("停不下来，先手动 taskkill mysqld.exe")

    print("  [2] 以 --skip-grant-tables 启动（维护模式，不校验密码）")
    if not start(["--skip-grant-tables"]):
        raise SystemExit("维护模式起不来，看 D:\\mysql\\mysql-error.log")
    time.sleep(2)

    print("  [3] 设置密码 / 补 127.0.0.1 账号")
    sql = (
        "FLUSH PRIVILEGES;\n"
        "ALTER USER 'root'@'localhost' IDENTIFIED BY '%s';\n"
        "CREATE USER IF NOT EXISTS 'root'@'127.0.0.1' IDENTIFIED BY '%s';\n"
        "GRANT ALL PRIVILEGES ON *.* TO 'root'@'127.0.0.1' WITH GRANT OPTION;\n"
        "ALTER USER 'manju'@'localhost' IDENTIFIED BY '%s';\n"
        "ALTER USER 'manju'@'127.0.0.1' IDENTIFIED BY '%s';\n"
        "FLUSH PRIVILEGES;\n"
        % (root_pw, root_pw, app_pw, app_pw)
    )
    r = subprocess.run([str(MYSQL), "--protocol=TCP", "-h", "127.0.0.1", "-P", "3306",
                        "-u", "root", "-e", sql],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        print(r.stderr[-800:])
        raise SystemExit("设置失败")
    ROOT_PW_FILE.write_text(root_pw, encoding="utf-8")
    APP_PW_FILE.write_text(app_pw, encoding="utf-8")
    print("  ✅ root / manju 密码已设置，root@127.0.0.1 已补")

    print("  [4] 正常模式重启")
    if not stop_mysqld():
        raise SystemExit("维护模式停不下来")
    if not start():
        raise SystemExit("正常模式起不来")

    print("  [5] 用新密码验证登录")
    for user, pw, db in (("root", root_pw, "manju"), ("manju", app_pw, "manju")):
        r = subprocess.run([str(MYSQL), "--protocol=TCP", "-h", "127.0.0.1", "-P", "3306",
                            "-u", user, "-p%s" % pw, "-N", "-B", "-D", db,
                            "-e", "SELECT COUNT(*) FROM calls;"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        ok = r.returncode == 0
        print("     %s %-6s 登录 + 查 calls: %s"
              % ("✅" if ok else "❌", user, r.stdout.strip() or r.stderr.strip()[:80]))

    # 密码文件收紧
    import os
    for f in (ROOT_PW_FILE, APP_PW_FILE):
        subprocess.run(["icacls", str(f), "/inheritance:r",
                        "/grant:r", "%s:F" % os.environ["USERNAME"]], capture_output=True)

    # 同步 .env
    if ENV.exists():
        import re
        t = ENV.read_text(encoding="utf-8")
        t = re.sub(r"^USAGE_MYSQL_PASSWORD=.*$", "USAGE_MYSQL_PASSWORD=%s" % app_pw,
                   t, flags=re.M)
        ENV.write_text(t, encoding="utf-8")
        print("  ✅ .env 已更新为新应用密码")

    print()
    print("  root 密码文件: %s" % ROOT_PW_FILE)
    print("  应用密码文件: %s" % APP_PW_FILE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
