## MODIFIED Requirements

### Requirement: Download state persistence
The system SHALL maintain a SQLite database at `~/.config/auto-dj/state.db` that records every known video with its video ID, playlist ID, title, status (`pending`/`downloaded`/`failed`/`orphaned`), and timestamp.

#### Scenario: New video detected in playlist
- **WHEN** a video ID is found in a playlist that is not in the state database
- **THEN** the system inserts a record with status `pending`

#### Scenario: Already-downloaded video encountered
- **WHEN** a video ID already has status `downloaded` in the state database
- **THEN** the system skips downloading it and moves to the next video

#### Scenario: Previously failed video encountered
- **WHEN** a video ID has status `failed` in the state database
- **THEN** the system does not retry it automatically; it is retried after `auto-dj retry` resets it to `pending`

## ADDED Requirements

### Requirement: Orphaned track tracking
After successfully enumerating a playlist, the system SHALL mark every known video for that playlist that is no longer in the playlist as `orphaned`, without deleting its file. A video that reappears in the playlist SHALL be restored to `downloaded` if it was previously downloaded, otherwise to `pending`. Orphan detection SHALL use the full enumerated playlist, not the `max_tracks` window.

#### Scenario: Video removed from playlist
- **WHEN** a downloaded video is no longer returned by playlist enumeration
- **THEN** its status becomes `orphaned` and its MP3 remains on disk

#### Scenario: Video re-added to playlist
- **WHEN** an `orphaned` video that had been downloaded appears in the playlist again
- **THEN** its status returns to `downloaded` and it is not re-downloaded

#### Scenario: Enumeration fails
- **WHEN** enumeration of a playlist fails
- **THEN** no videos of that playlist are marked `orphaned`

### Requirement: Retry failed downloads
The system SHALL provide `auto-dj retry [--playlist LABEL]` that resets `failed` videos to `pending`, for all playlists or for playlists whose label starts with LABEL (case-insensitive).

#### Scenario: Retry one playlist
- **WHEN** `auto-dj retry --playlist house` is run
- **THEN** failed videos of playlists whose label starts with `house` become `pending`

#### Scenario: Unknown playlist label
- **WHEN** no configured playlist label matches
- **THEN** the command lists known labels and exits non-zero

### Requirement: Per-playlist track limit
A `[[playlist]]` entry MAY set `max_tracks = N`; when N > 0 only the last N videos of the playlist SHALL be tracked for download.

#### Scenario: max_tracks set
- **WHEN** a playlist has 50 videos and `max_tracks = 10`
- **THEN** only the last 10 videos are inserted as pending

### Requirement: Ad-hoc playlist URLs
`auto-dj sync` SHALL accept playlist URLs as positional arguments; when given, only those playlists are synced, labelled by their `list` query parameter, and a config file is not required.

#### Scenario: Sync without config
- **WHEN** `auto-dj sync https://www.youtube.com/playlist?list=PL123` is run with no config file
- **THEN** the playlist is synced into `<output_dir>/PL123/` using default settings

### Requirement: Prune orphaned files
The system SHALL provide `auto-dj prune [--yes]` that enumerates each configured playlist and deletes MP3 files in its folder whose video ID (the first 11 characters of the filename) is not in the live playlist, asking for confirmation per file unless `--yes` is given.

#### Scenario: Orphan file pruned
- **WHEN** `auto-dj prune --yes` runs and a file's video ID is no longer in the playlist
- **THEN** the file is deleted

#### Scenario: Video ID containing underscore
- **WHEN** a live video's ID contains `_` (e.g. `ab_cdEFgh12`)
- **THEN** its file is recognized as live and is not deleted
