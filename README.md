<p align="center">
  <img src="site/icon-256.png" width="128" alt="Wax Drop icon">
</p>
<h1 align="center">Wax Drop</h1>
<p align="center"><b>Your YouTube playlists, straight into your DJ crate.</b><br>
Tagged 320 kbps MP3s in a folder DJay Pro watches, synced every day. Free for macOS and Windows.</p>
<p align="center">
  <a href="https://one-t.github.io/wax-drop/">Website</a> ·
  <a href="https://github.com/one-t/wax-drop/releases">Download</a> ·
  <a href="docs/engine-interface.md">Engine interface</a> ·
  <a href="https://github.com/one-t/wax-drop/issues">Report a problem</a>
</p>
<p align="center">
  <a href="https://github.com/one-t/wax-drop/actions/workflows/ci.yml"><img src="https://github.com/one-t/wax-drop/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/platform-macOS%20%7C%20Windows-8e1b24" alt="macOS and Windows">
  <img src="https://img.shields.io/badge/license-MIT-2d3339" alt="MIT license">
</p>
<p align="center"><img src="site/app.png" width="760" alt="Wax Drop design preview"></p>

> **Status:** the desktop app is being built in the open ([plan](openspec/changes/desktop-app/tasks.md)).
> The sync engine below, the `auto-dj` command-line tool, works today.

# auto-dj (the engine)

Syncs YouTube playlists to a local music folder for DJay Pro, automatically.

## Requirements

