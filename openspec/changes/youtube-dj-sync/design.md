## Context

New standalone macOS application with no existing codebase. The user has YouTube playlists containing tracks they want available in DJay Pro. DJay Pro discovers music through a configured folder on disk. The gap is that downloading tracks manually is tedious and the library drifts from the playlists.

Key constraints:
- macOS only (DJay Pro is macOS/iOS)
- Must not require a YouTube API key (avoids quota limits and setup friction)
- Audio files must be in a format DJay Pro accepts (MP3 or AIFF)
- Metadata (title, artist, BPM hint, art) must be embedded so DJay Pro shows useful labels

## Goals / Non-Goals

**Goals:**
- Enumerate all videos in configured YouTube playlists using `yt-dlp` (no API key)
- Download new tracks as MP3 with embedded metadata and cover art
- Write files to `~/Music/Auto DJ/<playlist-name>/` for DJay Pro discovery
- Track download state in a local SQLite database to skip already-downloaded tracks
- Provide a CLI command for manual sync and a `launchd` plist for scheduled runs

**Non-Goals:**
- Real-time or streaming playback
- Windows or Linux support
- Removing tracks deleted from playlists (additive-only sync)
- Managing DJay Pro's database or cue points directly
- Handling age-restricted or DRM-protected videos

## Decisions

### D1: yt-dlp over YouTube Data API v3
`yt-dlp` can enumerate playlists and download audio without an API key. The official API has a 10,000-unit-per-day quota which is easily exhausted on large playlists. yt-dlp handles authentication edge cases (private playlists via browser cookie export) better than OAuth flows for a local tool.

*Alternative considered*: YouTube Data API v3 — rejected due to quota limits and required credential setup.

### D2: Python CLI with Click
Python has the best ecosystem for this use case (`yt-dlp` is Python, `mutagen` for tag writing, `sqlite3` stdlib for state). Click provides a clean CLI with minimal boilerplate.

*Alternative considered*: Shell script — rejected because SQLite state management and metadata embedding are painful in bash.

### D3: MP3 as default output format
DJay Pro supports MP3, AIFF, WAV, M4A, and FLAC. MP3 320kbps balances file size and quality. AIFF is lossless but 6-10× larger — not worthwhile for downloaded YouTube audio that is already lossy.

*Alternative considered*: AIFF — rejected; YouTube audio is 128–160kbps AAC, so lossless re-encoding is wasteful.

### D4: SQLite for download state
A single `~/.config/auto-dj/state.db` file tracks playlist video IDs and their download status (pending, downloaded, failed). SQLite is zero-infrastructure and survives process restarts cleanly.

*Alternative considered*: JSON file — rejected; concurrent writes and query patterns (find undownloaded tracks) are cleaner in SQL.

### D5: launchd for scheduling (with cron fallback)
`launchd` is the macOS-native daemon system, survives reboots, and handles wake-from-sleep correctly. A plist installer command (`auto-dj install-schedule`) writes the plist to `~/Library/LaunchAgents/`.

*Alternative considered*: cron — available as a fallback but doesn't handle sleep/wake correctly on macOS.

### D6: Output directory `~/Music/Auto DJ/<playlist-name>/`
DJay Pro can be pointed at any folder. Using `~/Music/` keeps it alongside the rest of the user's music library. Subdirectories per playlist make it easy to create DJay Pro playlists mapped to the folders.

## Risks / Trade-offs

- **yt-dlp breaks on YouTube changes** → yt-dlp is actively maintained; pin to a recent version and provide an `auto-dj update-deps` command to upgrade it. Most breakage is short-lived.
- **Rate limiting / IP blocks from bulk downloads** → Add a configurable delay between downloads (default 2s). Provide `--rate-limit` flag. Large initial syncs should be run with `--batch-size` to spread over multiple runs.
- **Private/members-only videos fail silently** → Log failures with video ID and title to `~/.config/auto-dj/errors.log`; do not abort the whole sync.
- **Duplicate filenames across playlists** → Use `<video_id>_<sanitized_title>.mp3` as the filename to guarantee uniqueness without collision.
- **DJay Pro doesn't re-scan automatically** → Document that the user should configure DJay Pro to watch `~/Music/Auto DJ/`. New files appear after DJay Pro's next library scan (triggered on app open or manual refresh).

## Open Questions

- Should the tool support cookie-based auth for private playlists? (Low priority for v1 — document as manual yt-dlp workaround)
- Should BPM analysis be run via `librosa` or `bpm-tools` after download? (Deferred — DJay Pro has its own BPM detection)
