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
- Tauri plugins used: `shell` (spawn the sidecar), `autostart`, `notification`, `dialog` (folder picker), `opener` (reveal in Finder/Explorer), `single-instance`, plus the core tray API.

### 2. PyInstaller one-folder build, shipped as an app resource
`--onedir` starts in well under a second; `--onefile` unpacks to a temp folder on every start (1–3 s, and a common antivirus trigger on Windows). The folder ships in the Tauri bundle's resources and is spawned by absolute path through the shell plugin's scoped command. Built natively on each CI runner (PyInstaller cannot cross-compile).

### 3. App ↔ engine protocol: CLI arguments in, JSON lines out
Every UI action maps to one engine command (see the `engine-interface` spec): queries use `--json`, jobs use `--events`. The Rust side spawns the command, forwards each stdout line to the web view as a Tauri event, and keeps the child handle for cancel. No socket, no daemon: each job is a process, so a crash in one job cannot wedge the app, and the CLI is exercised by the same code path the app uses.
- Cancel: SIGTERM on macOS. On Windows there is no SIGTERM for console children, so the engine also reads stdin and treats a `cancel` line as the request; the Rust side kills the process tree (Job Object) as a fallback after 10 s.
- The engine sets each yt-dlp/ffmpeg child into its process group/job so cancellation stops them too.

### 4. Engine owns all writes to config and state
The UI never edits `config.toml` or `state.db` directly; it calls `playlist add|edit|remove` and `config set`. One writer, one validator, and the CLI and app cannot drift. TOML is written with `tomli-w` to a temp file and atomically replaced (comments in hand-edited configs are lost; acceptable, noted in the README).

### 5. App-only settings stay in the app
The sync hour, daily-sync on/off and launch-at-login are app concerns: stored by the app (Tauri `store` plugin) in the same settings folder as `app.json`. Workers and delay are engine settings (`config.toml`) so CLI runs honour them too.

### 6. Scheduler inside the app
A Rust timer checks once a minute: if daily sync is on, the hour has passed today, and `last_scheduled_run` is before today's slot, start a sync. This one rule covers both the normal case and "missed while asleep/off", without OS scheduler entries. The engine's lock (exit 3) is the final guard against overlap with a CLI run.
- **Over keeping launchd/Task Scheduler:** those run with no UI, so no tray state, no notification click-through, and the PATH/environment problems that broke the CLI schedule before.

### 7. Managed tools: download on first run, pinned and verified
The app keeps a manifest (in the app bundle) of tool URLs and SHA-256 per platform/arch:
- yt-dlp: official standalone builds (`yt-dlp.exe`, `yt-dlp_macos`) from yt-dlp's GitHub releases. Updated with `yt-dlp -U` at most once a day before a sync; the standalone binary verifies its own update signature.
- Deno: required by current yt-dlp to solve YouTube's JavaScript challenges (yt-dlp issue #15012). Official release zip per platform/arch.
- ffmpeg + ffprobe: Windows from yt-dlp's FFmpeg-Builds (win64 GPL); macOS from martin-riedl.de static builds (arm64 and x86_64; evermeet.cx has no Apple Silicon builds).
The engine gets `AUTO_DJ_TOOLS_DIR` and passes `--ffmpeg-location` and `--js-runtimes deno:<path>` to yt-dlp. Pins for ffmpeg/Deno change only with an app release; yt-dlp floats because YouTube breaks old versions within weeks.
- **Over bundling tools in the installer:** ffmpeg alone is ~70–80 MB per arch, and yt-dlp would be stale by the time a friend installs it.
- `bpm-tag` is not provided in the app; BPM tagging stays a CLI-only extra (DJay analyses BPM itself).

### 8. Settings folder per OS, migrated once
`~/Library/Application Support/auto-dj` (macOS) and `%LOCALAPPDATA%\auto-dj` (Windows, local not roaming: `state.db` is machine-specific). One resolver in the engine (`AUTO_DJ_HOME` override for tests); the app reads the path from `doctor --json` rather than computing it. Migration moves config, state and logs, never MP3s, since DJay Pro's library points at the music files.

