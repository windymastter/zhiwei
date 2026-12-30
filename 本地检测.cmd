@echo off
cd /d "%~dp0"
if not exist "models\chatgpt-detector-roberta-chinese\config.json" goto web
if not exist ".venv\Scripts\python.exe" goto web
".venv\Scripts\python.exe" -X utf8 scripts\demo.py
if errorlevel 1 pause
exit /b
:web
call "%~dp0start.cmd"
