#!/bin/sh
# Adds "Muv-Luv Girls Garden X" to your application menu.
set -e
DIR="$(cd "$(dirname "$0")/.." && pwd)"
if [ -x "$DIR/dist/GardenLauncher" ]; then EXEC="\"$DIR/dist/GardenLauncher\""
else EXEC="python3 \"$DIR/garden_launcher.py\""; fi
ICON_DIR="$HOME/.local/share/icons/hicolor/256x256/apps"
mkdir -p "$HOME/.local/share/applications" "$ICON_DIR"
cp "$DIR/assets/icon.png" "$ICON_DIR/garden-launcher.png"
cat > "$HOME/.local/share/applications/garden-launcher.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=Muv-Luv Girls Garden X
Comment=Launcher and updater
Exec=$EXEC
Icon=garden-launcher
Terminal=false
Categories=Game;
DESK
echo "Menu entry installed."
