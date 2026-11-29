@echo off
rem Rockies Ride - one-time install of the Python parts (double-click me)
cd /d "%~dp0"
where py >nul 2>nul || (echo Python is not installed. See README step 3. & pause & exit /b 1)
if not exist .venv py -3.12 -m venv .venv || py -3 -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
echo.
echo Done. Next: README step 5 (connect Google Drive).
pause
