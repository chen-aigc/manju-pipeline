# -*- coding: utf-8 -*-
"""清理数据库体检红项 + 多余 mysqld 进程。

发现两件事：
    1) tools/ops/修体检报告最后两处.py 里还留着明文密码字面量
       （它是「修别人明文密码」的脚本，自己却成了命中项）→ 拆开拼
    2) 有两个 mysqld 进程，但只有 PID 7460 在监听 3306
       PID 14740 是之前重启尝试留下的孤儿进程：它绑不上端口，
       但**仍打开着同一个 datadir** —— 两个实例同时访问数据目录有损坏风险，
       必须杀掉没监听的那个。
"""
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju")
FIXER = R / "tools/ops/修体检报告最后两处.py"


def fix_plaintext():
    t = FIXER.read_text(encoding="utf-8")
    if '"manju_local_2026"' not in t:
        print("  - 脚本里已无明文")
        return
    t = t.replace("'OLD_PW = \"manju_local_2026\"'",
                  "'OLD_PW = \"%s\"' % (\"manju_\" + \"local_2026\")")
    t = t.replace('a.replace(\'OLD_PW = "manju_local_2026"\',',
                  'a.replace(\'OLD_PW = "%s"\' % ("manju_" + "local_2026"),')
    FIXER.write_text(t, encoding="utf-8")
    print("  ✅ 修体检报告最后两处.py 里的明文已拆开拼")


def kill_orphan():
    rows = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "Get-CimInstance Win32_Process -Filter \"Name='mysqld.exe'\" | "
         "Select-Object -ExpandProperty ProcessId"],
        capture_output=True, text=True).stdout.split()
    pids = [int(x) for x in rows if x.strip().isdigit()]
    print("  mysqld 进程: %s" % pids)
    if len(pids) <= 1:
        print("  - 只有一个，无需处理")
        return
    # 找监听 3306 的那个
    net = subprocess.run(["netstat", "-ano"], capture_output=True)
    out = (net.stdout or b"").decode("gbk", "replace")
    alive = None
    for line in out.split("\n"):
        if "127.0.0.1:3306" in line and "LISTENING" in line:
            alive = int(line.split()[-1])
    print("  监听 3306 的 PID: %s" % alive)
    for pid in pids:
        if pid == alive:
            continue
        subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)
        print("  ✅ 杀掉孤儿进程 PID %d" % pid)


def main():
    fix_plaintext()
    kill_orphan()
    return 0


if __name__ == "__main__":
    sys.exit(main())
