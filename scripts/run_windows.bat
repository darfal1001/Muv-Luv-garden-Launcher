@echo off
cd /d "%~dp0\.."
where pythonw >nul 2>nul && (start "" pythonw garden_launcher.py & exit /b)
where pyw >nul 2>nul && (start "" pyw garden_launcher.py & exit /b)
python garden_launcher.py || (echo Python 3 is not installed. Get it from https://www.python.org/downloads/ & pause)
