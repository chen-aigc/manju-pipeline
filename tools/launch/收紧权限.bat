@echo off
chcp 65001 >nul
title 漫剧工厂 · 收紧配置文件权限
cd /d "%~dp0..\.."

echo.
echo   这个脚本把 .env 的权限改成「只有你本人 + 系统 + 管理员」能访问。
echo   .env 里存着明文的 API Key，默认其他本机用户也能读到。
echo.

if not exist ".env" (
    echo   [X] 找不到 .env，先跑「一键配置.bat」
    pause
    exit /b 1
)

echo   当前权限：
icacls ".env"
echo.
echo   按任意键开始，或关窗口放弃。
pause >nul

icacls ".env" /inheritance:r /grant:r "SYSTEM:(F)" "%USERNAME%:(F)" "Administrators:(F)"
if %ERRORLEVEL% NEQ 0 (
    echo   [X] 失败（可能需要管理员权限）
    pause
    exit /b 1
)

echo.
echo   完成。现在的权限：
icacls ".env"
echo.
echo   想恢复默认：在这个窗口敲  icacls ".env" /inheritance:e
echo.
pause >nul
