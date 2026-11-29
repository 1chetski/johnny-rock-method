@echo off
rem One-time Google Drive / YouTube sign-in
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python scripts\connect_google.py
pause
