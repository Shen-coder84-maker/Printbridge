@echo off
set PORT=18080
net session >nul 2>&1
if errorlevel 1 (
    echo [!] 需要管理员权限，请右键“以管理员身份运行”。
    pause
    exit /b 1
)
netsh advfirewall firewall delete rule name="PrintBridge 18080" >nul 2>&1
netsh advfirewall firewall add rule name="PrintBridge 18080" dir=in action=allow protocol=TCP localport=%PORT% profile=private,domain
if errorlevel 1 (
    echo [x] 添加规则失败
) else (
    echo [√] 已放行 TCP %PORT% 入站（专用/域网络）
    echo     手机与电脑需在同一 WiFi 下，且网络类型为“专用网络”。
)
pause
