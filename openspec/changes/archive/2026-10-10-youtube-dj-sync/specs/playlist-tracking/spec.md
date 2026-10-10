## ADDED Requirements

### Requirement: Playlist configuration
The system SHALL read a list of YouTube playlist URLs from a configuration file at `~/.config/auto-dj/config.toml`. Each entry SHALL include at minimum a playlist URL and optionally a human-readable label.

#### Scenario: Valid playlist URL loaded
- **WHEN** the config file contains a valid YouTube playlist URL
- **THEN** the system enumerates all video IDs and titles in that playlist without requiring a YouTube API key

#### Scenario: Invalid or unreachable URL
- **WHEN** a configured playlist URL is malformed or the playlist is unavailable
- **THEN** the system logs an error for that playlist and continues processing the remaining playlists

#### Scenario: Config file missing
- **WHEN** no config file exists at the expected path
- **THEN** the system prints a setup message instructing the user to run `auto-dj init` and exits with a non-zero code

### Requirement: Download state persistence
The system SHALL maintain a SQLite database at `~/.config/auto-dj/state.db` that records every known video with its video ID, playlist ID, title, status (pending/downloaded/failed), and timestamp.

#### Scenario: New video detected in playlist
- **WHEN** a video ID is found in a playlist that is not in the state database
- **THEN** the system inserts a record with status `pending`

#### Scenario: Already-downloaded video encountered
- **WHEN** a video ID already has status `downloaded` in the state database
- **THEN** the system skips downloading it and moves to the next video

#### Scenario: Previously failed video encountered
- **WHEN** a video ID has status `failed` in the state database
- **THEN** the system retries the download on the next sync run

### Requirement: Playlist enumeration via yt-dlp
The system SHALL use `yt-dlp --flat-playlist` to enumerate playlist contents without downloading audio, extracting video IDs and titles only.

#### Scenario: Playlist with 100+ videos
- **WHEN** a playlist contains more than 100 videos
- **THEN** the system enumerates all videos across all pages without truncation

#### Scenario: yt-dlp not installed
- **WHEN** `yt-dlp` is not found on PATH
- **THEN** the system exits with a clear error message instructing the user to install yt-dlp
