@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe py -3.11 -m venv .venv
if errorlevel 1 exit /b 1
.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
if errorlevel 1 exit /b 1
pushd frontend
call npm ci
set "result=%errorlevel%"
popd
if not "%result%"=="0" exit /b %result%
echo Setup complete. Run start.cmd.
