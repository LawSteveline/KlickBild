@echo off
cd /d "%~dp0"
if not exist .venv\ok (
    echo Erste Einrichtung, bitte warten...
    py -3 -m venv .venv || python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt || (pause & exit /b 1)
    echo ok> .venv\ok
)
start "" .venv\Scripts\pythonw.exe klickbild.py
