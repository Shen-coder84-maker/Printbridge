@echo off
cd /d "%~dp0"
echo ============================================================
echo  配置 PrintBridge 开机自动运行（当前用户，无需管理员）
echo ============================================================
echo.

rem 生成带真实安装路径的自启脚本
set "DIR=%~dp0"
set "DIR=%DIR:~0,-1%"

powershell -NoProfile -Command ^
  "$src = Join-Path '%DIR%' 'autostart.vbs'; $dst = Join-Path ([Environment]::GetFolderPath('Startup')) 'PrintBridge-自启.vbs';" ^
  "(Get-Content -Raw -Encoding UTF8 $src) -replace '__INSTALL_DIR__', ('%DIR%'.Replace('\','\\')) | Set-Content -Encoding UTF8 $dst;" ^
  "Write-Host ('已写入: ' + $dst)"

echo.
echo [OK] 已配置。下次登录 Windows 会自动检查并启动服务。
echo      若服务被意外结束，登录后会自动恢复（日常崩溃由守护进程 5 秒内拉起）。
echo.
echo 取消自启：删除上面路径下的 PrintBridge-自启.vbs 即可。
echo.
pause
