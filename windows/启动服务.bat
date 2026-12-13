@echo off
cd /d "%~dp0"
if not exist "_internal" (
  echo ============================================
  echo  [X] 启动失败：缺少 _internal 文件夹
  echo.
  echo  不要只拷贝 PrintBridge.exe 这一个文件，
  echo  必须把整个 PrintBridge-Windows 文件夹一起拷走。
  echo ============================================
  pause
  exit /b 1
)
if not exist "PrintBridge.exe" (
  echo [X] 当前目录没有 PrintBridge.exe，请在 PrintBridge-Windows 目录内运行本文件。
  pause
  exit /b 1
)

echo 正在检查服务状态...
curl -s -m 2 http://127.0.0.1:18080/api/ping >nul 2>&1
if not errorlevel 1 (
  echo [i] 服务已经在后台运行了，直接为你打开控制台。
  start "" http://127.0.0.1:18080/
  ping -n 4 127.0.0.1 >nul
  exit /b 0
)

echo 正在启动 PrintBridge 打印服务（后台常驻，无窗口）...
if exist "stop.flag" del /q "stop.flag" >nul 2>&1
start "" wscript.exe "%~dp0守护启动.vbs"
ping -n 6 127.0.0.1 >nul

curl -s -m 3 http://127.0.0.1:18080/api/ping >nul 2>&1
if errorlevel 1 (
  echo.
  echo [!] 服务未能就绪，请运行【查看日志.bat】查看原因。
  echo     常见原因：防火墙拦截、端口被别的程序占用、缺少 VC 运行库。
) else (
  echo [OK] 服务已启动，正在打开控制台页面...
)
start "" http://127.0.0.1:18080/
ping -n 5 127.0.0.1 >nul
