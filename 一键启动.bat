@echo off
chcp 65001 >nul
title 漫剧工厂 · 启动
cd /d "%~dp0"

echo.
echo   ================================================
echo     漫剧工厂 · 启动
echo   ================================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo   [X] 还没安装
    echo.
    echo   请先双击「一键安装.bat」
    echo.
    pause
    exit /b 1
)

if not exist ".env" (
    echo   [!] 还没有 .env 配置文件
    echo.
    echo   建议先双击「一键配置.bat」填 API Key。
    echo   直接把 .env.example 复制成 .env 也能启动，
    echo   但只有 mock / 占位插件能用，出不了真实画面。
    echo.
    pause
)

REM 启动脚本会自己检查依赖、起服务、开浏览器
".venv\Scripts\python.exe" -X utf8 启动.py

echo.
echo   服务已退出。
echo.
pause
