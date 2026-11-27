@echo off
chcp 65001 >nul
title 漫剧工厂 · 一键安装
cd /d "%~dp0"

echo.
echo   ================================================
echo     漫剧工厂 · 一键安装
echo   ================================================
echo.
echo   这一步要做的事：
echo     1. 检查有没有装 Python
echo     2. 建一个独立的运行环境（.venv，不影响你电脑其他 Python）
echo     3. 装依赖（约 5-10 分钟，看网速）
echo     4. 检查 ffmpeg / blender
echo     5. 检查 .env 配置
echo.
echo   装完之后双击「一键启动.bat」就能用。
echo.
pause

REM ---- 找 Python ----
set PY=
where py >nul 2>nul && set PY=py
if not defined PY (
    where python >nul 2>nul && set PY=python
)

if not defined PY (
    echo.
    echo   [X] 没找到 Python
    echo.
    echo   请先装 Python 3.12（勾选 Add Python to PATH）：
    echo     https://www.python.org/downloads/
    echo.
    echo   装完关掉这个窗口，重新双击本文件。
    echo.
    pause
    exit /b 1
)

echo   找到 Python：%PY%
echo.

%PY% 安装.py
set RC=%ERRORLEVEL%

echo.
if %RC% NEQ 0 (
    echo   ================================================
    echo     安装没完全成功（错误码 %RC%）
    echo   ================================================
    echo.
    echo   先看上面的红字。
    echo   最常见的两个原因：
    echo     1. 网络慢导致 pip 装依赖超时 —— 重新双击本文件再试一次
    echo     2. 没装 Python —— 去 python.org 装 3.12，勾选 Add to PATH
    echo.
) else (
    echo   ================================================
    echo     安装完成
    echo   ================================================
    echo.
    echo   下一步：
    echo     1. 双击「一键配置.bat」填 API Key（第一次必须做）
    echo     2. 双击「一键启动.bat」开始用
    echo.
)

pause
