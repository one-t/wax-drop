## Why

A review against real data (2026-10-09) found that the scheduled sync has never succeeded (132 "yt-dlp, ffmpeg not found on PATH" failures under launchd), none of the 7,591 downloaded MP3s has cover art, pruned tracks are never re-downloaded when re-added, and `sync` never prints the first-run DJay setup message. The tool also cannot run on Windows: `sync` crashes on the macOS-only notification call and scheduling is launchd-only.

## What Changes

- Fix: launchd plist carries the installing shell's `PATH`, so scheduled syncs find yt-dlp/ffmpeg
- Fix: cover art URL falls back to `https://i.ytimg.com/vi/<id>/hqdefault.jpg` when flat playlist entries lack `thumbnail`; embedded art uses the image's real MIME type
- Fix: `prune` forgets deleted tracks in the state DB so re-added videos download again
- Fix: `sync` prints the DJay setup message when it creates the output directory
- New: `auto-dj fix-art` embeds missing cover art into existing MP3s
- New: Windows support — Task Scheduler for `schedule install|remove|status`, notification only on macOS, UTF-8 log files, Windows-safe folder names, overwrite-safe file rename, platform-specific install hints

## Capabilities

### New Capabilities

### Modified Capabilities
- `audio-download`: cover art fallback and MIME type; `fix-art` backfill
- `djay-integration`: Windows-safe folder names; first-run message
- `playlist-tracking`: prune updates state
- `sync-scheduler`: PATH in launchd job; Windows Task Scheduler; platform-neutral notifications and logs

## Impact

- Code: `auto_dj/cli.py`, `auto_dj/config.py`, `auto_dj/db.py`, `auto_dj/downloader.py`, `auto_dj/playlist.py`, `auto_dj/scheduler.py`
- Existing launchd schedule must be reinstalled to pick up `PATH`
- Not addressed: intermittent YouTube HTTP 403s (server-side; already on latest yt-dlp; `auto-dj retry` covers them)
