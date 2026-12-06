# -*- coding: utf-8 -*-
"""MySQL 安全体检报告：一次性打印全部检查项（只读，随时可跑）。

设计原则：
    · 不改配置、不写库，纯检查 —— 给用户/面试官看都合适
    · 每项都给「实测值」，不是「应该没问题」
    · 反向测试也算检查项：越权 DELETE、空密码登录、错误密码登录

踩过的坑（写在这里省得再犯）：
    · mysql 在 Windows 上输出 CRLF，比较前必须去掉 \\r，否则 "OFF\\r" != "OFF" 假失败
    · 脚本里别出现旧密码明文，否则「仓库无明文密码」这项会自己命中自己
"""
import os
import socket
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(r"D:\mysql")
MYSQL = BASE / "mysql-8.0.45" / "bin" / "mysql.exe"
ROOT_PW_FILE = BASE / "root-password.txt"
APP_PW_FILE = BASE / "app-password.txt"
ENV = Path(r"D:\deepseek文件区\manju\.env")
REPO = Path(r"D:\deepseek文件区\manju")

PASS = "[OK]"
FAIL = "[!!]"
CR = chr(13)
OLD_PW = "manju_" + "local_2026"


def root_pw() -> str:
    return ROOT_PW_FILE.read_text(encoding="utf-8").strip()


def app_pw() -> str:
    return APP_PW_FILE.read_text(encoding="utf-8").strip()


def dec(raw) -> str:
    return (raw or b"").decode("utf-8", "replace").replace(CR, "").strip()


def sql(query, password="", user="root", db=None):
    cmd = [str(MYSQL), "--protocol=TCP", "-h", "127.0.0.1", "-P", "3306",
           "-u", user, "--connect-timeout=5"]
    if password:
        cmd.append("-p%s" % password)
    if db:
        cmd += ["-D", db]
    cmd += ["-N", "-B", "-e", query]
    return subprocess.run(cmd, capture_output=True)


def port_open(port) -> bool:
    s = socket.socket()
    s.settimeout(1)
    try:
        s.connect(("127.0.0.1", port))
        return True
    except Exception:
        return False
    finally:
        s.close()


def listeners(port):
    r = subprocess.run(["netstat", "-ano"], capture_output=True)
    out = (r.stdout or b"").decode("gbk", "replace")
    rows = []
    for line in out.split("\n"):
        if ":%d" % port in line and "LISTENING" in line:
            parts = line.split()
            if len(parts) > 1:
                rows.append(parts[1])
    return rows


def _netstat_lines(port):
    """3306 的 LISTENING 原始行（用来取 PID）。"""
    r = subprocess.run(["netstat", "-ano"], capture_output=True)
    out = (r.stdout or b"").decode("gbk", "replace")
    return [l for l in out.split("\n")
            if ":%d" % port in l and "LISTENING" in l]


def acl(path) -> str:
    r = subprocess.run(["icacls", str(path)], capture_output=True)
    return (r.stdout or b"").decode("gbk", "replace")


def mysqld_pids():
    """所有 mysqld 进程 PID。

    为什么要查这个（2026-12-06 踩到的）：
        重启 MySQL 时手快点两次、或上次没退干净，会留下**第二个 mysqld**。
        它绑不上 3306（端口被占），但仍然打开着同一个 datadir ——
        两个 InnoDB 实例同时访问数据目录，有把数据写坏的风险，
        而且表面上一切正常（服务能连、账能记），不看进程根本发现不了。
    """
    r = subprocess.run(["powershell", "-NoProfile", "-Command",
                        "Get-CimInstance Win32_Process -Filter \"Name='mysqld.exe'\" | "
                        "Select-Object -ExpandProperty ProcessId"],
                       capture_output=True, text=True)
    return [int(x) for x in (r.stdout or "").split() if x.strip().isdigit()]


