@echo off
rem Starts the control panel automatically when you log in to Windows
set LNK=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Rockies Ride Panel.lnk
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%LNK%');$s.TargetPath='%~dp0start_panel.bat';$s.WorkingDirectory='%~dp0';$s.WindowStyle=7;$s.Save()"
echo The control panel will now start when you log in.
pause
