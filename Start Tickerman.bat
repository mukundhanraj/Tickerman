@echo off
title Tickerman research dashboard
cd /d "%~dp0"
set PYTHONUTF8=1
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (where python >nul 2>nul && python -c "import sys" >nul 2>nul && set "PY=python")
if not defined PY goto nopython
if not exist "settings.bat" copy "settings.example.bat" "settings.bat" >nul
if exist "settings.bat" call "settings.bat"
echo Starting Tickerman... your browser will open at http://127.0.0.1:8000
echo Keep this window open while you use the dashboard. Close it to stop.
%PY% app.py
pause
exit /b

:nopython
echo.
echo Tickerman needs Python (free). Installing it now with Windows Package Manager...
winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
echo.
echo If that worked, close this window and double-click "Start Tickerman" again.
echo If it did not, install Python from https://www.python.org/downloads/ (tick "Add python.exe to PATH").
pause
