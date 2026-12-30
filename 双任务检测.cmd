@echo off
cd /d "%~dp0"
if not exist "experiments\first-gpu\runs\ai-mixed-42\model.safetensors" goto web
if not exist ".venv\Scripts\python.exe" goto web
".venv\Scripts\python.exe" -X utf8 scripts\detect_trained.py
if errorlevel 1 pause
exit /b
:web
call "%~dp0start.cmd"
