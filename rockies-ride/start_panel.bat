@echo off
rem Starts the iPad control panel (keep this window open while you use it)
cd /d "%~dp0"
call .venv\Scripts\activate.bat
start "" http://127.0.0.1:8765
python -m panel.app
pause
