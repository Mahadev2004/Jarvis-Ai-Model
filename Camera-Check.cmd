@echo off
setlocal
set "PYTHONPATH="
set "PYTHONHOME="
set "APP=%LOCALAPPDATA%\JarvisAbhay\87ae1c6c50"
if not exist "%APP%\venv\Scripts\python.exe" (
  echo Run Start-JARVIS.cmd from the main JARVIS folder first.
  pause
  exit /b 1
)
pushd "%APP%\live" || exit /b 1
"%APP%\venv\Scripts\python.exe" -X utf8 "%~dp0vision\camera_check.py"
if errorlevel 1 pause
popd
