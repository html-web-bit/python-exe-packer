@echo off
setlocal EnableExtensions
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
cd /d "%~dp0"

set "PY=venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"

echo ============================================================
echo  Python EXE Packer - Unit / Regression Tests
echo  Workdir: %CD%
echo ============================================================
echo.

echo [1/3] Checking dependencies (Pillow, PyInstaller)...
"%PY%" -c "import PIL, PyInstaller" 2>nul
if errorlevel 1 (
  echo Installing missing dependencies, please wait...
  "%PY%" -m pip install -q pillow pyinstaller
  if errorlevel 1 (
    echo.
    echo [ERROR] Dependency installation failed. Check network or pip.
    pause
    exit /b 1
  )
)

echo [2/3] Running unittest discovery (test_*.py)...
echo.
"%PY%" -m unittest discover -s tests -p "test_*.py" -v > unit_test_result.txt 2>&1
set "RC=%ERRORLEVEL%"
type unit_test_result.txt
echo.
echo ------------------------------------------------------------
if "%RC%"=="0" (
  echo [RESULT] ALL UNIT TESTS PASSED.
) else (
  echo [RESULT] UNIT TESTS FAILED, exit code %RC%.
)
echo Full log: unit_test_result.txt
echo ------------------------------------------------------------
echo.
echo [3/3] Real-build integration test is separate:
echo       double-click run_integration_test.bat
echo.
pause
exit /b %RC%
