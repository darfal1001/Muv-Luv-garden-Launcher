@echo off
cd /d "%~dp0\.."
python -m pip install --upgrade pyinstaller pillow certifi || goto :err
python -m PyInstaller --noconfirm --onefile --windowed --name GardenLauncher --icon assets\icon.ico --add-data "assets\background.png;assets" --add-data "assets\icon.png;assets" garden_launcher.py || goto :err
echo.
echo Done: dist\GardenLauncher.exe
pause
exit /b 0
:err
echo Build failed.
pause
exit /b 1
