@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Uploading Standard and Pro editions to GitHub...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0upload_github.ps1"
echo.
pause
