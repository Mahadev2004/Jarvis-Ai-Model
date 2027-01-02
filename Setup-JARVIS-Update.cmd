@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "PYTHONPATH="
set "PYTHONHOME="
set "LIVE=%LOCALAPPDATA%\JarvisAbhay\87ae1c6c50\venv\Scripts\python.exe"
if not exist "%LIVE%" (
  echo Start JARVIS once, quit from the widget and run this update again.
  goto fail
)
if not defined JARVIS_UNATTENDED set "SHOW_RESULT=1"
set "JARVIS_UNATTENDED=1"
call Setup-Voice.cmd
if errorlevel 1 goto fail
echo Preparing gesture tools and checking the hand model without opening the webcam...
"%LIVE%" -I -X utf8 vision\air_camera.py --prepare
if errorlevel 1 goto fail
"%LIVE%" -X utf8 -c "from vision.air_camera import PYTHON; import subprocess; subprocess.run([str(PYTHON),'-I','-X','utf8','vision/air_camera.py','--test'],check=True)"
if errorlevel 1 goto fail
echo Setup complete. Run Camera-Check.cmd and Check-WakeWord.cmd separately, then Start-JARVIS.cmd.
if defined SHOW_RESULT pause
popd
exit /b 0
:fail
echo Setup did not complete. See the error above.
if not defined GITHUB_ACTIONS pause
popd
exit /b 1
