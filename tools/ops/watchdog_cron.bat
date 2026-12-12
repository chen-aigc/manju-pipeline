@echo off
rem watchdog cron entry (called by Task Scheduler every 5 min)
rem keep this file ASCII-only: cmd.exe misparses UTF-8 Chinese in .bat
cd /d "%~dp0..\.."
if not exist "logs" mkdir "logs"
"%~dp0..\..\.venv\Scripts\pythonw.exe" "tools\ops\watchdog_check.py" >> "logs\watchdog_cron.log" 2>&1
exit /b %ERRORLEVEL%
