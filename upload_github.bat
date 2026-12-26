@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
echo Uploading Standard and Pro editions to GitHub...
powershell -NoProfile -ExecutionPolicy Bypass -File "upload_github.ps1"
set "RC=%ERRORLEVEL%"
echo.
pause
exit /b %RC%
