@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
if defined VIRTUAL_ENV goto active
for %%V in (3.11 3.12 3.13) do (
    py -%%V -c "import sys" >nul 2>&1
    if not errorlevel 1 (
        py -%%V jarvis.py %*
        goto done
    )
)
:active
python jarvis.py %*
:done
pause
