@echo off
cd /d "%~dp0"
echo ============ PrintBridge 自检 ============
echo.
echo [1] 服务是否在运行：
curl -s -m 4 http://127.0.0.1:18080/api/ping
echo.
echo.
echo [2] 当前打印机列表：
if exist "PrintBridge.exe" (
  "PrintBridge.exe" --printers
) else (
  echo   需要在 PrintBridge-Windows 目录下运行
)
echo.
echo [3] 本机 IP（手机要填这个 IP）：
ipconfig | findstr /i "IPv4"
echo.
echo [4] 防火墙规则：
netsh advfirewall firewall show rule name="PrintBridge 18080" | findstr /i "Rule Name 规则名称 Enabled 已启用 LocalPort 本地端口"
echo.
echo [5] 最近日志：
if exist "data\service.log" (
  powershell -NoProfile -Command "Get-Content -Path '%~dp0data\service.log' -Tail 8 -Encoding UTF8"
) else (
  echo   还没有日志，说明服务从未在这台机器上启动过。
)
echo.
echo 若 [1] 没有返回，说明服务没运行：先运行【启动服务.bat】，
echo 再不行看【查看日志.bat】里的报错。
pause
