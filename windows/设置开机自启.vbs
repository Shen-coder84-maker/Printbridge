' 创建开机自启（把 PrintBridge 守护进程加入当前用户启动项）
Option Explicit
Dim sh, fso, dir, startup, lnk
Set sh  = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
dir = fso.GetParentFolderName(WScript.ScriptFullName)
startup = sh.SpecialFolders("Startup")

If Not fso.FileExists(dir & "\守护启动.vbs") Then
    MsgBox "找不到 守护启动.vbs，请把整个 PrintBridge-Windows 文件夹一起拷贝。", 48, "PrintBridge"
    WScript.Quit
End If

Set lnk = sh.CreateShortcut(startup & "\PrintBridge 打印服务.lnk")
lnk.TargetPath = "wscript.exe"
lnk.Arguments = """" & dir & "\守护启动.vbs"""
lnk.WorkingDirectory = dir
lnk.WindowStyle = 7
lnk.Description = "PrintBridge 局域网打印接收服务（后台常驻）"
lnk.Save
MsgBox "已设置开机自启，重启电脑后会自动在后台运行。" & vbCrLf & vbCrLf & "启动项位置：" & startup, 64, "PrintBridge"
