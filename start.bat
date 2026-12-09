@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo [Setup] Dang tao moi truong Python...
    python -m venv .venv
    .venv\Scripts\python.exe -m pip install -r requirements.txt
)
echo [Run] Dang mo X Japan Hot Scanner tai http://127.0.0.1:8088 ...
.venv\Scripts\python.exe run.py
pause
