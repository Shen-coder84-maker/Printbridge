Option Explicit
' PrintBridge 守护进程：隐藏窗口常驻；服务意外退出后自动重启（失败递增退避）
' 停止服务：运行【停止服务.bat】（它会留下 stop.flag，下次启动服务时自动清除）
Dim sh, fso, dir, cmdLine, rc, n, fails, waitMs, t0
Set sh  = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
dir = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = dir

' --service 表示以服务模式静默运行（不弹窗、不开浏览器）
If fso.FileExists(dir & "\PrintBridge.exe") Then
    cmdLine = """" & dir & "\PrintBridge.exe"" --service"
Else
    cmdLine = "python """ & dir & "\server.py"" --service"
End If

n = 0
fails = 0
Do
    If fso.FileExists(dir & "\stop.flag") Then
        Log "收到 stop.flag，守护退出"
        Exit Do
    End If

    n = n + 1
    Log "第 " & n & " 次启动服务"
    t0 = Timer
    On Error Resume Next
    rc = sh.Run(cmdLine, 0, True)
    If Err.Number <> 0 Then
        Log "启动失败：" & Err.Number & " " & Err.Description
        Err.Clear
    End If
    On Error Goto 0
    Log "服务退出，返回码 " & rc & "，运行 " & Round(Timer - t0) & " 秒"

    If rc = 99 Then
        Log "已有实例在运行，守护退出"
        Exit Do
    End If

    ' 正常运行超过 60 秒后再挂，视为偶发，重置退避
    If (Timer - t0) > 60 Then fails = 0
    fails = fails + 1
    waitMs = 5000
    If fails > 1 Then waitMs = 5000 * fails
    If waitMs > 30000 Then waitMs = 30000
    WScript.Sleep waitMs
Loop

Sub Log(msg)
    On Error Resume Next
    Dim f
    Set f = fso.OpenTextFile(dir & "\guard.log", 8, True)
    f.WriteLine Now & "  " & msg
    f.Close
End Sub
