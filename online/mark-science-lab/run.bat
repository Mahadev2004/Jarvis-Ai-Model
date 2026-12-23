@echo off
cd /d "%~dp0"
where py >nul 2>&1
if %errorlevel%==0 (
  py -3 server.py --open-browser
) else (
  python server.py --open-browser
)
if errorlevel 1 (
  echo.
  echo Python 3.10 or later is required. Install from https://python.org
  pause
)
