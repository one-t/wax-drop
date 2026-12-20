# Tasks

## 1. Engine: paths, locking, cleanup

- [x] 1.1 Add a settings-folder resolver (macOS/Windows/other, `AUTO_DJ_HOME` override) and use it for config, state and logs; verify with tests that patch `sys.platform` and the env var
- [x] 1.2 Migrate `~/.config/auto-dj` into the new folder on first command (move config/state/logs, write `MOVED.txt`, never touch MP3s); verify with a test on a temp home that `status` counts match before and after
- [x] 1.3 Exclusive job lock for `sync`/`prune`/`fix-art`/`redownload` with stale-lock takeover and exit code 3; verify with tests for held, stale and released locks (`redownload` gets the same lock when it is added in 2.x)
- [x] 1.4 Tool lookup via `AUTO_DJ_TOOLS_DIR` then `PATH`, passing `--ffmpeg-location` and `--js-runtimes deno:<path>` to yt-dlp when present; verify with tests on the built yt-dlp command line
- [x] 1.5 Delete a video's temporary files on failure and stale temporaries at sync start; verify with a test where the fake yt-dlp leaves `<id>.webm.part`
- [x] 1.6 Dry run writes nothing (no mkdir, rename, retag or DB write); verify with a test that compares the temp dir and DB before and after
- [x] 1.7 Ad-hoc URL sync uses the configured label when the URL is configured and never relabels; verify with a regression test
- [x] 1.8 Update README (settings location, migration, lock, reinstall-schedule note); verify the documented commands run

## 2. Engine: machine-readable interface

- [x] 2.1 `--events` JSON-lines emitter for `sync` (all event types in the spec), human output moved to stderr; verify with a test that parses every stdout line and checks the event order for success, failure and enumeration error
- [x] 2.2 `--events` for `fix-art` and `prune`; verify with tests
- [x] 2.3 `last_error` column with in-place schema upgrade, set on failure and cleared on success; verify with a test on a database created by the current schema
- [x] 2.4 `status --json`, `tracks --json [--playlist]` (artist from the stored title/channel split), `config show --json`; verify output shape with tests
- [x] 2.5 `playlist add|edit|remove`, `config set`, `playlist probe --json` with validation and atomic TOML writes (`tomli-w`); verify with tests for duplicates, invalid values and untouched entries
- [x] 2.6 `redownload VIDEO_ID` (file replaced only after success) and `prune --ids` / `prune --list --json`; verify with tests including a failed re-download keeping the old file
- [x] 2.7 Cancellation: SIGTERM and stdin `cancel`, child processes stopped, unfinished tracks left pending, partial files removed, final event `cancelled: true`; verify with a test that cancels a sync whose fake yt-dlp sleeps
- [x] 2.8 `doctor --json` and the stable exit codes 0–4; verify with tests
- [x] 2.9 Document the engine interface (commands, events, exit codes) in `docs/engine-interface.md`; verify each example against a real run

## 3. Engine packaging

- [x] 3.1 PyInstaller one-folder spec for the engine; verify `dist/auto-dj/auto-dj --version` and `doctor --json` run on this machine
- [x] 3.2 CI job (macOS arm64, macOS x64, Windows) that runs pytest and builds the frozen engine; verify the artifacts run `doctor --json` on each runner

## 4. Desktop app shell

- [x] 4.1 Scaffold Tauri 2 (product name Wax Drop, identifier `com.one-t.waxdrop`, icons generated with `tauri icon design/icon/wax-drop-icon-1024.png`, CSS tokens from `design/style.md`) + Svelte 5 + Vite + TypeScript in `app/`, with the frozen engine as a bundled resource; verify `tauri dev` opens a window that shows `doctor --json` output
- [x] 4.2 Rust job runner: spawn engine commands, stream stdout lines to the UI as events, cancel (stdin `cancel`, SIGTERM, process-tree kill after 10 s), one job at a time; verify with a Rust test using a fake engine script
- [ ] 4.3 Tray/menu-bar icon (`design/icon/tray-*.png`, template image on macOS, tinted to the taskbar theme on Windows) with Open / Sync now / Quit and a syncing state; closing the window hides it; single instance; verify by hand on macOS and Windows
- [x] 4.4 App settings store (`app.json`: sync hour, daily on/off, launch at login, last scheduled run) in the engine's settings folder; verify values survive restart

## 5. Managed tools

