@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "LIVE=%LOCALAPPDATA%\JarvisAbhay\87ae1c6c50\venv\Scripts\python.exe"
if not exist "%LIVE%" (
  echo Start JARVIS once before setting up desktop voice.
  pause
  exit /b 1
)
if not defined JARVIS_UNATTENDED set "INTERACTIVE_VOICE=1"
set "JARVIS_UNATTENDED=1"
call Setup-TinyASR.cmd
if errorlevel 1 goto fail
"%LIVE%" -X utf8 vision\wake_bridge.py
if errorlevel 1 goto fail
echo Ready. Restart JARVIS and enable Wake Word in F8 if it is off.
if defined INTERACTIVE_VOICE pause
exit /b 0
:fail
echo Voice setup did not finish. Check the error above.
if defined INTERACTIVE_VOICE pause
exit /b 1
