@echo off
rem Python -> EXE Packer launcher (ASCII only for cmd compatibility)
cd /d "%~dp0"
if not exist "venv\Scripts\python.exe" (
    echo First run: creating virtual environment...
    py -3 -m venv venv 2>nul || python -m venv venv
)
venv\Scripts\python.exe -c "import PIL, PyInstaller" 2>nul
if errorlevel 1 (
    echo Installing dependencies: pillow / pyinstaller ...
    venv\Scripts\python.exe -m pip install pillow pyinstaller --disable-pip-version-check
)
start "" "venv\Scripts\pythonw.exe" exe_packer.py
