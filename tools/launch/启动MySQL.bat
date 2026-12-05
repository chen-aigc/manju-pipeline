@echo off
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
start "" /b "D:\mysql\mysql-8.0.45\bin\mysqld.exe" --defaults-file=D:\mysql\my.ini
timeout /t 3 >nul

netstat -ano | findstr ":3306" | findstr LISTENING >nul 2>&1
if errorlevel 1 (
    echo   [失败] MySQL 没起来，看 D:\mysql\mysql-error.log
    pause
    exit /b 1
)
echo   [OK] MySQL 已启动（127.0.0.1:3306）
