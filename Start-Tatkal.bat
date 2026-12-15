@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" start_local.py %*
    goto finish
)
py -3.12 -V >nul 2>&1
if not errorlevel 1 (
    py -3.12 start_local.py %*
    goto finish
)
python -c "import sys; sys.exit(sys.version_info[:2] != (3, 12))" >nul 2>&1
if errorlevel 1 (
    echo Install 64-bit Python 3.12 from python.org with the Python Launcher enabled.
    popd
    pause
    exit /b 1
)
python start_local.py %*
:finish
set "result=%errorlevel%"
popd
if not "%result%"=="0" (
    echo See the local setup and troubleshooting section of README.md.
    pause
)
exit /b %result%
