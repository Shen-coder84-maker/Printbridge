@echo off
cd /d "%~dp0"
if not exist "data\service.log" (
    echo 还没有日志。服务可能从未启动过，或工作目录不对。
    pause
    exit /b
)
echo 日志文件：%~dp0data\service.log
echo 最近 40 行：
echo ------------------------------------------------------------
powershell -NoProfile -Command "Get-Content -Path '%~dp0data\service.log' -Tail 40 -Encoding UTF8"
echo ------------------------------------------------------------
echo 按任意键用记事本打开完整日志...
pause >nul
start "" notepad "%~dp0data\service.log"
