# -*- coding: utf-8 -*-
"""清理多出来的 mysqld 进程（只保留监听 3306 的那个）。

为什么要单独一支脚本（2026-12-06 踩到的）：
    重启 MySQL 时手快点两次、或上次没退干净，会留下**第二个 mysqld**。
    它绑不上 3306（端口被占），但仍然打开着同一个 datadir ——
    两个 InnoDB 实例同时访问数据目录，有把数据写坏的风险，
    而且表面完全正常（服务能连、账能记），不查进程根本发现不了。

    体检报告（MySQL体检报告.py）已经把「只有一个实例」列为检查项；
    这支脚本是发现多余时的处置工具。

安全说明：
    只杀「没在监听 3306」的 mysqld；监听中的那个绝不动。
"""
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")


def mysqld_pids():
    r = subprocess.run(["powershell", "-NoProfile", "-Command",
                        "Get-CimInstance Win32_Process -Filter \"Name='mysqld.exe'\" | "
                        "Select-Object -ExpandProperty ProcessId"],
                       capture_output=True, text=True)
    return [int(x) for x in (r.stdout or "").split() if x.strip().isdigit()]


def listening_pids(port=3306):
    r = subprocess.run(["netstat", "-ano"], capture_output=True)
    out = (r.stdout or b"").decode("gbk", "replace")
    pids = set()
    for line in out.split("\n"):
        if ":%d" % port in line and "LISTENING" in line:
            parts = line.split()
            if parts:
                pids.add(parts[-1])
    return pids


def main():
    check_only = "--check" in sys.argv
    pids = mysqld_pids()
    listening = listening_pids()
    print("  mysqld 进程: %s" % (pids or "无"))
    print("  监听 3306 的 PID: %s" % (", ".join(sorted(listening)) or "无"))

    if len(pids) <= 1:
        print("  ✅ 只有一个实例，无需处理")
        return 0
    if not listening:
        print("  ⚠️ 一个都没在监听 3306 —— 先手动启动 MySQL 再判断哪个该留")
        return 1

    orphans = [p for p in pids if str(p) not in listening]
    if check_only:
        # 只报告不处置：一键回归用它，避免自动杀进程
        print("  ❌ 发现 %d 个孤儿实例: %s（处置：去掉 --check 再跑一次）"
              % (len(orphans), orphans))
        return 1

    for pid in orphans:
        subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)
        print("  ✅ 杀掉孤儿进程 PID %d（没在监听，却占着 datadir）" % pid)

    left = mysqld_pids()
    print("  处理后进程: %s" % left)
    return 0 if len(left) == 1 else 1


if __name__ == "__main__":
    sys.exit(main())
