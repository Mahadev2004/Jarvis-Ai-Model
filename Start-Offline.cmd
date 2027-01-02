@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "PYTHONHOME="
set "PYTHONPATH="
if not exist ".venv-classic\Scripts\python.exe" (
  echo Run Setup-TinyASR.cmd once while online.
  pause
  exit /b 1
)
".venv-classic\Scripts\python.exe" main.py
if errorlevel 1 pause
popd
