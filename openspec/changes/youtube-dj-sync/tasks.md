## 1. Project Setup

- [x] 1.1 Create Python project structure with `pyproject.toml` (Click, yt-dlp, mutagen, toml dependencies)
- [x] 1.2 Create `auto_dj/` package with `__init__.py` and entry point registered as `auto-dj` CLI
- [x] 1.3 Verify `yt-dlp` and `ffmpeg` are available at runtime with helpful error messages if missing

## 2. Configuration

- [x] 2.1 Define `~/.config/auto-dj/config.toml` schema with `playlist` entries (url, label) and optional `output_dir` and `download_delay_seconds`
- [x] 2.2 Implement config loader that reads and validates the TOML file
- [x] 2.3 Implement `auto-dj init` command that creates a sample config file if none exists

## 3. State Database

- [x] 3.1 Create SQLite schema: `videos` table with columns `video_id`, `playlist_id`, `title`, `status`, `downloaded_at`
- [x] 3.2 Implement `StateDB` class with methods: `upsert_video`, `get_pending`, `mark_downloaded`, `mark_failed`
- [x] 3.3 Ensure database file and parent directory are created on first use

## 4. Playlist Tracking

- [x] 4.1 Implement `enumerate_playlist(url)` using `yt-dlp --flat-playlist -J` to extract video IDs and titles
- [x] 4.2 Implement sync step that inserts newly discovered videos into state DB with status `pending`
- [x] 4.3 Handle yt-dlp errors (unavailable playlist, network failure) by logging and continuing

## 5. Audio Download

- [x] 5.1 Implement `download_track(video_id, output_path)` using yt-dlp to extract audio and ffmpeg to convert to MP3 320kbps
- [x] 5.2 Implement filename sanitizer: `<video_id>_<sanitized_title>.mp3` with non-`[A-Za-z0-9 _-]` replaced by underscores, max 100 chars for title part
- [x] 5.3 Embed ID3 metadata (title, artist/channel, album/playlist-label, cover art thumbnail) using `mutagen`
- [x] 5.4 On download failure, log to `~/.config/auto-dj/errors.log` and update state DB to `failed`
- [x] 5.5 Apply configurable delay between downloads (default 2s)

## 6. DJay Integration

- [x] 6.1 Implement output directory creation: `~/Music/Auto DJ/<playlist-label>/` (or custom root from config)
- [x] 6.2 Print one-time setup message on first run when output directory does not yet exist, instructing user to add folder to DJay Pro

## 7. CLI Commands

- [x] 7.1 Implement `auto-dj sync` command with `--batch-size` and `--delay` flags that runs full enumerate + download cycle
- [x] 7.2 Implement `auto-dj status` command that prints per-playlist track counts by status (total / downloaded / pending / failed)
- [x] 7.3 Implement `auto-dj install-schedule` command with `--hour` flag that writes and loads a launchd plist at `~/Library/LaunchAgents/com.autodj.sync.plist`
- [x] 7.4 Implement `auto-dj uninstall-schedule` command that unloads and removes the launchd plist

## 8. Testing

- [x] 8.1 Write unit tests for filename sanitizer edge cases (special chars, long titles, duplicate video IDs)
- [x] 8.2 Write unit tests for StateDB (insert, status transitions, pending query)
- [x] 8.3 Write unit tests for config loader (missing file, invalid TOML, missing required fields)
- [x] 8.4 Write integration test for `auto-dj sync` against a public YouTube playlist (or a mocked yt-dlp subprocess)

## 9. Documentation

- [x] 9.1 Write `README.md` covering installation, `auto-dj init` setup, DJay Pro folder configuration, and `install-schedule` usage
