@echo off
chcp 65001 >nul
title 漫剧工厂 · 配置 API Key
cd /d "%~dp0..\.."

echo.
echo   ================================================
echo     漫剧工厂 · 配置 API Key
echo   ================================================
echo.

if not exist ".env" (
    if exist ".env.example" (
        copy ".env.example" ".env" >nul
        echo   已从模板创建 .env
    ) else (
        echo   [X] 找不到 .env.example，这个包不完整
        pause
        exit /b 1
    )
) else (
    echo   .env 已存在，直接用记事本打开
)

echo.
echo   接下来会用记事本打开配置文件。
echo.
echo   最少要填这三项（不填跑不了真实任务）：
echo.
echo     LLM_API_KEY       大模型 Key（写剧本用）
echo                        DeepSeek 最便宜：https://platform.deepseek.com
echo.
echo     ARK_API_KEY       火山方舟 Key（出图 + 出视频 + 配音）
echo                        https://console.volcengine.com/ark
echo.
echo     DOUBAO_IMAGE_MODEL 出图模型名（默认已填好，不用改）
echo.
echo   保存后关掉记事本，再双击「一键启动.bat」。
echo.
pause

notepad ".env"

echo.
echo   --------------------------------------------------
echo     正在检查配置（不花钱）
echo   --------------------------------------------------
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -X utf8 检查配置.py
) else (
    echo   [!] 还没装依赖，先双击「一键安装.bat」
)
echo.
