@echo off
setlocal
set "LIVE=%LOCALAPPDATA%\JarvisAbhay\87ae1c6c50"
if not exist "%LIVE%\venv\Scripts\python.exe" (
  echo Start JARVIS once and run Setup-Voice.cmd first.
  pause
  exit /b 1
)
pushd "%LIVE%\live" || exit /b 1
"%LIVE%\venv\Scripts\python.exe" -X utf8 "%~dp0vision\check_wake.py" --mic
popd
pause
