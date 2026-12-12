' Launch watchdog_cron.bat without showing a console window.
' Task Scheduler + .bat always flashes a cmd window; WScript.Shell.Run(..., 0) hides it.
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
bat = fso.GetParentFolderName(WScript.ScriptFullName) & "\watchdog_cron.bat"
sh.Run """" & bat & """", 0, False
