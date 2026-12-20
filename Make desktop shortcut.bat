@echo off
cd /d "%~dp0"
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Gains.lnk');$s.TargetPath='%~dp0Start Gains.bat';$s.WorkingDirectory='%~dp0';$s.IconLocation='shell32.dll,43';$s.Save()"
echo A "Gains" shortcut is now on your desktop.
pause
