@echo off
chcp 936 >nul
cd /d "%~dp0"

net session >nul 2>&1
if errorlevel 1 (
  echo ============================================================
  echo  [X] 需要管理员权限，请右键 -^> 以管理员身份运行
  echo ============================================================
  pause
  exit /b 1
)

if not exist "..\_build\PrintBridge\PrintBridge.exe" (
  echo [X] 找不到新版本目录：..\_build\PrintBridge\
  pause
  exit /b 1
)

echo 停止服务...
sc stop PrintBridge >nul 2>&1
ping -n 7 127.0.0.1 >nul
taskkill /F /IM PrintBridge.exe >nul 2>&1
ping -n 2 127.0.0.1 >nul

echo 复制新版本到当前目录...
xcopy "..\_build\PrintBridge\*" "." /E /Y /I >nul
if errorlevel 1 (
  echo [X] 复制失败，可能文件仍被占用。请重试，或先重启电脑。
  pause
  exit /b 1
)

echo 启动服务...
sc start PrintBridge >nul 2>&1
ping -n 7 127.0.0.1 >nul

echo.
echo ---- 服务状态 ----
sc query PrintBridge | findstr /i "STATE"
echo.
echo ---- 接口探活 ----
curl -s -m 5 http://127.0.0.1:18080/api/ping
echo.
echo.
echo 完成。Word/Excel/PPT 现在会先用 LibreOffice 转 PDF 再打印，
echo 因此也支持页码与纵向/横向。
pause
