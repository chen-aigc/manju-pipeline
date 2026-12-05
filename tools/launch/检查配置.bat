@echo off
chcp 65001 >nul
title 漫剧工厂 · 检查配置
cd /d "%~dp0..\.."

if not exist ".venv\Scripts\python.exe" (
    echo   [X] 还没装依赖，先双击「一键安装.bat」
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -X utf8 检查配置.py
echo.
echo   （这个检查不花钱：只调两家的「列出可用模型」接口）
pause >nul
