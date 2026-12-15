@echo off
setlocal
echo Preparing Tatkal AI Agent 1.0.0 ...
call "%~dp0Start-Tatkal.bat" --check
if errorlevel 1 exit /b 1
echo Setup complete. Starting the local dashboard ...
call "%~dp0Start-Tatkal.bat"
exit /b %errorlevel%
