@echo off
chcp 936 >nul
cd /d "%~dp0"

net session >nul 2>&1
if errorlevel 1 (
  echo ============================================================
  echo  [X] 需要管理员权限
  echo      请右键本文件 -^> 以管理员身份运行
  echo ============================================================
  pause
  exit /b 1
)

set "EXE=%~dp0PrintBridge.exe"
if not exist "%EXE%" (
  echo [X] 当前目录找不到 PrintBridge.exe
  pause
  exit /b 1
)

echo ============================================================
echo  注册 Windows 服务：PrintBridge
echo  程序：%EXE%
echo ============================================================
echo.

rem 单选实例：先停掉手动启动的进程，避免端口/锁冲突
taskkill /F /IM PrintBridge.exe >nul 2>&1
if exist "%~dp0stop.flag" del /q "%~dp0stop.flag" >nul 2>&1

sc create PrintBridge binPath= "\"%EXE%\" --svc" start= auto DisplayName= "PrintBridge 打印服务" obj= LocalSystem
sc description PrintBridge "安卓手机 -> 局域网 -> USB 打印机；控制台 http://127.0.0.1:18080/"
rem 失败自动重启（原生能力，不依赖守护脚本）
sc failure PrintBridge reset= 86400 actions= restart/5000/restart/10000/restart/30000

echo.
echo 正在启动服务...
sc start PrintBridge >nul 2>&1
ping -n 8 127.0.0.1 >nul

echo.
echo ---- 服务状态 ----
sc query PrintBridge | findstr /i "STATE"
echo.
echo ---- 接口探活 ----
curl -s -m 5 http://127.0.0.1:18080/api/ping
echo.
echo.
echo 说明：
echo   1) 服务以 LocalSystem 运行，开机自启，不依赖登录，WorkBuddy 退出也不影响
echo   2) 若打印失败（LocalSystem 看不到用户打印机），改用你的账户运行：
echo        sc config PrintBridge obj= ".\%USERNAME%" password= "你的Windows登录密码"
echo        sc stop PrintBridge ^&^& sc start PrintBridge
echo   3) 卸载：右键【卸载服务.bat】以管理员运行
echo.
pause
