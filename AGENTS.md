# AGENTS.md

This file provides guidance to AI coding agents (and maintainers) when working with code in this repository.

## Project Overview

Helium Portable — automated portable build of the [Helium](https://github.com/imputnet/helium) browser for Windows x64, bundled with Chrome++ portability features. The build pipeline runs on GitHub Actions, tracks the latest stable release from `imputnet/helium-windows`, and publishes each new version as its own GitHub Release tagged `v{version}`.

## Local Build

Download the prebuilt `portable-builder-windows-x64.zip` from the pinned `Piracola/ChromiumPortable` release (`v2.6`, see `BUILDER_REF` in `.github/workflows/build.yml`) and extract it into `_engine/`:

```powershell
gh release download v2.6 --repo Piracola/ChromiumPortable --pattern 'portable-builder-windows-x64.zip*' --dir _engine
Expand-Archive _engine\portable-builder-windows-x64.zip -DestinationPath _engine -Force

# Optional: set GITHUB_TOKEN to avoid GitHub API rate limits on github_release
$env:GITHUB_TOKEN = "<token>"
_engine\portable-builder-windows-x64\portable-builder.exe --config browser.json --target helium_stable --workdir . build
_engine\portable-builder-windows-x64\portable-builder.exe --config browser.json --target helium_stable --workdir . archive
_engine\portable-builder-windows-x64\portable-builder.exe --config browser.json --target helium_stable --workdir . verify
```

The `portable-builder.exe` bundle includes `setdll/` (Chrome++ 1.20.2 binaries and baseline `chrome++.ini` / `chrome++.defaults.ini`), so no local checkout of `ChromiumPortable` or `PYTHONPATH` is required.

`scripts/release.py` is standalone (pure Python 3 standard library, zero third-party dependencies) and handles version checks and per-version release publishing:

```powershell
# Run unit & contract tests (also executed automatically in the CI `check` job)
python -m unittest discover -s tests -v

# Check whether the upstream version already has a release
python scripts/release.py --config browser.json --target helium_stable --workdir . check
```

## Releases

One release per Helium version, tagged `v{package_version}`, handled end to end by `scripts/release.py`. The engine's `check`, `render-release` and `update-release` commands are deliberately unused so this fork can keep one GitHub Release per version and preserve its Scoop asset contract.

`check` decides by asking GitHub for the release on tag `v{package_version}` — no release, or a release missing either the matching `.7z` archive or its `.sha256` sidecar, means build. The tag is therefore the single record of what has shipped, which is what lets release notes be reworded freely and still detects a lower-numbered upstream hotfix or an incomplete release. Do not switch back to the engine's `check`: it recovers the published version by regex-matching the newest release's Markdown body, a leftover of the shared-release model that silently rebuilds forever once the wording and the pattern drift apart.

`publish` creates the release as a draft, uploads the archive and `.sha256` sidecar, then flips it public, so a tag never points at a release users can see but cannot download from. Re-running for a version that already has a release updates it in place, which covers manual rebuilds.

### Release assets are a downstream contract

A Scoop bucket tracks this repository, so the asset layout is not free to change:

- The archive is `Helium_{package_version}.7z`, **with no date**. A Scoop `autoupdate.url` can only interpolate the version, so a date would force the manifest to scrape it back out of the release JSON with a regex — which picks the wrong file whenever a release holds more than one `.7z`.
- Every release also carries `Helium_{package_version}.7z.sha256` in `sha256sum`'s two-column format (with LF line endings). That exact format matches Scoop's built-in hash regex, so a manifest needs only `"hash": {"url": "$url.sha256"}` and the bucket's excavator can refresh the digest without downloading ~150 MB.

Forcing a rebuild of an already-published version replaces the archive, so its digest changes while the version does not. Downstream manifests pin the old digest and will fail their hash check until refreshed by hand (`.\bin\checkver.ps1 helium -u -f` in the bucket).

## Key Files

- **`browser.json`** — Build target config for the single x64 `helium_stable` target plus its per-target `release` section (`tag`, `title`, `body`). Uses the engine's built-in `github_release` provider against `imputnet/helium-windows` (`channel: "stable"`, `asset_pattern` matching `helium_<version>_x64-windows.zip`) and `repack_layout: "version_root"` + `repack_exe_name: "chrome.exe"` to reshape the flat upstream zip into `Helium-bin/chrome.exe` + `Helium-bin/<version>/...`. Tag, title, archive name, and release notes all use `{package_version}` (upstream Helium's `<version>.manifest` now carries the Helium version rather than Chromium's version).
- **`scripts/release.py`** — Standalone release manager (`check` and `publish`, pure Python 3 stdlib with transient HTTP retries on `429`/`5xx`/network errors and paginated draft discovery, no `portable_builder` or third-party imports). Shares one `render_tag` so `check` and `publish` can never disagree about which tag a version belongs to, and implements `github_release` discovery matching the Rust engine (`draft` filtering, channel matching, `require_digest`). When `BUILDER_REF` is set, `check` also performs a best-effort lookup of the latest versioned `Piracola/ChromiumPortable` engine release (emitting `ENGINE_PINNED`, `ENGINE_LATEST`, `ENGINE_UPDATE_AVAILABLE` for the workflow summary / notice without failing the Helium check). The tag template is restricted to fields known before the build; allowing `{date}` or `{version}` there would make a rebuild of the same Helium version land on a second tag. `publish` reads the `ARCHIVE_*` / `PACKAGE_VERSION` / `BUILT_VERSION` / `CHROME_PLUS_VERSION` env vars written by the Rust engine's `build` and `archive` stages and emits the LF-terminated `.sha256` sidecar (cross-checked against `ARCHIVE_SHA256`).
- **`tests/test_release.py`** — Pure-stdlib `unittest` suite covering `scripts/release.py` (`check`, `publish`, `make_latest` handling, `.sha256` verification, HTTP retries, draft pagination), `browser.json` schema/regex constraints, file encoding/line-ending invariants, and `.github/workflows/build.yml` contracts. Runs automatically in the `check` CI job via `python -m unittest discover -s tests -v`.
- **`chrome++/chrome++.override.ini`** — Only this browser's deviations from the shared baseline (`command_line` pointing Helium's browser-only WinSparkle appcast at the reserved `updates.invalid` domain and disabling the default-browser check). Stored as **UTF-16LE with BOM (`FF FE`) and CRLF** (marked `*.ini binary` in `.gitattributes` so Git never mangles its null bytes): the Rust engine probes `utf-16` before `utf-8` even without a BOM, so an even-length BOM-less UTF-8 file would be misdecoded as UTF-16LE mojibake. The appcast override is required because upstream's updater silently launches a per-user installer under `%LOCALAPPDATA%\imput\Helium\Application`; it does not disable Chromium component updates. The engine merges its bundled `setdll/chrome++.ini` (upstream baseline) → `setdll/chrome++.defaults.ini` (project-wide defaults) → this file. The effective `data_dir` is `%app%\..\Data` from the baseline: `%app%` is `chrome.exe`'s directory (`Helium/`), so the profile lands one level up, next to the `Helium` folder in the extracted archive.
- **`chrome++/injectpe.bat`** — Manual DLL injection helper, unused by the automated build (which calls `setdll` directly). Targets `chrome.exe`.
- **`开始.bat`** — Creates `Helium.lnk` pointing to `Helium\chrome.exe`, with the WinSparkle appcast and default-browser protections repeated as defense in depth. Do not restore the old broad `--disable-background-networking` switch: it does not stop WinSparkle and may also suppress extension and component updates.
- **`清理Helium安装版注册表.bat`** — Self-contained recovery tool for removing stale installed-Helium Default Apps registrations and resetting only associations that currently point to Helium. Its ASCII PowerShell payload is embedded after a marker and executed directly from memory, so users only need this one file. It backs up touched keys, supports `--dry-run`, never registers the portable build, and leaves browser files/data alone. Keep the entire file ASCII-only with CRLF line endings because localized `cmd.exe` versions may corrupt UTF-8 batch text. The current builder only copies `start_script`, so this recovery tool is not automatically included in release archives.