- Python 3.11+
- [yt-dlp](https://github.com/yt-dlp/yt-dlp)
- [ffmpeg](https://ffmpeg.org/)

```bash
brew install yt-dlp ffmpeg                    # macOS
winget install yt-dlp.yt-dlp Gyan.FFmpeg      # Windows
```

## Installation

```bash
pip install -e .
```

## Setup

### 1. Create config

```bash
auto-dj init
```

This creates `config.toml` in the settings folder (see [Where files live](#where-files-live)). Edit it to add your playlists:

```toml
output_dir = "~/Music/Auto DJ"
download_delay_seconds = 2

[[playlist]]
url = "https://www.youtube.com/playlist?list=YOUR_PLAYLIST_ID"
label = "House Music"

[[playlist]]
url = "https://www.youtube.com/playlist?list=ANOTHER_PLAYLIST_ID"
label = "Techno"
```

### 2. Configure DJay Pro

Open **DJay Pro → Settings → Music Sources → Add Folder**, then select `~/Music/Auto DJ`.

New tracks appear after DJay Pro's next library scan (triggered on app open or manual refresh).

### 3. Run a sync

```bash
auto-dj sync
```

Options:

| Flag | Default | Description |
|------|---------|-------------|
| `--limit N` | unlimited | Download at most N tracks per run |
| `--delay SECONDS` | from config | Seconds between download starts |
| `--workers N` | 3 | Parallel downloads |
| `--dry-run` | off | List what would be downloaded, download nothing |

You can also sync playlists without a config file: `auto-dj sync <playlist-url> [...]`.

Per-playlist option: `max_tracks = N` in a `[[playlist]]` entry only tracks the last N videos.

## Commands

```bash
auto-dj init                     # Create sample config
auto-dj sync                     # Download new tracks
auto-dj status                   # Per-playlist counts: total / done / pending / failed / orphaned
auto-dj retry [--playlist NAME]  # Reset failed downloads to pending
auto-dj retry --ids ID,ID        # ...only these videos (add --url URL for one playlist)
auto-dj logs [-n 50] [-f]        # Show sync and error logs (-f to follow)
auto-dj prune [--yes]            # Delete MP3s for videos removed from their playlist
auto-dj fix-art                  # Embed missing cover art into existing MP3s
auto-dj tracks [--playlist URL]  # List tracked tracks and their status
auto-dj redownload VIDEO_ID      # Download one track again (old file kept until it succeeds)
auto-dj playlist add URL [--label NAME] [--max-tracks N]   # also: playlist edit / remove / probe
auto-dj config show              # Show settings; change one with: auto-dj config set workers 4
auto-dj doctor                   # Check yt-dlp / ffmpeg / ffprobe / deno and show file locations
auto-dj schedule install         # Schedule a daily sync (default: 3:00 AM)
auto-dj schedule install --hour 6
auto-dj schedule status          # Show whether the schedule is active
auto-dj schedule remove          # Remove the schedule
```

Exit codes: 0 ok, 1 usage/config error, 2 tool missing, 3 another job running, 4 finished with
failures. For scripts and the Wax Drop app, most commands also take `--json` or `--events`; see
[docs/engine-interface.md](docs/engine-interface.md). Note that `playlist`/`config set` rewrite
`config.toml` without its comments.

## Scheduled Sync

```bash
auto-dj schedule install          # daily at 3:00 AM (default)
auto-dj schedule install --hour 6 # daily at 6:00 AM
auto-dj schedule remove           # remove
```

Logs are written to `sync.log` in the settings folder.

- **macOS:** a launchd plist at `~/Library/LaunchAgents/com.autodj.sync.plist`. It saves the `PATH` of the shell you run `schedule install` from, so run it from a terminal where `yt-dlp` and `ffmpeg` work. Schedules installed before this fix lack `PATH` and fail with "not found on PATH"; reinstall with `auto-dj schedule remove && auto-dj schedule install --hour H`.
- **Windows:** a Task Scheduler task `auto-dj-sync` that runs `sync.cmd` from the settings folder.

## Windows

```powershell
winget install Python.Python.3.12 yt-dlp.yt-dlp Gyan.FFmpeg
pip install -e .
auto-dj init          # creates %LOCALAPPDATA%\auto-dj\config.toml
auto-dj sync
auto-dj schedule install --hour 3
```

Point DJay Pro for Windows at your `output_dir` (default `C:\Users\<you>\Music\Auto DJ`). Desktop notifications are macOS-only.

## Where files live

Settings (`config.toml`), sync state (`state.db`) and logs (`sync.log`, `errors.log`) live in one folder:

| OS | Settings folder |
|---|---|
| macOS | `~/Library/Application Support/auto-dj` |
| Windows | `%LOCALAPPDATA%\auto-dj` |
| Linux | `~/.config/auto-dj` |

Set `AUTO_DJ_HOME` to use a different folder. Your MP3s stay in `output_dir`; nothing here moves them.

**Upgrading from an older version (macOS, Windows):** the first command you run moves `config.toml`,
`state.db` and the logs out of `~/.config/auto-dj` into the folder above and leaves a `MOVED.txt`
there saying where they went. It does this only once, and never if the new folder already has a
`config.toml`. If you had a schedule installed, run `auto-dj schedule install` again so the scheduled
sync writes its log to the new folder.

**Tools:** yt-dlp and ffmpeg are looked up in `AUTO_DJ_TOOLS_DIR` first (the Wax Drop app keeps
its own copies there, plus Deno, which yt-dlp needs for YouTube), then on your `PATH`. Keep yt-dlp
up to date (`yt-dlp -U`, `brew upgrade yt-dlp`): old versions get `HTTP Error 403` from YouTube.

**One job at a time:** `sync`, `prune` and `fix-art` take a lock (`job.lock` in the settings
folder). If another one is already running, the command stops with exit code 3. The lock is
released when the job ends, even if it crashes or is killed. `sync --dry-run` doesn't need it and
writes nothing.

## Error Log

Download failures are appended to `errors.log` in the settings folder, with a timestamp and video ID.

## Notes

- Only new tracks are downloaded; already-downloaded tracks are skipped.
- Failed downloads are not retried automatically; run `auto-dj retry` and then `auto-dj sync`.
- Tracks removed from a playlist are marked **orphaned** in `auto-dj status`. Their files stay on disk until you run `auto-dj prune`. If a track is re-added, it returns to downloaded without re-downloading; if you pruned it, it is downloaded again.
- Filenames use `<video_id>_<sanitized_title>.mp3` to guarantee uniqueness.
- Audio is encoded as 320kbps MP3. Cover art, title, artist, and album (playlist label) are embedded as ID3 tags. Titles like `Artist - Title` are split into artist and title; otherwise the channel name is used as the artist.
- If [`bpm-tag`](https://www.pogo.org.uk/~mark/bpm-tools/) is installed, a BPM tag is added too.
- Downloads made before cover art was fixed have no art; run `auto-dj fix-art` once (not while a sync is running).
- Private playlists are not supported.

## Building the frozen engine

The desktop app ships the engine as a standalone folder built with PyInstaller (no Python needed
on the user's machine). Build it on the platform you want it for:

```bash
uv run --extra build pyinstaller packaging/auto-dj.spec --noconfirm
dist/auto-dj/auto-dj --version        # dist\auto-dj\auto-dj.exe on Windows
dist/auto-dj/auto-dj doctor --json
```

CI builds it on macOS (Apple silicon and Intel) and Windows and keeps each folder as a build artifact.

## License

MIT. See [LICENSE](LICENSE).
