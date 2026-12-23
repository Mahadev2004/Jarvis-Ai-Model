@echo off
setlocal DisableDelayedExpansion
title Mark - JARVIS

cd /d "%~dp0"
if errorlevel 1 goto folder_missing
if not exist "%~dp0.venv-mark\Scripts\python.exe" goto environment_missing
if not exist "%~dp0tools\mark_launcher.py" goto launcher_missing

rem Ignore Python-path overrides only within this launcher process tree.
set "PYTHONHOME="
set "PYTHONPATH="
"%~dp0.venv-mark\Scripts\python.exe" "%~dp0tools\mark_launcher.py" %*
set "MarkExitCode=%errorlevel%"
goto finished

:folder_missing
echo Could not open the Mark folder beside this launcher.
set "MarkExitCode=1"
goto finished

:environment_missing
echo Mark's .venv-mark Python environment was not found.
echo Complete the environment and dependency setup before launching Mark.
set "MarkExitCode=1"
goto finished

:launcher_missing
echo tools\mark_launcher.py was not found. Reinstall the Easy Launch pack.
set "MarkExitCode=1"

:finished
if not "%MarkExitCode%"=="0" if "%~1"=="" (
    echo.
    echo Mark did not finish normally. Review the output above.
    pause
)
exit /b %MarkExitCode%