## Helium-Specific Build Details

- The upstream zip from `imputnet/helium-windows` contains a single root directory with `chrome.exe` at root and versioned files beside a `<version>.manifest`. With `repack_layout: "version_root"` and `repack_exe_name: "chrome.exe"`, `portable-builder.exe` restructures this directly during `build` into `Helium-bin/chrome.exe` + `Helium-bin/<version>/...`, removing the need for a custom repack script.
- The engine's `inject_dll` stage uses `setdll` to inject `version.dll` into `chrome.exe` with a portable relative path. Since `version_dll_location` is `app_root`, the DLL lands next to `chrome.exe` (not in the version subdirectory). Injection is asserted by parsing the PE import table and requiring `version.dll` to be the *first* import — Chromium natively imports the system `VERSION.dll`, so a weaker check would pass even with no injection at all.
- `exe_name` is `..\\chrome.exe` (relative path from the version subdirectory back to the app root).
- Release tags and archive filenames use the Helium package version (e.g. `v0.23.3.1`, `Helium_0.23.3.1.7z`).
- Each new version gets a fresh release; the publish script never renames or merges an old release. The existing `v0.15.4.1` release predates this model and still carries both stable and preview assets; it is left as-is for history. `check` accepts it as published because its tag matches and it holds an archive matching `archive_name`.
- Re-publishing an older version does not steal the `latest` badge: `publish` compares against `/releases/latest` first and explicitly passes `"make_latest": "true"` or `"make_latest": "false"` when transitioning a draft release to published (since GitHub defaults `make_latest` to `"true"` when omitted).
- In GitHub Actions, the scheduled `check` job runs every 4 hours at `:17` (`17 */4 * * *`) to avoid top/half-hour GitHub scheduling spikes and absorb occasional dropped runs, and surfaces a step-summary / `::notice` alert whenever a newer pinned `Piracola/ChromiumPortable` engine tag is published. The `build` job only runs on PRs or when `update_needed == 'true'` (skipping redundant Windows builds on `push` when the current Helium release is already published), caches `_engine` keyed by `BUILDER_REF`, enforces explicit `timeout-minutes`, and supports a `workflow_dispatch` `dry_run` toggle that builds/verifies and uploads an Actions artifact without touching the published GitHub Release or invalidating downstream Scoop hashes. Pinned GitHub Actions SHAs are maintained via `.github/dependabot.yml`.
