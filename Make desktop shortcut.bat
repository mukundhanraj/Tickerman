@echo off
cd /d "%~dp0"
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Tickerman.lnk');$s.TargetPath='%~dp0Start Tickerman.bat';$s.WorkingDirectory='%~dp0';$s.IconLocation='shell32.dll,43';$s.Save()"
echo A "Tickerman" shortcut is now on your desktop.
pause