- [x] 5.1 Tool manifest (URLs + SHA-256 per platform/arch for yt-dlp, Deno, ffmpeg/ffprobe) and a downloader with progress, checksum verification and keep-previous-on-failure; verify with tests against a local file server, including a checksum mismatch
- [x] 5.2 Daily `yt-dlp -U` before a sync, logged on failure; tool versions shown in Settings; verify by hand with an old pinned yt-dlp (built in the engine's `sync`, so the app's Sync screen and scheduler get it without app code; tool versions are in `doctor --json` for the Settings screen, which is task 6.9)
- [x] 5.3 Wire the tools into the app (bug #34): at startup download whatever is missing into the app's tools folder with progress and a Retry on failure, and start every engine command with `AUTO_DJ_TOOLS_DIR`; exit 2 from the app never shows a `brew`/`winget` hint; verify in CI on macOS arm64, macOS x64 and Windows that the app fills an empty tools folder and the engine check then finds every tool there (macOS: the built `.app` with an empty app-data folder) (verified in PR #36's CI: all four tools installed with SHA-256 verified into an empty folder on all three runners, `doctor` then finds every tool there; the macOS `.app` filled `~/Library/Application Support/com.one-t.waxdrop/tools` with no quarantine flag; the existing-library run downloaded nothing)

## 6. Screens

- [ ] 6.1 First-run setup: one-line unsigned-app note linking the how-to-open steps (#19), music folder picker, DJay Pro steps, first playlist, launch-at-login, CLI-schedule detection and replacement, existing-library migration path; verify both the new-user and existing-library flows by hand (built: CI walks both flows on macOS and Windows, including replacing a real CLI schedule; the hand check on a Mac and a Windows PC is a `needs-mat` issue. Launch at login is saved here and registered with the OS in 7.2)
- [x] 6.2 Playlists: add (probe, suggested label), edit label/max tracks, remove (files kept); verify invalid-URL and duplicate errors show
- [x] 6.3 Sync: start, live per-track rows, remaining count, cancel, summary; verify against a real playlist and a cancel mid-run (verified locally against real YouTube in the dev frontend with the real engine; CI's tauri dev smoke cancels a real sync on macOS and Windows)
- [x] 6.4 Library: per-playlist counts, failed list with last error, retry all/selected; verify retry of a selection only affects it (engine: `retry --url --ids --json`, tested; CI's existing-library smoke retries 2 of 3 failed tracks on macOS and Windows and checks only those 2 are pending)
- [x] 6.5 Track list: search, status, date, reveal in Finder/Explorer, re-download; verify search filtering with a component test (component test mounts the screen in jsdom; re-download runs the engine's `redownload` job right away rather than waiting for the next sync, old file kept until the new one is complete; verified locally against real YouTube, and CI's existing-library smoke searches, reveals a file and checks a failed re-download keeps it on macOS and Windows)
- [x] 6.6 Logs: sync and error logs, live during a sync, errors-only filter; verify by hand during a sync (engine: `sync --events` appends its human lines to `sync.log`, `logs --json`, tested; checked locally in the dev frontend with the real engine during real YouTube syncs; CI's tauri dev smoke opens Logs during a real sync and after it on macOS and Windows, and the existing-library smoke checks the errors-only filter)
- [x] 6.7 Prune: orphan list with selection and one confirmation with the count; verify only the selected files are deleted (the list runs `prune --list --json` when the screen is opened; a selected video ID deletes its orphan in every playlist, and the screen ticks and counts them all; verified locally in the dev frontend with the real engine against the real YouTube playlist, 2 of 3 orphans deleted and the third and the live track kept; CI's existing-library smoke deletes 2 of 4 orphans on macOS and Windows and checks only those files are gone)
- [x] 6.8 Fix cover art with progress and result; verify on files with art removed (a "Cover art" card on the Library screen runs `fix-art --events` as a job: "Checked n of N files…" while it runs, then files updated, already with art and failed, with each failure listed; verified locally with the real engine on two real downloads from the TF2 playlist with their art stripped plus a broken MP3: 2 updated, 1 failed, art back in both; CI's existing-library smoke runs it from the screen on macOS and Windows on a real MP3 without art and checks the thumbnail is embedded and the broken file is listed)
- [x] 6.9 Settings: music folder (move-or-leave prompt, DJay reminder), workers, delay, daily sync on/off and hour, launch at login, tool versions; verify each value reaches `config.toml` or `app.json` (engine: `config set output_dir PATH --move` moves the playlists' folders under the job lock, tested; the screen also shows the app version. Verified locally in the dev frontend with the real engine on two real TF2 downloads: folder moved with its 3 files, other folder left, `config.toml` got the new folder, workers 2 and delay 1.5, `app.json` daily sync off, 22:00, launch at login off. CI's existing-library smoke does the same on macOS and Windows and checks `config.toml`, `app.json` and the files; the new-user smoke checks the versions shown. Launch at login is registered with the OS in 7.2, the daily sync runs in 7.1)
- [x] 6.10 Visual pass to `design/list-redesign.html` (approved by Mat 2026-12-20): shared styles in `app.css` (cards, stat cards, pills, progress bars, segmented filters, search field, sticky table header, row hover, tabular numbers); Home gets summary stats, Sync now at the top, search, All/Needs attention/Complete filter, order (yours/A–Z/largest) and compact rows with art, progress bar, count and status pill; Library gets click-to-sort columns (failed first by default), dimmed zero dashes, red failures, a totals row and a sticky header; lists scroll inside the window; Library nav shows a failed-count badge; apply the same components to Tracks, Playlists, Logs, Prune and Settings so every screen matches. Verify with a fixture library of 40+ playlists (one with 3,000+ tracks): screenshots of every screen at 1280×800 and 900×700 attached to the PR from CI or a local Vite run, no horizontal scroll, and existing tests still pass.

## 7. Background behaviour

- [x] 7.1 Scheduler: minute tick, run once per day after the chosen hour, catch-up after sleep/startup, skip while a job runs; verify with a Rust test using an injected clock (`cargo test -p wax-drop-scheduler`: minute ticks over three days start one sync each day at the hour, a sync missed while asleep or closed runs once on the first tick after, a due sync waits while another job runs, off/setup-not-done never starts one, a new hour applies at once; CI also starts the real app on macOS and Windows with a missed slot and checks it starts one real sync by itself and records it in `app.json`)
- [ ] 7.2 Autostart (hidden in tray) and completion notifications on both platforms (click opens the failed list); verify by hand after a reboot and a scheduled run (built: `cargo test -p wax-drop-scheduler` checks the notification text from the engine's `run_finished` counts, silent when nothing was added or failed; CI's new-user and existing-library smokes check the login item is registered with `--autostart` after setup and removed when Settings turns it off, on macOS and Windows; CI's scheduler run starts the app with `--autostart`, checks the window stays hidden, the notification matches the real sync's counts and a click opens the Library's failed list. The hand check after a reboot and a real scheduled run is a `needs-mat` issue)

## 8. Releases and distribution

- [x] 8.1 Tauri updater key pair (private key and password as GitHub Actions secrets, a copy in the owner's password manager; public key in the app config); verify a locally signed bundle verifies with the public key
- [x] 8.2 Tag-triggered workflow: pytest, freeze engine, build on the three runners, sign update bundles, publish a release with installers, `latest.json` and the guide; verify a `v0.2.0-rc1` tag produces all of them (verified: the owner's `v0.2.0-rc1` tag ran the release workflow green on all three runners and published the release with both `.dmg`s, the Windows setup `.exe`, both macOS `.app.tar.gz` update bundles, `latest.json` and `How-to-open-Wax-Drop.pdf`; every `latest.json` signature checks out against the app's updater public key, and the release notes put each installer link next to its steps)
- [ ] 8.3 In-app update check at startup and daily, deferred while a job runs, relaunch after install; verify by updating rc1 to rc2 on both platforms with playlists and state kept (built: CI's `tauri dev` run on macOS and Windows gets a 9.9.9 offer from a local update server, accepts it during a real sync, waits for the sync, then refuses the tampered bundle. Updating rc1 to rc2 needs the first `v*` tags, which only the owner pushes)
- [ ] 8.4 "How to open" guide (macOS 15+ and Windows 11, with screenshots) linked from release notes and the download page, attached as PDF, and opened by first-run's one-line note (#19); verify a non-technical tester installs from the Releases page unassisted (built: `app/docs/how-to-open.md` with redrawn pictures; `packaging/guide.py` makes the release notes, which put each installer link next to its steps, and the PDF, both checked in the release dry run. The tester check needs the first `v*` tag, which only the owner pushes)

## 9. Integration checks

- [ ] 9.1 Fresh Windows 11 VM and a fresh Mac: install, first-run setup, sync a real playlist, check MP3 tags and art, DJay Pro sees the folder
- [ ] 9.2 The existing Mac library: install the app, confirm migration keeps all counts, the CLI schedule is replaced, and a scheduled sync runs overnight
- [ ] 9.3 Run `auto-dj` CLI and the app against the same library: a CLI sync during an app sync exits 3 and nothing is corrupted

## Workflow follow-up

- Archive `fix-sync-bugs-windows-support` and `retry-transient-download-errors` before archiving this change.
- Later change: code signing and notarization (Apple Developer account; Windows signing certificate or Azure Trusted Signing).
