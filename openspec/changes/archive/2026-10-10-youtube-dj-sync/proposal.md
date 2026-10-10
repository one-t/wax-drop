## Why

Building a music library for DJing is tedious when tracks live across multiple YouTube playlists — downloads are manual, metadata is inconsistent, and DJay Pro never sees the new files. This tool automates the full pipeline so the library stays current without any manual steps.

## What Changes

- New CLI/daemon that reads configured YouTube playlist URLs and downloads any new tracks as audio files
- Audio files are written to a watched folder that DJay Pro is configured to scan
- Track metadata (title, artist, album art) is embedded into each file from YouTube video data
- A local state database tracks what has already been downloaded to avoid re-downloading
- A scheduler runs the sync on a configurable interval (e.g., daily, hourly)

## Capabilities

### New Capabilities
- `playlist-tracking`: Enumerates videos in configured YouTube playlists and persists a record of known/downloaded tracks
- `audio-download`: Downloads audio from YouTube videos and converts to a DJ-friendly format (MP3 or AIFF) with embedded metadata
- `djay-integration`: Manages the output directory structure and file naming so DJay Pro can discover tracks automatically
- `sync-scheduler`: Runs the full sync pipeline on a configurable periodic schedule (cron or daemon)

### Modified Capabilities

## Impact

- New project — no existing code affected
- External dependencies: `yt-dlp` (download engine), `ffmpeg` (audio conversion), YouTube Data API v3 or yt-dlp playlist enumeration (no API key needed)
- Output directory must be on a path DJay Pro watches (e.g., `~/Music/Auto DJ/`)
- macOS-only initially (DJay Pro constraint); scheduler via `launchd` plist or cron