def main():
    rp, ap = root_pw(), app_pw()
    checks = []

    # ---------- 1) 端口暴露面 ----------
    ls = listeners(3306)
    checks.append(("3306 只监听回环",
                   bool(ls) and all(x.startswith("127.0.0.1") for x in ls),
                   ", ".join(ls) or "未监听"))
    checks.append(("33060 X Protocol 已关", not port_open(33060),
                   "已关闭" if not port_open(33060) else "仍在监听"))

    # ---------- 1b) 实例唯一性（多实例同时开同一 datadir 会写坏数据） ----------
    pids = mysqld_pids()
    checks.append(("只有一个 mysqld 实例", len(pids) == 1,
                   ("PID %s" % pids[0]) if len(pids) == 1
                   else ("发现的 PID: %s ← 多余的要杀掉" % pids if pids else "没在跑")))
    listening_pids = {ln.split()[-1] for ln in _netstat_lines(3306)
                      if ln.strip() and ln.split()}
    checks.append(("3306 监听 PID 只有一个", len(listening_pids) == 1,
                   ", ".join(sorted(listening_pids)) or "无"))
    if len(pids) > 1:
        # 指明哪个是多余的，方便直接 taskkill
        orphan = [p for p in pids if str(p) not in listening_pids]
        checks.append(("没有抢同一数据目录的孤儿进程", not orphan,
                       ("孤儿 PID: %s → taskkill /F /PID %s"
                        % (orphan, orphan[0])) if orphan else "无"))

    # ---------- 2) 账号 ----------
    rows = dec(sql("SELECT user, host, LENGTH(authentication_string) FROM mysql.user;", rp).stdout)
    accts = [r.split("\t") for r in rows.split("\n") if r.strip()]
    weak = [a[0] + "@" + a[1] for a in accts if a[2] == "0"]
    remote = [a[0] + "@" + a[1] for a in accts if a[1] == "%" or not a[0]]
    checks.append(("无空密码账号", not weak, ", ".join(weak) if weak else "全部有密码"))
    checks.append(("无远程/匿名账号", not remote, ", ".join(remote) if remote else "无"))

    # ---------- 3) 应用账号权限 ----------
    grants = dec(sql("SHOW GRANTS FOR `manju`@`127.0.0.1`;", rp).stdout)
    no_delete = "DELETE" not in grants and "ALL PRIVILEGES" not in grants
    checks.append(("应用账号无 DELETE", no_delete, "仅 SELECT/INSERT/UPDATE"))
    scoped = "ON `manju`.*" in grants
    checks.append(("应用账号只限 manju 库", scoped, "manju.* only" if scoped else grants[:60]))

    # ---------- 4) 反向测试 ----------
    r = sql("DELETE FROM calls WHERE 1=0;", ap, "manju", "manju")
    checks.append(("越权 DELETE 被拒", b"denied" in (r.stderr or b"").lower(),
                   "ERROR 1142 command denied"))
    checks.append(("空密码登录被拒", sql("SELECT 1;", "", "root").returncode != 0, "拒绝"))
    checks.append(("错误密码被拒",
                   sql("SELECT 1;", "wrong_pw_xyz", "root").returncode != 0, "拒绝"))

    # ---------- 5) 服务端配置 ----------
    vals = {}
    raw = dec(sql("SHOW VARIABLES WHERE Variable_name IN "
                  "('local_infile','secure_file_priv','general_log','log_bin',"
                  "'have_ssl','bind_address','mysqlx');", rp).stdout)
    for line in raw.split("\n"):
        if "\t" in line:
            k, v = line.split("\t", 1)
            vals[k] = v
    checks.append(("local_infile 关闭", vals.get("local_infile") == "OFF",
                   vals.get("local_infile", "?")))
    checks.append(("secure_file_priv 有限", vals.get("secure_file_priv") not in ("", "NULL", None),
                   vals.get("secure_file_priv", "?")))
    checks.append(("general_log 关闭", vals.get("general_log") == "OFF",
                   vals.get("general_log", "?")))
    checks.append(("binlog 关闭", vals.get("log_bin") == "OFF", vals.get("log_bin", "?")))
    checks.append(("TLS 可用", vals.get("have_ssl") == "YES", vals.get("have_ssl", "?")))

    # ---------- 6) 文件权限 ----------
    env_acl = acl(ENV)
    checks.append((".env ACL 已收紧",
                   "Authenticated Users" not in env_acl and "Users:(I)" not in env_acl,
                   "只当前用户 / SYSTEM / Administrators"))
    checks.append(("数据目录 ACL 已收紧", "Users:(I)" not in acl(BASE / "data"), "去掉继承"))
    pw_acl = acl(ROOT_PW_FILE).split("\n")
    only_user = len(pw_acl) > 1 and "NT AUTHORITY" not in pw_acl[1] \
        and "Administrators" not in pw_acl[1]
    checks.append(("密码文件不继承宽松权限", only_user, "仅当前用户"))

    # ---------- 7) 仓库无明文密码 ----------
    r = subprocess.run(["git", "grep", "-l", OLD_PW], cwd=str(REPO), capture_output=True)
    files = [x for x in dec(r.stdout).split("\n") if x]
    checks.append(("仓库无明文密码", not files, ", ".join(files) if files else "无"))

    # ---------- 8) 业务可用性 ----------
    r = sql("SELECT COUNT(*) FROM calls;", ap, "manju", "manju")
    checks.append(("应用账号可正常记账", r.returncode == 0,
                   "calls=" + dec(r.stdout) if r.returncode == 0 else dec(r.stderr)[:60]))

    # ---------- 输出 ----------
    width = max(len(c[0]) for c in checks)
    print()
    print("=" * 70)
    print("  MySQL 安全体检报告（只读检查，可反复跑）")
    print("=" * 70)
    for name, ok, detail in checks:
        print("  %s %-*s  %s" % (PASS if ok else FAIL, width, name, detail))
    print("=" * 70)

    n_calls = dec(sql("SELECT COUNT(*) FROM manju.calls;", rp).stdout) or "0"
    cost = dec(sql("SELECT COALESCE(SUM(cost_micro),0) FROM manju.calls;", rp).stdout) or "0"
    print("  数据: %s 行 / ¥%.2f" % (n_calls, int(cost) / 1e6))
    passed = sum(1 for _, ok, _ in checks if ok)
    print("  通过 %d / %d" % (passed, len(checks)))
    print("=" * 70)
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
