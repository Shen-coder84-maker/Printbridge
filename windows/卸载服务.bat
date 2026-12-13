@echo off
chcp 936 >nul
cd /d "%~dp0"

net session >nul 2>&1
if errorlevel 1 (
  echo [X] 需要管理员权限，请右键 -^> 以管理员身份运行
  pause
  exit /b 1
)

echo 正在停止并删除服务 PrintBridge...
sc stop PrintBridge >nul 2>&1
ping -n 6 127.0.0.1 >nul
sc delete PrintBridge
echo.
echo 已删除。此后请用【启动服务.bat】手动启动（带守护进程）。
echo.
pause
