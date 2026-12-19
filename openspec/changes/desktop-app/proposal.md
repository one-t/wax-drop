## Why

auto-dj is a command-line tool: installing it means Python, pip, yt-dlp and ffmpeg on the PATH, editing a TOML file, and reading log files to find failures. That is fine on the developer's Mac and a barrier everywhere else, especially on Windows. A desktop app for Windows and macOS that installs with one download and shows playlists, progress and failures on screen makes the tool usable without a terminal.

## What Changes

- New: the desktop app is named **Wax Drop**. The engine and CLI keep the name `auto-dj`.
- New: a desktop app for Windows (x64) and macOS (Apple Silicon and Intel) that wraps the existing sync engine. Screens: playlists (add, rename, remove, max tracks), sync with live per-track progress, library status with failed tracks and one-click retry, settings (output folder, workers, delay, schedule).
- New: the app installs and updates its own copies of yt-dlp and ffmpeg; the user installs nothing else. yt-dlp is kept current because YouTube changes break old versions.
- New: background sync. The app keeps running in the menu bar / system tray, starts at login if the user wants, and syncs daily at the chosen hour.
- New: the sync engine reports progress as machine-readable events, so the app (and scripts) can follow a run without parsing human text.
- New: installers built by CI for both platforms on every tag (`.dmg` for macOS, `.exe` installer for Windows). The owner shares them directly (no public download site); a newer version installs over the old one and keeps settings and state.
- New: settings and state move to each OS's app-data folder; an existing `~/.config/auto-dj` is migrated on first run. Music files stay where they are.
- New: builds stay unsigned for now, so a "How to open Wax Drop" guide is shipped next to the installers and shown on the app's first-run screen.
- The app targets DJay Pro only, as today.
- The `auto-dj` CLI keeps working with the same commands, config file and state database; the app and the CLI share them.
- Fix while here (each blocks a correct UI): `--dry-run` must not create folders or write state; a sync of an ad-hoc URL must not rename a configured playlist's folder.

## Capabilities

### New Capabilities
- `desktop-app`: installable Windows/macOS app for non-technical users; first-run setup, playlists, live sync, status/retry, track list with search and re-download, log viewer, prune, cover-art fix, settings, tray with daily sync and launch at login, managed tools, upgrade in place.
- `engine-interface`: machine-readable surface of the sync engine for the app: a JSON event stream for long-running commands, JSON output for queries, config-editing commands, cancellation, and a tools check.

### Modified Capabilities
- `playlist-tracking`: settings and state move to the OS's app-data folder (existing `~/.config/auto-dj` migrated); ad-hoc URL syncs never relabel a configured playlist; last error kept per track; single-track re-download; prune of selected tracks.
- `sync-scheduler`: dry run writes nothing; only one sync/prune/fix-art job runs at a time. The CLI schedule commands stay for CLI-only users; the app replaces them for app users.
- `audio-download`: tools are looked up in the app's tools folder before `PATH`; failed downloads leave no partial files.

All modifications are ADDED requirements. `fix-sync-bugs-windows-support` and `retry-transient-download-errors` still have unarchived deltas on the same specs; archive them before this change.

## Impact

- New code: a desktop shell (UI + packaging) in a new top-level directory; a frozen, self-contained build of the Python engine per platform.
- Changed code: `auto_dj/cli.py` (event output, dry-run fix, ad-hoc label fix); small additions for locating bundled yt-dlp/ffmpeg.
- New CI: GitHub Actions matrix (macOS + Windows runners) that builds installers into a draft release on the private repo.
- Distribution: unsigned builds show a Gatekeeper / SmartScreen warning on first launch until signing is set up (see design).
- Not addressed: private playlists and age-restricted videos (need YouTube sign-in), Linux builds, an audio player, in-app auto-update (needs a public download location).
