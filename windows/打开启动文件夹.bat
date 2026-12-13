@echo off
echo 即将打开"启动"文件夹。
echo 把本目录下【守护启动.vbs】的快捷方式放进去，即可开机自动运行。
echo.
echo 做法：右键 守护启动.vbs - 发送到 - 桌面快捷方式；
echo       再把桌面上的快捷方式拖进刚打开的"启动"文件夹。
echo.
pause
explorer "shell:startup"
