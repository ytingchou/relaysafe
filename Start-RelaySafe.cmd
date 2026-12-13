@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if not errorlevel 1 (
  py -3 app.py %*
) else (
  where python >nul 2>&1
  if errorlevel 1 (
    echo Python 3.10 or newer is required. Use an approved Python installation.
    pause
    exit /b 1
  )
  python app.py %*
)
if errorlevel 1 pause
