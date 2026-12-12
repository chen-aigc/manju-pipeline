@echo off
chcp 65001 >nul
rem 计划任务入口：每 5 分钟检查一次服务心跳 + 任务失败（由 schtasks 调用）
rem 输出追加到 logs\watchdog_cron.log，出问题时回看历史检查结果
cd /d "%~dp0..\.."
if not exist "logs" mkdir "logs"
"%~dp0..\..\.venv\Scripts\python.exe" "tools\ops\监控看门狗.py" >> "logs\watchdog_cron.log" 2>&1
exit /b %ERRORLEVEL%
