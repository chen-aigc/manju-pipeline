# -*- coding: utf-8 -*-
"""做 MySQL 的开机自启（便携版没有服务，重启后要有人拉起来）。

为什么用「启动文件夹快捷方式」而不是注册服务：
    没有管理员权限装不了 Windows 服务；
    当前用户登录时自启（shell:startup）不需要提权，效果一样。

做三件事：
    1. 写 tools/launch/启动MySQL.bat（手动也能双击）
    2. 在启动文件夹放一个指向它的快捷方式
    3. 立刻拉起一次（如果没在跑）
"""
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

MYSQLD = Path(r"D:\mysql\mysql-8.0.45\bin\mysqld.exe")
MYINI = Path(r"D:\mysql\my.ini")
BAT = Path(r"D:\deepseek文件区\manju\tools\launch\启动MySQL.bat")
STARTUP = Path.home() / "AppData/Roaming/Microsoft/Windows/Start Menu/Programs/Startup"
LNK = STARTUP / "manju-MySQL.lnk"

BAT_CONTENT = """@echo off
chcp 65001 >nul
cd /d D:\\mysql
rem 便携版 MySQL：没有服务，靠这个脚本拉起来
rem 已在跑就直接退出（用 3306 端口判断）
netstat -ano | findstr ":3306" | findstr LISTENING >nul 2>&1
if not errorlevel 1 (
    echo MySQL 已在运行
    exit /b 0
)
echo 启动 MySQL...
start "" /b "D:\\mysql\\mysql-8.0.45\\bin\\mysqld.exe" --defaults-file=D:\\mysql\\my.ini
timeout /t 3 >nul
netstat -ano | findstr ":3306" | findstr LISTENING >nul 2>&1
if errorlevel 1 (
    echo [失败] MySQL 没起来，看 D:\\mysql\\mysql-error.log
    exit /b 1
)
echo [OK] MySQL 已启动（127.0.0.1:3306）
"""


def main():
    # 1) 启动脚本
    BAT.parent.mkdir(parents=True, exist_ok=True)
    # bat 必须 CRLF，否则 cmd 解析错（仓库 .gitattributes 也是这么规定的）
    BAT.write_bytes(BAT_CONTENT.replace("\n", "\r\n").encode("gbk", errors="replace"))
    print("  ✅ 写入 %s" % BAT)

    # 2) 启动文件夹快捷方式
    STARTUP.mkdir(parents=True, exist_ok=True)
    ps = (
        "$ws = New-Object -ComObject WScript.Shell;"
        "$s = $ws.CreateShortcut('%s');"
        "$s.TargetPath = '%s';"
        "$s.WorkingDirectory = 'D:\\mysql';"
        "$s.WindowStyle = 7;"
        "$s.Description = 'manju 成本汇总用 MySQL（便携版）';"
        "$s.Save()" % (LNK, BAT)
    )
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                       capture_output=True, text=True)
    print("  %s 启动文件夹快捷方式: %s"
          % ("✅" if LNK.exists() else "⚠️", LNK))

    # 3) 立刻拉起
    import socket
    s = socket.socket()
    s.settimeout(1)
    running = True
    try:
        s.connect(("127.0.0.1", 3306))
    except Exception:
        running = False
    finally:
        s.close()

    if running:
        print("  MySQL 已在运行（端口 3306）")
    else:
        subprocess.Popen([str(MYSQLD), "--defaults-file=%s" % MYINI],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=0x00000008)
        print("  ✅ 已拉起 mysqld")
    return 0


if __name__ == "__main__":
    sys.exit(main())
