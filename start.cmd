@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
if not exist "scripts\start_web.py" goto incomplete
if not exist "web\dist\index.html" goto incomplete
if exist "runtime\python.exe" goto embedded
if exist ".venv\Scripts\python.exe" goto dependencies
if /i "%~1"=="--stop" exit /b 0
echo Preparing a local Python environment...
py -3.12 -m venv .venv 2>nul
if not errorlevel 1 goto dependencies
python -c "import sys;sys.exit(not ((3,10) <= sys.version_info[:2] <= (3,12)))" 2>nul
if errorlevel 1 goto needpython
python -m venv .venv
if errorlevel 1 goto needpython
:dependencies
set "PY=.venv\Scripts\python.exe"
if /i "%~1"=="--stop" goto run
"%PY%" -c "import fastapi,uvicorn,pydantic; assert hasattr(pydantic.BaseModel,'model_dump')" >nul 2>&1
if not errorlevel 1 goto run
echo Installing Web dependencies from requirements-lite.txt ...
"%PY%" -m pip install --disable-pip-version-check -r requirements-lite.txt
if errorlevel 1 goto fail
goto run
:embedded
set "PY=runtime\python.exe"
set "ZHIWEI_PORTABLE=1"
:run
"%PY%" -B -X utf8 scripts\start_web.py %*
if errorlevel 1 goto fail
exit /b 0
:needpython
echo Python 3.10-3.12 is required for source installations.
echo Or download the Windows x64 ZIP with Python included.
goto fail
:incomplete
echo Please fully extract the ZIP file before running start.cmd.
:fail
echo https://github.com/windymastter/zhiwei/releases/latest
pause
exit /b 1
