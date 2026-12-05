# -*- coding: utf-8 -*-
"""把 tools/launch/启动MySQL.bat 改成和仓库里其它 bat 一致的写法。

统一规范（跟 一键启动.bat / 收紧权限.bat 一样）：
    · UTF-8 无 BOM
    · LF → CRLF（cmd 需要）
    · 开头 `chcp 65001 >nul`（否则中文乱码）
    · `title` 设个窗口名

之前写成 GBK 是因为想「跟 cmd 默认代码页一致」，
但这台系统的控制台代码页本来就是 65001，混用反而两边都不对。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

BAT = Path(r"D:\deepseek文件区\manju\tools\launch\启动MySQL.bat")

CONTENT = """@echo off
chcp 65001 >nul
title manju · MySQL（成本汇总中心）
rem 便携版 MySQL：没有装服务，靠这个脚本拉起来
rem 已在跑就直接退出（用 3306 端口判断）

netstat -ano | findstr ":3306" | findstr LISTENING >nul 2>&1
if not errorlevel 1 (
    echo   MySQL 已在运行（127.0.0.1:3306）
    exit /b 0
)

echo   正在启动 MySQL...
start "" /b "D:\\mysql\\mysql-8.0.45\\bin\\mysqld.exe" --defaults-file=D:\\mysql\\my.ini
timeout /t 3 >nul

netstat -ano | findstr ":3306" | findstr LISTENING >nul 2>&1
if errorlevel 1 (
    echo   [失败] MySQL 没起来，看 D:\\mysql\\mysql-error.log
    pause
    exit /b 1
)
echo   [OK] MySQL 已启动（127.0.0.1:3306）
"""


def main():
    BAT.write_bytes(CONTENT.replace("\n", "\r\n").encode("utf-8"))
    b = BAT.read_bytes()
    print("  ✅ 已重写: %d 字节，UTF-8 无 BOM = %s，CRLF = %s"
          % (len(b), not b.startswith(b"\xef\xbb\xbf"), b.count(b"\r\n")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
