# Spec Delta

## Purpose

A stable, machine-readable interface to the auto-dj engine so a front end (the desktop app, or a script) can run jobs, follow their progress, query state and edit settings without parsing human-readable output.

## ADDED Requirements

### Requirement: Event stream for long-running commands
`auto-dj sync`, `auto-dj fix-art` and `auto-dj prune` SHALL accept `--events`. With it, the command SHALL write one JSON object per line to stdout and nothing else to stdout. Each object SHALL have a `type` and a UTC `ts`. Human-readable output, if any, SHALL go to stderr.

#### Scenario: Every stdout line is an event
- **WHEN** `auto-dj sync --events` runs
- **THEN** every line on stdout parses as a JSON object with `type` and `ts`

### Requirement: Sync event types
A sync with `--events` SHALL emit `run_started`, then per playlist `playlist_started` (label, url) and either `playlist_error` (message) or `playlist_enumerated` (found, pending), then per track `track_started`, `track_done` (path, seconds) or `track_failed` (message), and finally `run_finished` with downloaded, failed and enumeration-error counts and whether it was cancelled. Track events SHALL carry `video_id`, `title` and the playlist `url`.

#### Scenario: Successful track
- **WHEN** a track downloads during `sync --events`
- **THEN** a `track_started` event and later a `track_done` event with the same `video_id` are emitted

#### Scenario: Playlist enumeration fails
- **WHEN** a playlist cannot be enumerated during `sync --events`
- **THEN** a `playlist_error` event is emitted and the run continues with the next playlist

#### Scenario: Run summary
- **WHEN** a sync finishes after downloading 3 tracks with 1 failure
- **THEN** the last event is `run_finished` with `downloaded` 3, `failed` 1 and `cancelled` false

### Requirement: Progress events for maintenance commands
`fix-art --events` SHALL emit `job_started` (total), `item_done` or `item_failed` per file, and `job_finished` (updated, failed). `prune --events` SHALL emit `item_done` per deleted file and `job_finished` (deleted).

#### Scenario: Fix art progress
- **WHEN** `auto-dj fix-art --events` processes 10 files
- **THEN** it emits `job_started` with total 10, ten item events, and `job_finished`

### Requirement: JSON queries
`auto-dj status --json` SHALL print every configured playlist with its counts by status. `auto-dj tracks --json [--playlist URL]` SHALL print every tracked track with video ID, playlist URL, title, artist, status, download time, file path (when downloaded) and last error (when failed). `auto-dj config show --json` SHALL print the current settings and playlists.

#### Scenario: Tracks of one playlist
- **WHEN** `auto-dj tracks --json --playlist <url>` runs
- **THEN** it prints a JSON array of that playlist's tracks only

### Requirement: Settings and playlist editing commands
The engine SHALL provide `auto-dj playlist add URL [--label L] [--max-tracks N]`, `auto-dj playlist edit URL [--label L] [--max-tracks N]`, `auto-dj playlist remove URL`, and `auto-dj config set KEY VALUE` for `output_dir`, `download_delay_seconds` and `workers`. Each SHALL validate its input, rewrite the config file atomically, and keep all entries it did not change.

#### Scenario: Add a playlist
- **WHEN** `auto-dj playlist add <url> --label House` runs with a reachable public playlist
- **THEN** the config gains that entry, existing entries are unchanged, and the command exits 0

#### Scenario: Add a duplicate
- **WHEN** the URL is already configured
- **THEN** the command exits non-zero and the config is unchanged

#### Scenario: Invalid setting
- **WHEN** `auto-dj config set workers 0` runs
- **THEN** the command exits non-zero and the config is unchanged

### Requirement: Playlist lookup
`auto-dj playlist probe URL --json` SHALL report whether the URL is a reachable public playlist and, if so, its title and video count, without changing any state.

#### Scenario: Private playlist
- **WHEN** the URL is a private playlist
- **THEN** the command prints `{"ok": false, ...}` with a reason and exits non-zero

### Requirement: Cancellation
When a running job receives a termination request (SIGTERM on macOS; on Windows, a line `cancel` on stdin or process termination), it SHALL stop starting new work, stop running yt-dlp/ffmpeg child processes, leave unfinished tracks `pending`, remove their partial files, and with `--events` emit its final event with `cancelled` true before exiting.

#### Scenario: Cancel mid-sync
- **WHEN** a sync with 2 downloads running is cancelled
- **THEN** both tracks stay `pending`, no `<video_id>.*` temporary files remain, and `run_finished` has `cancelled` true

### Requirement: Tools check
`auto-dj doctor --json` SHALL report, for each required tool, whether it was found, its path and its version, and where settings, state and logs are stored.

#### Scenario: Missing ffmpeg
- **WHEN** ffmpeg is not found
- **THEN** `doctor --json` reports ffmpeg as missing and exits non-zero

### Requirement: Stable exit codes
Engine commands SHALL exit 0 on success, 1 on a usage or config error, 2 when a required tool is missing, 3 when another job is already running, and 4 when a job finished with failures.

#### Scenario: Sync with failures
- **WHEN** a sync completes and one download failed
- **THEN** the exit code is 4
