# auto-dj

Syncs YouTube playlists to a local music folder for DJay Pro, automatically.

## Requirements

- Python 3.11+
- [yt-dlp](https://github.com/yt-dlp/yt-dlp)
- [ffmpeg](https://ffmpeg.org/)

```bash
brew install yt-dlp ffmpeg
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

This creates `~/.config/auto-dj/config.toml`. Edit it to add your playlists:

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
| `--batch-size N` | 0 (unlimited) | Download at most N tracks per run |
| `--delay SECONDS` | from config | Seconds between downloads |

## Commands

```bash
auto-dj init                  # Create sample config
auto-dj sync                  # Download new tracks
auto-dj status                # Show per-playlist track counts
auto-dj install-schedule      # Schedule daily sync via launchd (default: 3:00 AM)
auto-dj install-schedule --hour 6  # Schedule at 6:00 AM
auto-dj uninstall-schedule    # Remove the schedule
```

## Scheduled Sync

```bash
auto-dj install-schedule          # daily at 3:00 AM (default)
auto-dj install-schedule --hour 6 # daily at 6:00 AM
auto-dj uninstall-schedule        # remove
```

The schedule runs `auto-dj sync` via a launchd plist at `~/Library/LaunchAgents/com.autodj.sync.plist`. Logs are written to `~/.config/auto-dj/sync.log`.

## Error Log

Download failures are appended to `~/.config/auto-dj/errors.log` with a timestamp and video ID.

## Notes

- Only new tracks are downloaded; already-downloaded tracks are skipped.
- Failed downloads are retried on the next sync run.
- Filenames use `<video_id>_<sanitized_title>.mp3` to guarantee uniqueness.
- Cover art, title, artist (channel), and album (playlist label) are embedded as ID3 tags.
