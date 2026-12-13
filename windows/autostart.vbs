Option Explicit
' PrintBridge autostart + self-heal (called at user logon from Startup folder).
' Safe to run repeatedly: only starts the guard when the service is not answering.
' __INSTALL_DIR__ is replaced with the real path by make_release.py / 配置开机自启.bat
Dim fso, sh, dir, ok, http
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh  = CreateObject("WScript.Shell")

dir = "__INSTALL_DIR__"

ok = False
On Error Resume Next
Set http = CreateObject("MSXML2.XMLHTTP")
http.Open "GET", "http://127.0.0.1:18080/api/ping", False
http.Send
If Err.Number = 0 Then
    If http.Status = 200 Then ok = True
End If
Err.Clear
On Error Goto 0

If ok Then
    WScript.Quit 0
End If

If fso.FileExists(dir & "\stop.flag") Then
    WScript.Quit 0
End If

sh.CurrentDirectory = dir
sh.Run "w" & "script.exe """ & dir & "\guard.vbs""", 0, False
