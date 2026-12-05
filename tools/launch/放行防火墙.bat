@echo off
chcp 65001 >nul
echo 正在放行 manju 的 8501 端口...
netsh advfirewall firewall add rule name="manju" dir=in action=allow protocol=TCP localport=8501
if %errorlevel%==0 (
    echo ✅ 已放行 8501 端口
) else (
    echo ❌ 失败，请确认是以管理员身份运行
)
echo.
echo 当前规则：
netsh advfirewall firewall show rule name="manju"
echo.
pause