# Changelog

## [1.2.0] - 2026-12-04
### Added
- **First-run setup:** if the game isn't found, the launcher asks where it is: *I have the game* (choose its folder), *Install the game* (choose where to install it) or *Not now*. If the game is found automatically, it asks you to confirm the folder.
- **☰ → Set game folder...** to change it later. You can pick the game folder or the folder above it.
### Fixed
- Linux app: the background picture didn't show (PIL.ImageTk isn't available in the standalone build). The image is now passed to Tk as PNG data, and the launcher falls back to the plain background if anything goes wrong.

## [1.1.2] - 2026-12-04
### Fixed
- Linux app: update checks failed with "SSL: CERTIFICATE_VERIFY_FAILED ... unable to get local issuer certificate". The standalone build now uses the system's trusted certificates (and bundles certifi).

## [1.1.1] - 2026-12-04
### Changed
- Uses the game's icon for the app, its window and taskbar entry, and the Linux menu entry.

## [1.1.0] - 2026-12-04
### Added
- **Works out of the box:** the EROLABS PC download link and game page are built in.
- **Auto-discovery of new builds.** EROLABS names each build `MMDD_A_B_MuvLuvGirlsGardenX.zip`. The launcher searches the download server for newer names and remembers the newest one it finds.
- Versions are read from the file name and shown as e.g. `v2.1 (12-04)`.
- Official key art as the default background, bundled with the app.
### Changed
- Zip updates are now unpacked straight over your existing game folder, whatever the zip's internal layout. Zips that only contain a setup program run that program.
- A failed or cancelled installer is reported as an error, not as "finished".
- The bottom panel is now solid, so text stays readable over the artwork.
- Old configs move to the new download link and game page automatically.

## [1.0.1] - 2026-12-04
### Fixed
- **Check for updates** did nothing when no download link was set. It now explains how to set one up and can open the EROLABS page and Settings for you.
### Added
- Manual checks always report the result: up to date, update available, or the error.
- If the game was installed outside the launcher, the first check asks whether it's already the latest version.
- A clear error when the "download link" is actually a web page.
- The app uses its own icon on Windows.

## [1.0.0] - 2026-12-04
### Added
- First release: GUI launcher with update detection, resumable downloads, installer/zip support, Wine/Proton (umu) support on Linux, background checks and CLI mode.
