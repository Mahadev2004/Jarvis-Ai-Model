@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "PYTHONHOME="
set "PYTHONPATH="
set "LIVE=%LOCALAPPDATA%\JarvisAbhay\87ae1c6c50\venv\Scripts\python.exe"
set "PY=.venv-classic\Scripts\python.exe"
if exist "%PY%" goto install
if exist "%LIVE%" (
  "%LIVE%" -m venv .venv-classic
) else (
  py -3 -m venv .venv-classic
)
if errorlevel 1 goto fail
:install
"%PY%" -m pip install --disable-pip-version-check -r requirements-offline.txt
if errorlevel 1 goto fail
set "JARVIS_STT=tinyasr"
"%PY%" main.py --prepare
if errorlevel 1 goto fail
if exist "%LIVE%" (
  "%LIVE%" -m stt.runtime_setup
  if errorlevel 1 goto fail
)
echo Ready. Start offline voice with Start-Offline.cmd.
popd
if not defined JARVIS_UNATTENDED pause
exit /b 0
:fail
echo Setup failed. Check the message above and retry with internet access.
popd
if not defined JARVIS_UNATTENDED pause
exit /b 1
