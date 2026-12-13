@echo off
setlocal
cd /d "%~dp0"
py -3 -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
  echo PyInstaller must be installed in an approved Python environment.
  echo Example: py -3 -m pip install pyinstaller
  exit /b 1
)
py -3 -m pip install -r requirements.txt
if errorlevel 1 exit /b 1
py -3 -m unittest -v
if errorlevel 1 exit /b 1
py -3 -m PyInstaller --noconfirm --clean --onedir --name RelaySafe --add-data "ui.html;." app.py
if errorlevel 1 exit /b 1
echo Built dist\RelaySafe\RelaySafe.exe. Copy the entire folder.
