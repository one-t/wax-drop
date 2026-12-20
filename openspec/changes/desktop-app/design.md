# Design

## Context

The engine is ~1,000 lines of Python (click CLI, SQLite state, mutagen tags) that shells out to yt-dlp and ffmpeg, with 78 passing tests. It already runs on macOS and Windows from a terminal. The app's users are friends and family who are not technical: they will not install Python, Homebrew or winget packages, edit TOML, or read log files. Builds start unsigned. See proposal.md for scope.

Two other changes (`fix-sync-bugs-windows-support`, `retry-transient-download-errors`) are merged in code but not archived, and modify requirements in the same specs. This change therefore only adds requirements.

## Goals / Non-Goals

**Goals:**
- One shared engine for the app and the CLI. The app adds no sync logic of its own.
- An installer under ~50 MB per platform; tools fetched on first run.
- The engine stays testable headless; the app stays a thin client.

**Non-Goals:**
- Code signing and notarization (planned later; see Risks).
- Linux builds, Microsoft Store or Mac App Store distribution.
- An audio player or waveform view; DJay Pro does that.
- Long-running engine server or IPC protocol beyond stdin/stdout.

## Decisions

### 1. Tauri 2 shell + Python engine as a frozen sidecar
The UI is a Tauri 2 app (Rust host, the OS's own web view: WebView2 on Windows, WKWebView on macOS). The engine is the existing `auto_dj` package frozen with PyInstaller and run as a child process per job.
- **Over Electron:** same architecture, but Electron bundles Chromium (~150 MB installer vs ~40 MB) and gives nothing extra here since the engine is Python either way.
- **Over a TypeScript rewrite of the engine:** throws away tested code and the CLI to save one packaging step.
- **Over pywebview/Flet (all-Python):** one language, but no tray, autostart, notification or single-instance plugins of Tauri's quality; we would rebuild them.
- Tauri plugins used: `updater` (relaunch via `AppHandle::restart`), `autostart`, `notification`, `dialog` (folder picker), `opener` (reveal in Finder/Explorer), `single-instance`, plus the core tray API.
- Learned while building (task 7.2): launch at login is a LaunchAgent on macOS and the `Run` registry value on Windows (the `autostart` plugin's defaults; under the current user, or for all users when the app runs elevated), both starting the app with `--autostart`. The window is created hidden (`visible: false`) and shown at startup unless that argument is there, so a login start shows nothing but the tray icon. The login item is registered or removed whenever `app.json` is saved and once at startup, and only after first-run setup. Clicking a notification reaches the app through the `notification` plugin's desktop `on_action` (2.8.1); on Windows only while the toast is on screen, not from the Action Center. Only syncs the scheduler starts notify; one that the user cancelled, or that added and failed nothing, does not.

### 2. PyInstaller one-folder build, shipped as an app resource
`--onedir` starts in well under a second; `--onefile` unpacks to a temp folder on every start (1–3 s, and a common antivirus trigger on Windows). The folder ships in the Tauri bundle's resources (`engine/`) and the Rust side spawns it by absolute path with `std::process` (learned while building: every spawn happens in Rust, so the `shell` plugin and its web-view permissions are not needed). Built natively on each CI runner (PyInstaller cannot cross-compile).

### 3. App ↔ engine protocol: CLI arguments in, JSON lines out
Every UI action maps to one engine command (see the `engine-interface` spec): queries use `--json`, jobs use `--events`. The Rust side spawns the command, forwards each stdout line to the web view as a Tauri event, and keeps the child handle for cancel. No socket, no daemon: each job is a process, so a crash in one job cannot wedge the app, and the CLI is exercised by the same code path the app uses.
- Cancel: SIGTERM on macOS. On Windows there is no SIGTERM for console children, so the engine also reads stdin and treats a `cancel` line as the request; the Rust side sends the `cancel` line on every platform and kills the process tree as a fallback after 10 s. Learned while building: the engine starts yt-dlp/ffmpeg in their own sessions/process groups, so the fallback walks the tree by parent PID (`pgrep -P` on macOS, `taskkill /T /F` on Windows) instead of killing a process group or Job Object. The runner is a separate crate without Tauri types (`app/src-tauri/jobs`), so its tests run on any machine.
- The engine sets each yt-dlp/ffmpeg child into its process group/job so cancellation stops them too.
- Learned while building (Logs screen): only the CLI schedule's output redirect ever wrote `sync.log`, so syncs the app ran left no sync log. The engine now appends a sync's human lines to `sync.log` itself when run with `--events` (under a `--- Sync started <time> ---` header), and `logs --json` returns both logs with error lines split into time, track and message. The Logs screen reads that and, during a sync, adds the job's streamed lines, so no file watching is needed on the Rust side.

### 4. Engine owns all writes to config and state
The UI never edits `config.toml` or `state.db` directly; it calls `playlist add|edit|remove` and `config set`. One writer, one validator, and the CLI and app cannot drift. TOML is written with `tomli-w` to a temp file and atomically replaced (comments in hand-edited configs are lost; acceptable, noted in the README).

### 5. App-only settings stay in the app
The sync hour, daily-sync on/off and launch-at-login are app concerns: stored by the app in the same settings folder as `app.json`. Workers and delay are engine settings (`config.toml`) so CLI runs honour them too.
- Learned while building: `app.json` is read and written by a small Tauri-free crate (`app/src-tauri/settings`, serde_json, temp file + rename) instead of the Tauri `store` plugin, so the "survives a restart" check runs as a plain `cargo test` on any machine, and every change is on disk at once (the store plugin saves on its own schedule). A missing or unreadable file gives the defaults: daily sync on at 3:00 (as `auto-dj schedule install`), launch at login on.
- Learned while building: moving the music folder is done by the engine (`config set output_dir PATH --move`, under the job lock), not by the app, so a sync can't write into a folder while it moves and the CLI gets the same command. Only the configured playlists' folders move; the state database stores no file paths (they follow from the folder and label), so nothing else changes.
- Learned while building (first-run setup): `app.json` also records `setup_done`; until it is set the app opens on the setup screens. An existing library is recognised by `config show --json` listing playlists (the engine has already migrated it by then). The CLI schedule is found and removed through the engine (`schedule status --json`, `schedule remove`), so the launchd/Task Scheduler code stays in one place.

### 6. Scheduler inside the app
A Rust timer checks once a minute: if daily sync is on, the hour has passed today, and `last_scheduled_run` is before today's slot, start a sync. This one rule covers both the normal case and "missed while asleep/off", without OS scheduler entries. The engine's lock (exit 3) is the final guard against overlap with a CLI run.
- **Over keeping launchd/Task Scheduler:** those run with no UI, so no tray state, no notification click-through, and the PATH/environment problems that broke the CLI schedule before.
- Learned while building: the rule lives in a Tauri-free crate (`app/src-tauri/scheduler`, chrono for local time) that takes the current time as an argument, so it is tested minute by minute with made-up times. "Today's slot" is the latest slot at or before now (yesterday's before the hour), so an app started at 1:00 still catches up a sync missed the day before. Until `app.json` has a `last_scheduled_run`, slots before the app started are not caught up, so a new install does not sync the moment setup ends. A sync that can't start (another job running, tools still downloading) is not recorded and is tried again the next minute. `last_scheduled_run` is owned by the scheduler: saving settings from a screen keeps the value on disk. The scheduler is off during CI's screen walk (it runs its own jobs) and is checked in its own `tauri dev` run.

### 7. Managed tools: download on first run, pinned and verified
The app keeps a manifest (in the app bundle) of tool URLs and SHA-256 per platform/arch:
- yt-dlp: official standalone builds (`yt-dlp.exe`, `yt-dlp_macos`) from yt-dlp's GitHub releases. Updated with `yt-dlp -U` at most once a day before a sync; the standalone binary verifies its own update signature.
- Deno: required by current yt-dlp to solve YouTube's JavaScript challenges (yt-dlp issue #15012). Official release zip per platform/arch.
- ffmpeg + ffprobe: Windows from yt-dlp's FFmpeg-Builds (win64 GPL); macOS from martin-riedl.de static builds (arm64 and x86_64; evermeet.cx has no Apple Silicon builds).
The engine gets `AUTO_DJ_TOOLS_DIR` and passes `--ffmpeg-location` and `--js-runtimes deno:<path>` to yt-dlp. Pins for ffmpeg/Deno change only with an app release; yt-dlp floats because YouTube breaks old versions within weeks.
- Learned while building: the manifest is `app/src-tauri/tools/manifest.json` (crate `wax-drop-tools`, no Tauri types). yt-dlp/FFmpeg-Builds keeps daily autobuilds only for a few weeks but month-end ones for about two years, so Windows ffmpeg is pinned to a month-end build; that zip is ~206 MB (master branch only, no release-branch builds), so a Windows first run downloads ~275 MB in total, macOS ~140 MB. martin-riedl.de has announced it will stop Intel macOS builds; its pinned 9.1 Intel files still download, but a later ffmpeg bump for Intel needs another source.
- Learned while building (daily update): the engine's `sync` runs `yt-dlp -U` itself, right after `run_started` (event `tool_update`), so every sync the app starts (button, scheduler) and CLI runs with the app's tools get it. Only a yt-dlp in `AUTO_DJ_TOOLS_DIR` is updated (a PATH yt-dlp may be a pip/Homebrew install). "Once a day" is per local date, stored in `yt-dlp-updated-on` in the tools folder after a successful update; a failed update (yt-dlp exits 100) is logged to `errors.log` and retried at the next sync, and the sync goes ahead either way. `yt-dlp -U` asks GitHub's API for the latest version, unauthenticated (60 requests an hour per IP): no issue for a home connection, but shared CI runners hit it, so the CI check accepts the rate-limit failure as a check of the failure path. The app's yt-dlp then floats ahead of the manifest's checksum, so the manifest checksum only applies to the first download, never to re-checking an installed yt-dlp.
- Learned while building (bug #34, the downloader was built but never called): at every start the app checks the tools folder (`tools` in the app's data folder, e.g. `~/Library/Application Support/com.one-t.waxdrop/tools`; `AUTO_DJ_TOOLS_DIR` overrides it for CI and hand checks) and downloads only what is missing, in the background with progress on screen; a complete folder needs no network. Every engine command, query or job, is started with `AUTO_DJ_TOOLS_DIR` set to that folder. The engine check and a playlist-link check wait for the download; a job started before it finished is refused with a "still downloading" message, and after a failed download with the failure and a Retry. Run by the app, the engine's missing-tools error (exit 2) says "Wax Drop couldn't get its download tools" instead of the CLI's `brew`/`winget` hint.
- **Over bundling tools in the installer:** ffmpeg alone is ~70–80 MB per arch, and yt-dlp would be stale by the time a friend installs it.
- `bpm-tag` is not provided in the app; BPM tagging stays a CLI-only extra (DJay analyses BPM itself).

### 8. Settings folder per OS, migrated once
`~/Library/Application Support/auto-dj` (macOS) and `%LOCALAPPDATA%\auto-dj` (Windows, local not roaming: `state.db` is machine-specific). One resolver in the engine (`AUTO_DJ_HOME` override for tests); the app reads the path from `doctor --json` rather than computing it. Migration moves config, state and logs, never MP3s, since DJay Pro's library points at the music files.

### 9. UI stack: Svelte 5 + Vite + TypeScript
Small bundle and little boilerplate for six screens (Setup, Playlists, Sync, Library/Tracks, Logs, Settings). React would also work; Svelte is chosen for size and simplicity, not capability. Styling with plain CSS variables from `design/style.md` (dark slate and oxblood, serif headings from fonts that ship with both OSes, so nothing to bundle); dark only in v1. No router library: a sidebar.

### 10. Releases: GitHub Actions matrix, public Releases page
The code is public at `one-t/wax-drop` (MIT). On a `v*` tag, a workflow builds on `windows-latest`, an Apple Silicon macOS runner and an Intel macOS runner: run pytest, freeze the engine, smoke-test it (`doctor --json`), `tauri build`, sign the update artifacts with the Tauri updater key (a GitHub Actions secret; free, separate from OS code signing), and publish a GitHub release with the installers, the update bundles, `latest.json` and the "How to open" guide.
- The updater endpoint is `https://github.com/one-t/wax-drop/releases/latest/download/latest.json`; the updater's public key is compiled into the app. Losing the private key means existing installs can no longer update, so it is also kept in the owner's password manager.
- Learned while building: the workflow is `.github/workflows/release.yml`; release-only bundle settings (updater artifacts, ad-hoc macOS signing `signingIdentity: "-"`) are in `app/src-tauri/tauri.release.conf.json` so everyday CI builds need no key. Windows ships the NSIS `-setup.exe` only: the MSI (WiX) rejects non-numeric pre-release versions such as `0.2.0-rc1`. Both Macs produce `Wax Drop.app.tar.gz`, so staged files are renamed `Wax.Drop_<version>_<arch>.*` (GitHub turns spaces in asset names into dots anyway); `packaging/latest_json.py` writes `latest.json` from them. `-rc` releases are published as normal releases, not pre-releases, because `releases/latest` skips pre-releases and the updater could not see them. Pull requests touching the release files run the whole build as a dry run with a throwaway key.
- Learned while building (in-app updates, task 8.3): the check and the install run on the Rust side (`app/src-tauri/src/updates.rs`), so the web view needs no updater permission and the `process` plugin is not needed (`AppHandle::restart` relaunches on macOS; on Windows the NSIS installer restarts the app). `requireSignedVersion` is on: an update is installed only if its signature also names the announced version, which stops a crafted `latest.json` from pairing a new version number with an older signed bundle. This is safe because every release is signed by the Tauri CLI, which records the version. An accepted update blocks new jobs, waits for the running one, then installs; a failed check stays silent and is retried a day later.
- GitHub Actions minutes are free on a public repo.
- Version number from the tag, shown in Settings.

### 11. "How to open" guide
One Markdown source (`app/docs/how-to-open.md`, macOS 15+ and Windows 11 sections with screenshots) is linked from the release notes and the download page, and attached to each release as a PDF, so it is written once. The download page shows the same steps next to its buttons, because people meet the warning before the app can help. The first-run screen only says, in one line, that the warning is expected and links to those steps (decided in #19: steps shown inside the app came too late to help). The pictures are redrawn copies of the macOS and Windows warning windows (`app/docs/how-to-open/illustrations.html`, rendered with headless Chrome), because a CI runner can't show the real Gatekeeper or SmartScreen prompts; `packaging/guide.py` renders them, prints the PDF and copies each platform's numbered steps into the release notes.

### 12. Naming
The app is **Wax Drop**, branded with the wax-seal icon (`design/icon/`) and the style in `design/style.md`; a separate monochrome glyph is used for the tray because the seal does not read below 32 px. The name appears in the window title, tray, installers `Wax Drop_<version>_<arch>.dmg|.exe`, bundle identifier `com.one-t.waxdrop`). The engine, CLI command and settings folder stay `auto-dj`, so existing scripts, the CLI and the migration path are unaffected. "Crate Feed" was rejected because cratefeed.com is a live crate-digging app; Tubecrate, Digger, Siphon and Backspin are also taken in this niche.

## Risks / Trade-offs

- [Unsigned macOS app: on macOS 15+ "right-click > Open" no longer bypasses Gatekeeper; users must use System Settings > Privacy & Security > Open Anyway] → the guide shows exactly that path with screenshots; the app is ad-hoc signed (Tauri does this) so Apple Silicon runs it at all.
- [Unsigned in-app updates on macOS] → updates downloaded by the Tauri updater are not quarantined, so Gatekeeper's warning appears only on first install.
- [Unsigned Windows app: SmartScreen "More info > Run anyway"; PyInstaller executables are a frequent antivirus false positive] → one-folder build (fewer heuristics hits than one-file), submit false positives to Microsoft if seen; code signing is the real fix and is a separate later change.
- [Windows 11 Smart App Control, when on, blocks every unsigned app with no "Run anyway"] → the guide says how to turn it off (Windows Security > App & browser control > Smart App Control settings > Off); only code signing avoids it.
- [YouTube changes break yt-dlp] → daily yt-dlp self-update before syncs; failures stay `failed` with the reason and can be retried from the UI.
- [Third-party ffmpeg/Deno download URLs move or vanish] → pinned URLs + checksums in the manifest; an app release updates them; a failed tool download shows an error instead of a half-working app.
- [Two writers: CLI and app on the same machine] → engine-side lock (exit 3) and engine-only writes.
- [Lost TOML comments when the engine rewrites config] → documented; the app is the expected editor.
- [WebView differences (WebView2 vs WKWebView)] → no cutting-edge CSS/JS APIs; test both in CI smoke and by hand before a release.

## Migration Plan

1. Archive the two pending changes (their remaining tasks are manual runs on the Mac and can be done any time).
2. Engine changes land first and ship to CLI users; on the next CLI run on the Mac, settings migrate to `~/Library/Application Support/auto-dj`. The existing launchd plist logs to `~/.config/auto-dj/sync.log`: reinstall it with `auto-dj schedule install` or let the app replace it.
3. App releases follow. Rollback: uninstall the app; the engine and CLI keep working with the migrated folder (or set `AUTO_DJ_HOME=~/.config/auto-dj` after moving files back).

