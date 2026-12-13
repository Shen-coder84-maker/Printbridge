@echo off
rem ASCII launcher: starts the guard without a visible console.
rem Used by automation (WMI/explorer) so the service does not belong to the caller's process tree.
cd /d "%~dp0"
if exist "stop.flag" del /q "stop.flag" >nul 2>&1
if exist "guard.vbs" (
    start "" wscript.exe "%~dp0guard.vbs"
) else (
    start "" wscript.exe "%~dp0autostart.vbs"
)
