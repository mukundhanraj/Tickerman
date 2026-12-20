@echo off
cd /d "%~dp0"
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
echo Installing the Anthropic library for AI summaries...
%PY% -m pip install --upgrade anthropic
echo.
echo Next: get a Claude API key at https://console.anthropic.com (separate from claude.ai),
echo then open settings.bat in Notepad and put it after "set ANTHROPIC_API_KEY=" (remove the "rem").
pause
