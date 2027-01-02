@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "JARVIS_LAUNCH_CHECK=1"
set "PYTHONPATH="
set "PYTHONHOME="
if defined VIRTUAL_ENV (
    python -c "import sys;sys.exit(not ((3,11) <= sys.version_info[:2] <= (3,13) and sys.maxsize > 2**32))" >nul 2>&1
    if not errorlevel 1 goto active
)
for %%V in (3.11 3.12 3.13) do (
    py -%%V -c "import sys;sys.exit(sys.maxsize < 2**32)" >nul 2>&1
    if not errorlevel 1 (
        py -%%V jarvis.py %*
        goto done
    )
)
python -c "import sys;sys.exit(not ((3,11) <= sys.version_info[:2] <= (3,13) and sys.maxsize > 2**32))" >nul 2>&1
if not errorlevel 1 goto active
echo Install 64-bit Python 3.11, 3.12 or 3.13 from python.org and run this launcher again.
set "rc=1"
goto finish
:active
python jarvis.py %*
:done
set "rc=%errorlevel%"
:finish
popd
if not defined JARVIS_UNATTENDED if not "%rc%"=="0" pause
exit /b %rc%
