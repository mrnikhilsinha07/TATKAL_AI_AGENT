@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    echo Run Setup-Tatkal.bat first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" start_local.py --stop
set "result=%errorlevel%"
popd
if not "%result%"=="0" pause
exit /b %result%
