@echo off
setlocal EnableExtensions
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
cd /d "%~dp0"

set "PY=venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"

echo ============================================================
echo  Python EXE Packer - Integration Test
echo  Real PyInstaller build + PE resource verification.
echo  This may take several minutes.
echo ============================================================
echo.

echo [1/2] Checking dependencies (Pillow, PyInstaller, pefile)...
"%PY%" -c "import PIL, PyInstaller, pefile" 2>nul
if errorlevel 1 (
  echo Installing missing dependencies, please wait...
  "%PY%" -m pip install -q pillow pyinstaller pefile
  if errorlevel 1 (
    echo.
    echo [ERROR] Dependency installation failed. Check network or pip.
    pause
    exit /b 1
  )
)

echo [2/2] Running integration test...
echo.
"%PY%" tests\integration_test.py > integration_test_result.txt 2>&1
set "RC=%ERRORLEVEL%"
type integration_test_result.txt
echo.
echo ------------------------------------------------------------
if "%RC%"=="0" (
  echo [RESULT] INTEGRATION TEST PASSED.
) else (
  echo [RESULT] INTEGRATION TEST FAILED, exit code %RC%.
)
echo Full log: integration_test_result.txt
echo ------------------------------------------------------------
pause
exit /b %RC%
