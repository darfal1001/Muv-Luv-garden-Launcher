#!/bin/sh
set -e
cd "$(dirname "$0")/.."
python3 -m venv .buildenv
. .buildenv/bin/activate
pip install --upgrade pyinstaller pillow certifi
pyinstaller --noconfirm --onefile --windowed --name GardenLauncher --icon assets/icon.ico --add-data "assets/background.png:assets" --add-data "assets/icon.png:assets" garden_launcher.py
echo "Done: dist/GardenLauncher"
