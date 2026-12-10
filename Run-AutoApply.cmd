@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Run-AutoApply.ps1"
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" echo Auto-apply stopped with an error.
pause
exit /b %RESULT%