### 9. UI stack: Svelte 5 + Vite + TypeScript
Small bundle and little boilerplate for six screens (Setup, Playlists, Sync, Library/Tracks, Logs, Settings). React would also work; Svelte is chosen for size and simplicity, not capability. Styling with plain CSS variables (light/dark follows the OS). No router library: a tab bar.

### 10. Releases: GitHub Actions matrix, direct distribution
On a `v*` tag, a workflow builds on `windows-latest`, an Apple Silicon macOS runner and an Intel macOS runner: run pytest, freeze the engine, smoke-test it (`doctor --json`), `tauri build`, and attach the three installers plus the "How to open" guide to a **draft release on the private repo**. The owner downloads them and shares them directly (messages, shared drive, USB). No public repo or download site.
- **No in-app auto-update in v1:** the Tauri updater needs an endpoint the app can reach anonymously, and a private repo's releases are not. Users install a new version over the old one; settings and state live outside the app bundle, so they survive. Revisit if a public download location appears (adding the updater then is one plugin, a key pair and a `latest.json`).
- Version number from the tag, shown in Settings, so the owner can tell who is behind.

### 11. "How to open" guide
One Markdown source (`app/docs/how-to-open.md`, macOS 15+ and Windows 11 sections with screenshots) is rendered to a PDF attached to each release and bundled into the first-run screen, so it is written once.

### 12. Naming
The app is **Wax Drop** (window title, tray, installers `Wax Drop_<version>_<arch>.dmg|.exe`, bundle identifier `com.one-t.waxdrop`). The engine, CLI command and settings folder stay `auto-dj`, so existing scripts, the CLI and the migration path are unaffected. "Crate Feed" was rejected because cratefeed.com is a live crate-digging app; Tubecrate, Digger, Siphon and Backspin are also taken in this niche.

## Risks / Trade-offs

- [Unsigned macOS app: on macOS 15+ "right-click > Open" no longer bypasses Gatekeeper; users must use System Settings > Privacy & Security > Open Anyway] → the guide shows exactly that path with screenshots; the app is ad-hoc signed (Tauri does this) so Apple Silicon runs it at all. Each manually installed new version may show the warning again.
- [Friends fall behind on versions with no auto-update; an old app's pinned ffmpeg/Deno URLs may break] → yt-dlp still self-updates (the part YouTube breaks); version shown in Settings; tool download errors say to ask for a newer version.
- [Unsigned Windows app: SmartScreen "More info > Run anyway"; PyInstaller executables are a frequent antivirus false positive] → one-folder build (fewer heuristics hits than one-file), submit false positives to Microsoft if seen; code signing is the real fix and is a separate later change.
- [YouTube changes break yt-dlp] → daily yt-dlp self-update before syncs; failures stay `failed` with the reason and can be retried from the UI.
- [Third-party ffmpeg/Deno download URLs move or vanish] → pinned URLs + checksums in the manifest; an app release updates them; a failed tool download shows an error instead of a half-working app.
- [GitHub Actions minutes: private repo, macOS minutes count 10×] → build only on tags, cache Rust/pip/npm; roughly 2 macOS builds × ~15 min × 10 = ~300 of the free 2,000 minutes per release.
- [Two writers: CLI and app on the same machine] → engine-side lock (exit 3) and engine-only writes.
- [Lost TOML comments when the engine rewrites config] → documented; the app is the expected editor.
- [WebView differences (WebView2 vs WKWebView)] → no cutting-edge CSS/JS APIs; test both in CI smoke and by hand before a release.

## Migration Plan

1. Archive the two pending changes (their remaining tasks are manual runs on the Mac and can be done any time).
2. Engine changes land first and ship to CLI users; on the next CLI run on the Mac, settings migrate to `~/Library/Application Support/auto-dj`. The existing launchd plist logs to `~/.config/auto-dj/sync.log`: reinstall it with `auto-dj schedule install` or let the app replace it.
3. App releases follow. Rollback: uninstall the app; the engine and CLI keep working with the migrated folder (or set `AUTO_DJ_HOME=~/.config/auto-dj` after moving files back).

## Open Questions

- The icon: source artwork still to be made; it plugs into `tauri icon` (task 4.1) and does not change the specs or tasks.
