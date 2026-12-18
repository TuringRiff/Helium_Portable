<div align="center">

# Helium Portable

Automated Windows x64 portable builds of [Helium](https://github.com/imputnet/helium), bundled with Chrome++ portability enhancements.

[![Latest Release][badge-release]][link-release]
[![Total Downloads][badge-downloads]][link-release]
[![Build Status][badge-build]][link-actions]
[![License][badge-license]][link-license]

**English** · **[简体中文](README_zh.md)**

**[⬇ Latest Release][link-release]** · **[🪣 Scoop Bucket][link-bucket]** · **[📖 Upstream Guide][link-site]**

</div>

> Personal fork of [Piracola/Helium_Portable](https://github.com/Piracola/Helium_Portable) (powered by [ChromiumPortable](https://github.com/Piracola/ChromiumPortable)), tailored for Windows x64 stable builds with one GitHub Release per version and first-class [Scoop](https://scoop.sh) autoupdate support.

## Quick Start

### Option 1: Install via Scoop (Recommended)

Tracked automatically by [TuringRiff-bucket](https://github.com/TuringRiff/TuringRiff-bucket), which registers the Start Menu shortcut and persists `Data` and `Cache` across updates:

```powershell
scoop bucket add TuringRiff-bucket https://github.com/TuringRiff/TuringRiff-bucket.git
scoop install TuringRiff-bucket/helium-portable
```

Before updating, close all Helium windows and run `scoop update helium-portable`.

### Option 2: Manual Download

**Install**

1. Download the latest `Helium_<version>.7z` from [Releases](https://github.com/TuringRiff/Helium_Portable/releases/latest) (optional: verify integrity via `sha256sum -c Helium_<version>.7z.sha256`).
2. Extract to any folder.
3. Run `开始.bat` to create `Helium.lnk` in the extracted root, then launch from the shortcut (or run `Helium\chrome.exe` directly).

**Update**

1. Close all Helium windows (back up `Data` first for important data).
2. Delete the old `Helium` folder (or rename it to `Helium.old` for easy rollback).
3. Extract the new `Helium` folder into the same place, leaving the sibling `Data` and `Cache` folders untouched (never move `Data` inside `Helium`).

**Uninstall**

Delete the extracted root folder (or remove `Helium`, `Data`, and `Cache` together). The portable build writes nothing to the Windows registry; deleting `Helium` alone leaves your profile and saved passwords in `Data`.

## Features

- **True Portable Isolation**: Profile and cache live in sibling `Data` and `Cache` folders next to `Helium`, moving cleanly with the parent directory.
- **Chrome++ Enhancements** (enabled by default; configurable in `Helium\chrome++.ini`):
  - Double-click to close tabs; keep the browser open when closing the last tab
  - Scroll over the tab bar to switch tabs
  - Open address-bar entries and bookmarks in a new foreground tab
  - View saved passwords without Windows login re-authentication
  - Optional right-click tab close, boss key, translation shortcut, key remapping, and launch/exit hooks (disabled by default; see `chrome++.ini`)
- **Silent-Install Protection**: Blocks Helium's built-in WinSparkle app updater in both Chrome++ and the shortcut so the official installer never silently installs into `C:` or hijacks file associations; Chromium security component and extension updates remain intact.
- **Distraction-Free**: Disables the default-browser check prompt out of the box.
- **Versioned Releases & Scoop Ready**: GitHub Actions checks [imputnet/helium-windows](https://github.com/imputnet/helium-windows) every 4 hours and publishes each version under its own `v<version>` Release with dateless `Helium_<version>.7z` and LF-terminated `.sha256` assets.

## Advanced & Troubleshooting

<details>
<summary>Change Data and Cache Directory Locations</summary>

Close all Helium windows, then edit `Helium\chrome++.ini` (encoded in **UTF-16 / Unicode** — preserve its encoding when saving):

```ini
[general]
data_dir=D:\HeliumData\Data
cache_dir=D:\HeliumData\Cache
```

Defaults are `%app%\..\Data` and `%app%\..\Cache` (`%app%` is `chrome.exe`'s directory). With Scoop, `chrome++.ini` is regenerated on every update, so keep a backup of custom edits.

</details>

<details>
<summary>Clean Up an Installed Copy on Drive C (Hijacked Default Browser)</summary>

Older or official builds run WinSparkle, which installs Helium under `%LOCALAPPDATA%\imput\Helium\Application` and overwrites default-browser registrations. To recover:

1. Close all Helium windows and uninstall Helium from Windows **Settings > Apps > Installed apps** (delete `%LOCALAPPDATA%\imput\Helium\Application` if left behind with no needed data).
2. Download and run [清理Helium安装版注册表.bat](清理Helium安装版注册表.bat) as Administrator (pass `--dry-run` in a terminal to preview only). It backs up touched keys to `%LOCALAPPDATA%\HeliumPortable\RegistryBackups` and resets only Helium's default-app associations without touching user data.
3. Launch Helium Portable and set it as the default browser from its internal settings.

</details>

<details>
<summary>Local Build & Tests</summary>

Local builds use the prebuilt `Piracola/ChromiumPortable` engine, while version checks and atomic release publishing run via the zero-dependency Python 3 script [scripts/release.py](scripts/release.py) (see [AGENTS.md](AGENTS.md) for full architecture and contract details):

```powershell
gh release download v2.6 --repo Piracola/ChromiumPortable --pattern 'portable-builder-windows-x64.zip*' --dir _engine
Expand-Archive _engine\portable-builder-windows-x64.zip -DestinationPath _engine -Force

_engine\portable-builder-windows-x64\portable-builder.exe --config browser.json --target helium_stable --workdir . build
_engine\portable-builder-windows-x64\portable-builder.exe --config browser.json --target helium_stable --workdir . archive
_engine\portable-builder-windows-x64\portable-builder.exe --config browser.json --target helium_stable --workdir . verify

python -m unittest discover -s tests -v
```

</details>

<details>
<summary>Acknowledgements</summary>

- [imputnet/helium](https://github.com/imputnet/helium) & [imputnet/helium-windows](https://github.com/imputnet/helium-windows) — Helium browser source and official Windows builds
- [Bush2021/chrome_plus](https://github.com/Bush2021/chrome_plus) — Chrome++ portability layer
- [Piracola/ChromiumPortable](https://github.com/Piracola/ChromiumPortable) & [Piracola/Helium_Portable](https://github.com/Piracola/Helium_Portable) — Portable build engine and upstream repository

</details>

## License

Build and release scripts in this repository are licensed under the [MIT License][link-license]. Helium, Chromium, and Chrome++ remain under their respective upstream licenses.

---

<div align="center">

<sub>Upstream project built and maintained by <b>Piracola</b> · <a href="https://github.com/Piracola/Helium_Portable">Piracola/Helium_Portable</a></sub>

<sub>Personal fork maintained by <b>TuringRiff</b></sub>

</div>

[badge-release]: https://img.shields.io/github/v/release/TuringRiff/Helium_Portable?display_name=tag&style=flat-square&color=5b5bd6&label=release
[badge-downloads]: https://img.shields.io/github/downloads/TuringRiff/Helium_Portable/total?style=flat-square&color=2ea043&label=downloads
[badge-build]: https://img.shields.io/github/actions/workflow/status/TuringRiff/Helium_Portable/build.yml?branch=main&style=flat-square&label=build
[badge-license]: https://img.shields.io/github/license/TuringRiff/Helium_Portable?style=flat-square&color=6e7681&label=license

[link-release]: https://github.com/TuringRiff/Helium_Portable/releases/latest
[link-bucket]: https://github.com/TuringRiff/TuringRiff-bucket
[link-site]: https://piracola.github.io/ChromiumPortable/helium/
[link-actions]: https://github.com/TuringRiff/Helium_Portable/actions/workflows/build.yml
[link-license]: https://github.com/TuringRiff/Helium_Portable/blob/main/LICENSE
