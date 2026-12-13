@echo off
cd /d "%~dp0"
echo 正在停止 PrintBridge 打印服务...
> "%~dp0stop.flag" echo stop
taskkill /F /IM PrintBridge.exe >nul 2>&1
ping -n 7 127.0.0.1 >nul
taskkill /F /IM PrintBridge.exe >nul 2>&1
ping -n 2 127.0.0.1 >nul
echo.
echo [OK] 已停止，且不会被自动拉起。
echo 要恢复请双击【启动服务.bat】（它会清除停止标记）。
ping -n 4 127.0.0.1 >nul
