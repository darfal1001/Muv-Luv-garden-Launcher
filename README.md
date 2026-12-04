<div align="center">

<img src="assets/icon.png" width="96" alt="Garden Launcher icon">

# Garden Launcher

**An unofficial launcher and auto-updater for _Muv-Luv Girls Garden X_ (EROLABS PC build), for Windows and Linux.**

One button: **Install**, then **Update** when a new build is out, then **Start Game**, like the Honkai: Star Rail launcher.

[![Build](https://github.com/darfal1001/Muv-Luv-garden-Launcher/actions/workflows/build.yml/badge.svg)](https://github.com/darfal1001/Muv-Luv-garden-Launcher/actions/workflows/build.yml)
[![Latest release](https://img.shields.io/github/v/release/darfal1001/Muv-Luv-garden-Launcher?label=download)](https://github.com/darfal1001/Muv-Luv-garden-Launcher/releases/latest)
![Platforms](https://img.shields.io/badge/platform-Windows%20%7C%20Linux-informational)
![Python](https://img.shields.io/badge/python-3.9%2B-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
![Built with AI](https://img.shields.io/badge/built%20with-AI-blueviolet)

<img src="docs/screenshot-update.png" width="760" alt="Garden Launcher showing an available update">

</div>

> **Built with heavy AI assistance.** Most of the code, docs and build setup were written with an AI assistant (Claude), then tested and published by me. Please report anything that looks off in [Issues](../../issues).

---

## Contents

- [What it does](#what-it-does)
- [Installing on Windows](#installing-on-windows)
- [Installing on Linux](#installing-on-linux)
- [First-time setup](#first-time-setup)
- [Everyday use](#everyday-use)
- [Updating the launcher itself](#updating-the-launcher-itself)
- [Uninstalling](#uninstalling)
- [Settings](#settings)
- [How update detection works](#how-update-detection-works)
- [Command line](#command-line)
- [Building from source](#building-from-source)
- [Troubleshooting](#troubleshooting)
- [Disclaimer](#disclaimer)

---

## What it does

Muv-Luv Girls Garden X on EROLABS is a Windows PC game. When a new version comes out, you would normally have to visit the EROLABS website, download the new build and unpack it yourself. Garden Launcher does this for you:

- It checks EROLABS for a new build each time you open it, and every hour while it stays open.
- When there is one, the big button changes to **Update**. One click downloads it and installs it over your existing game folder.
- When you are up to date, the button says **Start Game**.

It also:

- **Comes ready to use.** The EROLABS download link and game page are built in, so there's nothing to look up.
- **Finds new builds automatically.** EROLABS gives every build its own file name (for example `1204_2_1_MuvLuvGirlsGardenX.zip`). The launcher searches the EROLABS download server for newer names.
- **Downloads safely.** You see a progress bar, the speed and the time left. Downloads can be paused and resumed, even after closing the launcher.
- **Runs on Linux.** It starts the game through Proton (umu-launcher) or Wine, in a separate Wine prefix, with optional GameMode.
- **Finds an existing install.** It searches the usual places, or asks you where the game is.
- **Has a command-line mode.** Useful for scripts or for adding the game to Steam.

<p align="center">
  <img src="docs/screenshot-ready.png" width="49%" alt="Ready to play">
  <img src="docs/screenshot-menu.png" width="49%" alt="Menu">
</p>

---

## Installing on Windows

**Requirements:** Windows 10 or 11, 64-bit. Nothing else is needed. The launcher contains everything it needs, including Python.

1. Go to the **[Releases page](https://github.com/darfal1001/Muv-Luv-garden-Launcher/releases/latest)**.
2. Under **Assets**, download **`GardenLauncher.exe`**.
3. Move it somewhere permanent, for example `C:\Games\GardenLauncher\` or your Desktop. The launcher doesn't need an installer; this one file is the whole program.
4. Double-click `GardenLauncher.exe`.
5. Windows may show a blue **"Windows protected your PC"** (SmartScreen) window. This appears because the launcher is new and not code-signed, not because something is wrong. Click **More info**, then **Run anyway**. Windows only asks once.
6. Some antivirus programs also flag apps packaged this way (with PyInstaller) by mistake. If yours quarantines the file, restore it and add an exception. You can also check the file against the `SHA256SUMS.txt` on the Releases page, or [build it yourself](#building-from-source).
7. Optional: right-click `GardenLauncher.exe` and choose **Send to > Desktop (create shortcut)**, or pin it to Start.

Continue with [First-time setup](#first-time-setup).

---

## Installing on Linux

The game is a Windows game, so on Linux the launcher runs it through **Proton** (via umu-launcher, recommended) or **Wine**. You need one of them installed.

### Step 1: Install the requirements

Pick the commands for your distribution.

**Arch Linux, Manjaro, EndeavourOS**
```bash
sudo pacman -S tk umu-launcher
```
If `umu-launcher` isn't in your repositories, install it from the AUR (for example `yay -S umu-launcher`), or use Wine instead: `sudo pacman -S wine`.

**Ubuntu, Debian, Linux Mint, Pop!_OS**
```bash
sudo apt install python3 python3-tk wine
```

**Fedora**
```bash
sudo dnf install python3 python3-tkinter wine
```

**openSUSE**
```bash
sudo zypper install python3 python3-tk wine
```

`tk` / `python3-tk` is only needed if you run the Python script (Option B below). The standalone app (Option A) only needs Wine or umu-launcher.

### Step 2: Get the launcher

**Option A: standalone app (easiest)**

1. Go to the **[Releases page](https://github.com/darfal1001/Muv-Luv-garden-Launcher/releases/latest)**.
2. Under **Assets**, download **`GardenLauncher-linux-x86_64`**.
3. Make it executable and start it:
   ```bash
   cd ~/Downloads
   chmod +x GardenLauncher-linux-x86_64
   ./GardenLauncher-linux-x86_64
   ```
   You can also double-click it in your file manager, if your file manager allows running programs.

**Option B: run the Python script**

1. Download the source code (green **Code** button > **Download ZIP**, or `git clone`):
   ```bash
   git clone https://github.com/darfal1001/Muv-Luv-garden-Launcher.git
   cd Muv-Luv-garden-Launcher
   ```
2. Start it:
   ```bash
   ./scripts/run_linux.sh
   ```
   or `python3 garden_launcher.py`.

### Step 3 (optional): Add it to your application menu

From the source folder, run:
```bash
./scripts/install_linux.sh
```
This adds "Muv-Luv Girls Garden X" with the game icon to your application menu. If you built the standalone app with `scripts/build_linux.sh`, the menu entry uses it; otherwise it uses the Python script.

### Steam and Steam Deck

You can start the game from Steam (including Game Mode on the Steam Deck):

1. In Steam, choose **Games > Add a Non-Steam Game to My Library**, then **Browse** to `GardenLauncher-linux-x86_64`.
2. Right-click the new entry, choose **Properties**, and add `--play` to **Launch Options**.

The game then updates itself if needed, then starts.

### Notes for Linux

- The first time you start the game, Proton or Wine sets up its prefix in `~/.local/share/garden-launcher/prefix`. This can take a minute or two.
- To use a specific Proton build (for example GE-Proton), set it under **Settings > Linux > Proton path**.

Continue with [First-time setup](#first-time-setup).

---

## First-time setup

The first time you open the launcher, it looks for the game. Then one of two things happens.

**If the game is found**, the launcher shows the folder it found and asks whether it's your game folder. Click **Yes**, or **No** to choose a different one.

**If the game isn't found**, a window asks where it is:

- **I have the game.** Choose the folder the game is installed in. Either the game folder or the folder containing it works; the launcher finds the game's `.exe` inside. If it can't, it asks you to pick the `.exe` file yourself.
- **Install the game.** Choose an empty folder (for example `C:\Games\MuvLuvGirlsGardenX` or `~/Games/MuvLuvGirlsGardenX`). The launcher downloads the game from EROLABS and unpacks it there.
- **Not now.** Closes the window. You can come back to it any time through the menu button (the three lines next to the big button), then **Set game folder**.

**If you chose an existing install**, the launcher then checks EROLABS and asks:

> *Is your installed game already this latest version?*

- Answer **Yes** if you downloaded the game recently. The launcher remembers your copy as up to date and won't download it again.
- Answer **No** if you're not sure. The button changes to **Update**, and clicking it downloads the newest build over your game folder. This is safe: it doesn't remove your game files, it only replaces them with the new ones.

That's it. From now on, just open the launcher and click the big button.

---

## Everyday use

The big yellow button always shows the next thing to do:

| Button | Meaning |
|---|---|
| **Install Game** | The game isn't installed yet. Click it to download and install it. |
| **Update** | A newer build is available. Click it to download and install it. |
| **Pause** / **Resume** | A download is running or paused. You can also close the launcher and resume later. |
| **Start Game** | Everything is up to date. Click it to play. |

The **menu button** (three lines) has these options:

- **Settings...** for all options (see [Settings](#settings))
- **Check for updates** to check right now. The launcher tells you the result.
- **Set game folder...** to change where the game is, or install it somewhere new
- **Find installed game** to search your computer for the game again
- **Mark current version as installed** if you updated the game yourself outside the launcher
- **Open game folder**, **Open EROLABS game page** and **Open logs folder**

Note: the game also downloads its own content updates (new characters, events and so on) after it starts. That part is handled by the game itself. The launcher takes care of the bigger client updates, which you would otherwise have to download from the EROLABS website.

---

## Updating the launcher itself

New launcher versions are published on the [Releases page](https://github.com/darfal1001/Muv-Luv-garden-Launcher/releases). To update:

1. Download the new `GardenLauncher.exe` (Windows) or `GardenLauncher-linux-x86_64` (Linux).
2. Replace your old file with it. On Linux, run `chmod +x` on the new file again.

Your settings, game folder and download progress are stored separately, so they are kept.

---

## Uninstalling

1. Delete `GardenLauncher.exe` or `GardenLauncher-linux-x86_64`.
2. To remove the launcher's settings, downloads and logs, delete these folders:

| | Windows | Linux |
|---|---|---|
| Settings | `%APPDATA%\GardenLauncher\` | `~/.config/garden-launcher/` |
| Downloads, logs, Wine prefix | `%LOCALAPPDATA%\GardenLauncher\` | `~/.local/share/garden-launcher/` |
| Menu entry (if added) | none | `~/.local/share/applications/garden-launcher.desktop` |

On Windows you can paste these paths (for example `%APPDATA%\GardenLauncher`) into the File Explorer address bar.

The game itself is only removed if you delete your game folder. If you let the launcher install the game and didn't choose a folder, it's in `%LOCALAPPDATA%\GardenLauncher\game` (Windows) or `~/.local/share/garden-launcher/game` (Linux).

---

## Settings

Open them from the menu button, then **Settings...**.

**Updates tab**

| Setting | What it does |
|---|---|
| Mode | `auto` (default): checks the current link and searches for newer builds. `direct`: only watches the one link. `page`: finds the link on a web page using a regular expression. |
| PC download link | The newest known EROLABS build. It updates itself when a newer build is found. |
| Check on start | Check for updates every time the launcher opens. |
| Auto-check (minutes) | How often to check again while the launcher is open. `0` turns it off. |
| Auto-download updates | Download and install updates as soon as they are found. |
| Keep installers | Keep downloaded files after installing them, instead of deleting them. |

**Game tab**

| Setting | What it does |
|---|---|
| Game executable | The game's `.exe` file. |
| Install folder | Where new installs are unpacked. |
| Launch arguments | Extra arguments passed to the game. |
| Close launcher on start | Close the launcher after starting the game. |
| Background image | Leave empty for the built-in artwork, or choose your own PNG/GIF. |

**Linux tab** (ignored on Windows)

| Setting | What it does |
|---|---|
| Runner | `auto` (umu-launcher if installed, otherwise Wine), `umu`, `wine` or `custom`. |
| Runner path | Path to a specific `wine` or `umu-run` program. |
| Wine prefix | Where the Windows environment for the game is kept. |
| Proton path | A specific Proton build for umu-launcher, for example GE-Proton. |
| Use gamemode | Run the game with Feral GameMode, if it's installed. |
| Extra env | Extra environment variables, one `KEY=VALUE` per line, for example `DXVK_HUD=fps` or `PROTON_ENABLE_WAYLAND=1`. |

---

## How update detection works

EROLABS doesn't publish an update API, and every PC build gets its own file name:

```
https://stat-r.nwmtfw.com/exe/1204_2_1_MuvLuvGirlsGardenX.zip
                              |    | |
                              date build numbers
```

In **auto** mode (the default), each check works like this:

1. **Search.** The launcher tries the names a newer build would have: every day since the known build (up to tomorrow), combined with nearby build numbers (2_1, 2_2, 2_3, 3_0 and so on). Days already searched are skipped, so a normal check takes about 15 quick requests.
2. **Fingerprint.** For the newest file found, it records the file name, size and the server's ETag and Last-Modified values.
3. **Compare.** If the fingerprint differs from the build you have installed, the button changes to **Update**.
4. **Install.** Clicking Update downloads the zip (resumable) and unpacks it over your existing game folder. The folder in the zip that contains the game's `.exe` is placed on top of your install, so the zip's internal layout doesn't matter. If the zip only contains a setup program, that program is run instead.

If EROLABS ever names a build in an unexpected way and the launcher misses it, copy the new link from the [EROLABS game page](https://www.ero-labs.com/en/game/muv-luv-girls-garden-x) (right-click the PC download button, then **Copy link address**). Paste it into **Settings > Updates > PC download link**, and please [open an issue](../../issues) with the file name.

---

## Command line

Every function is also available without the window:

```bash
garden_launcher.py            # open the launcher window
garden_launcher.py --check    # check only. Exit code 0 = up to date, 10 = update available, 1 = error
garden_launcher.py --update   # download and install an update, if there is one
garden_launcher.py --play     # update if needed, then start the game
garden_launcher.py --config   # show where the settings file is
```

The standalone apps accept the same options, for example `GardenLauncher-linux-x86_64 --play`.

---

## Building from source

You need Python 3.9 or newer with Tkinter.

```bash
git clone https://github.com/darfal1001/Muv-Luv-garden-Launcher.git
cd Muv-Luv-garden-Launcher

# run directly
python garden_launcher.py

# build a standalone app with PyInstaller
scripts\build_windows.bat          # Windows: creates dist\GardenLauncher.exe
./scripts/build_linux.sh           # Linux:   creates dist/GardenLauncher
```

The release files are built automatically by GitHub Actions. Pushing a version tag builds the Windows and Linux apps and publishes them on the Releases page together with checksums:

```bash
git tag v1.2.0
git push origin v1.2.0
```

---

## Troubleshooting

**Windows says "Windows protected your PC".**
Click **More info**, then **Run anyway**. See [Installing on Windows](#installing-on-windows).

**"Something went wrong: Network error ... CERTIFICATE_VERIFY_FAILED" on Linux.**
Fixed in version 1.1.2; download the newest release. With an older version, start it like this:
`SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt ./GardenLauncher-linux-x86_64`

**A new build is out, but the launcher still says I'm up to date.**
EROLABS may have used an unexpected file name. Paste the new link into **Settings > Updates > PC download link** (see [How update detection works](#how-update-detection-works)), and please open an issue.

**"That link opens a web page, not the game download".**
You pasted the address of the EROLABS page instead of the download. Right-click the PC download button and copy that link instead.

**"HTTP 403" or "HTTP 410".**
The link may have expired. Copy a fresh one from the EROLABS game page.

**The launcher wants to download the whole game although I already have it.**
Use the menu button, then **Mark current version as installed**.

**The game doesn't start on Linux.**
Look at the log in `~/.local/share/garden-launcher/logs/game.log`. Under **Settings > Linux**, set **Runner** to `umu`, and optionally set **Proton path** to a GE-Proton folder. On Wayland, adding `PROTON_ENABLE_WAYLAND=1` under **Extra env** can help.

**Something else.**
Open the logs folder from the menu and attach `launcher.log` to a new [issue](../../issues). Remove any tokens from links before posting.

---

## Contributing

Issues and pull requests are welcome. Information about how EROLABS serves the PC client is especially useful, such as new file names or how links change between versions.

## Disclaimer

Garden Launcher is a fan-made tool and is **not affiliated with or endorsed by** EROLABS, MOEDOKI, aNCHOR or Shiravune. It only downloads the official, publicly served game files from EROLABS' own download server. It doesn't modify the game, bypass purchases or touch your account.

*Muv-Luv*, the *Muv-Luv Girls Garden* key art used as the default background (`assets/background.png`), the game icon (`assets/icon.ico`, `assets/icon.png`, taken from the official launcher), and all related names and artwork belong to their respective owners. The game is for adults (18+) only.

## License

The launcher's code is released under the [MIT License](LICENSE). This doesn't cover the game artwork; see the [Disclaimer](#disclaimer).
