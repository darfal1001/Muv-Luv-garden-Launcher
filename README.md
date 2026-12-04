<div align="center">

<img src="assets/icon.png" width="96" alt="Garden Launcher icon">

# Garden Launcher

**An unofficial launcher and auto-updater for _Muv-Luv Girls Garden X_ (EROLABS PC build), for Windows and Linux.**

One button: **Install** → **Update** → **Start Game**, like the Honkai: Star Rail launcher.

[![Build](https://github.com/darfal1001/Muv-Luv-garden-Launcher/actions/workflows/build.yml/badge.svg)](https://github.com/darfal1001/Muv-Luv-garden-Launcher/actions/workflows/build.yml)
[![Latest release](https://img.shields.io/github/v/release/darfal1001/Muv-Luv-garden-Launcher?label=download)](https://github.com/darfal1001/Muv-Luv-garden-Launcher/releases/latest)
![Platforms](https://img.shields.io/badge/platform-Windows%20%7C%20Linux-informational)
![Python](https://img.shields.io/badge/python-3.9%2B-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

<img src="docs/screenshot-update.png" width="760" alt="Garden Launcher showing an available update">

</div>

---

## Features

- **Works out of the box.** The EROLABS download link and game page are built in.
- **Finds new builds automatically.** EROLABS gives each build its own file name (e.g. `1204_2_1_MuvLuvGirlsGardenX.zip`), so the launcher searches the EROLABS download server for newer names, as well as watching the current file.
- **One-click updates.** Downloads with a progress bar, speed and time left. Pause and resume work, including after a restart.
- **Installs for you.** Runs `.exe`/`.msi` installers, or extracts `.zip` builds over your game folder.
- **Linux support.** Runs the game and installer through **Proton (umu-launcher)** or **Wine**, in its own prefix, with optional GameMode.
- **Background checks.** Re-checks on a timer, sends a desktop notification, and can download updates automatically.
- **Finds your existing install.** Searches the Windows registry, Program Files and Wine prefixes.
- **Command-line mode.** `--check`, `--update` and `--play` for scripts, cron or Steam shortcuts.
- **Lightweight.** One Python file using only the standard library. A prebuilt `.exe` is available too.
- **Game artwork.** The official key art is the default background, and you can swap in your own.

<p align="center">
  <img src="docs/screenshot-ready.png" width="49%" alt="Ready to play">
  <img src="docs/screenshot-menu.png" width="49%" alt="Menu">
</p>

## Download

Get the latest build from **[Releases](https://github.com/darfal1001/Muv-Luv-garden-Launcher/releases/latest)**:

| Platform | File |
|---|---|
| Windows 10/11 | `GardenLauncher.exe` |
| Linux x86_64 | `GardenLauncher-linux-x86_64` (run `chmod +x` on it first) |
| Any OS with Python | `garden_launcher.py` |

> **Windows SmartScreen** may warn that the app is unrecognized, because it isn't code-signed. Click **More info → Run anyway**. You can also build it yourself from source (see below).

## Getting started

1. **Run the launcher.**
2. **Game not installed yet?** Click **Install Game**.
   **Already installed?** The launcher usually finds it on its own. If it doesn't, use **☰ → Find installed game**. Then use **☰ → Check for updates**, and answer **Yes** when it asks whether you're on the latest version, so it won't download the game again.
3. Click **Start Game**. 🎮

The download link is already set up. If a new build ever isn't found automatically, copy the link from the [EROLABS game page](https://www.ero-labs.com/en/game/muv-luv-girls-garden-x) (**PC download → Copy link address**), then paste it into **☰ → Settings → Updates → PC download link**.

### Linux

Install Tkinter and a Wine runner:

```bash
# Debian/Ubuntu
sudo apt install python3 python3-tk wine
# Arch
sudo pacman -S python tk umu-launcher
# Fedora
sudo dnf install python3 python3-tkinter wine
```

The launcher uses `umu-run` (Proton) if it's installed, and falls back to `wine` otherwise. The game prefix lives in `~/.local/share/garden-launcher/prefix`. To add a menu entry, run `scripts/install_linux.sh`.

**Steam Deck / Steam:** add `GardenLauncher-linux-x86_64 --play` (or `garden_launcher.py --play`) as a non-Steam game. It updates the game if needed, then starts it.

## How it works

EROLABS doesn't publish an update API, and each PC build gets its own file name:

```
https://stat-r.nwmtfw.com/exe/1204_2_1_MuvLuvGirlsGardenX.zip
                              ^^^^ ^ ^
                              date build numbers
```

So in **auto** mode (the default), each check does this:

```
1. search   ──► try names for every day since the known build (up to tomorrow),
                with nearby build numbers (2_1 → 2_2, 2_3, 3_0 …), 8 at a time
                (days already searched are skipped, so routine checks take ~15 quick requests)
2. fingerprint the newest file found: name + ETag + Last-Modified + size
3. fingerprint ≠ last installed?  ──► "Update"
4. update   ──► download (resumable) ──► unpack the zip over your game folder ──► save
```

When you update, the zip is mapped onto your **existing** game folder: the folder in the zip that contains the game's `.exe` lands on top of your install. If the zip only holds a setup program, that program is run instead.

The game also downloads its own content patches once it's running. This launcher handles **client** updates, the ones that would otherwise mean downloading a new installer from the EROLABS site.

Other modes: **direct** only watches the one link you gave it. **page** finds the link on a web page using a regex.

## Settings

| Setting | Description |
|---|---|
| PC download link | The newest known EROLABS build. It updates itself when a newer build is found. |
| Mode | `auto` (search for newer builds, the default), `direct` or `page` |
| Auto-check (minutes) | How often to re-check while the launcher is open. `0` turns it off. |
| Auto-download updates | Install updates as soon as they're found |
| Launch arguments | Extra arguments passed to the game |
| Background image | Leave empty for the built-in artwork, or choose your own PNG/GIF |
| Linux → Runner | `auto`, `umu`, `wine` or `custom` |
| Linux → Proton path | A specific Proton build for umu, e.g. GE-Proton |
| Linux → Extra env | e.g. `DXVK_HUD=fps`, `PROTON_ENABLE_WAYLAND=1` |

| | Windows | Linux |
|---|---|---|
| Config | `%APPDATA%\GardenLauncher\config.json` | `~/.config/garden-launcher/config.json` |
| Downloads, logs, prefix | `%LOCALAPPDATA%\GardenLauncher\` | `~/.local/share/garden-launcher/` |

## Command line

```bash
garden_launcher.py            # open the GUI
garden_launcher.py --check    # exit code 0 = up to date, 10 = update available, 1 = error
garden_launcher.py --update   # download and install if an update is available
garden_launcher.py --play     # update if needed, then start the game
garden_launcher.py --config   # print the config file path
```

## Building from source

Requires Python 3.9+ with Tkinter.

```bash
git clone https://github.com/darfal1001/Muv-Luv-garden-Launcher.git
cd Muv-Luv-garden-Launcher
python garden_launcher.py          # run directly

# standalone executables (PyInstaller)
scripts\build_windows.bat          # → dist\GardenLauncher.exe
./scripts/build_linux.sh           # → dist/GardenLauncher
```

To have GitHub Actions build both and attach them to a release, push a version tag:

```bash
git tag v1.0.1 && git push origin v1.0.1
```

## Troubleshooting

| Problem | Fix |
|---|---|
| *A new build is out but the launcher doesn't see it* | EROLABS may have used an unexpected file name. Paste the new link into Settings, and please [open an issue](../../issues) with the file name. |
| *"That link opens a web page"* | You pasted the page address. Copy the **download** link instead. |
| *HTTP 403 / 410* | The link has expired (EROLABS may use time-limited links). Copy a fresh one, and please [open an issue](../../issues) so expiring links can be handled automatically. |
| *Game won't start on Linux* | Check `~/.local/share/garden-launcher/logs/game.log`. Try runner `umu` with GE-Proton. |
| *Installer needs admin rights* | Windows asks for permission (UAC) automatically. |

## Contributing

Issues and pull requests are welcome. Information about how EROLABS serves the PC client is especially useful, such as the link format (with tokens removed) and the headers the server returns.

## Disclaimer

Garden Launcher is a fan-made tool and is **not affiliated with or endorsed by** EROLABS, MOEDOKI, aNCHOR or Shiravune. It only downloads the official, publicly served game files from EROLABS' own download server. It doesn't modify the game, bypass purchases or touch your account. *Muv-Luv*, the *Muv-Luv Girls Garden* key art used as the default background (`assets/background.png`), the game icon, and all related names and artwork belong to their respective owners. The app icon (`assets/icon.ico`, `assets/icon.png`) is taken from the official launcher. The MIT license covers the launcher's code only, not that artwork. The game is for adults (18+) only.

## License

[MIT](LICENSE). This covers the code only; see [Disclaimer](#disclaimer) for the artwork.
