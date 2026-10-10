## ADDED Requirements

### Requirement: Audio extraction and conversion
The system SHALL download audio from YouTube videos using `yt-dlp` and convert to MP3 at 320kbps using `ffmpeg`. The output file SHALL be named `<video_id>_<sanitized_title>.mp3` where `sanitized_title` has all characters outside `[A-Za-z0-9 _-]` replaced with underscores, truncated to 100 characters.

#### Scenario: Successful download
- **WHEN** a pending video is downloaded
- **THEN** an MP3 file appears in the configured output directory for that playlist and the state database record is updated to `downloaded`

#### Scenario: ffmpeg not installed
- **WHEN** `ffmpeg` is not found on PATH
- **THEN** the system exits with a clear error message instructing the user to install ffmpeg

#### Scenario: Download fails (network error, unavailable video)
- **WHEN** yt-dlp exits with a non-zero status for a video
- **THEN** the state database record is updated to `failed`, an error is appended to `~/.config/auto-dj/errors.log`, and the sync continues with the next video

### Requirement: Metadata embedding
The system SHALL embed the following ID3 tags into each downloaded MP3: title (from YouTube video title), artist (from YouTube channel name), album (playlist label from config), and cover art (YouTube video thumbnail).

#### Scenario: Thumbnail available
- **WHEN** the YouTube video has a thumbnail
- **THEN** the thumbnail is embedded as the cover art in the MP3 file

#### Scenario: Thumbnail unavailable
- **WHEN** no thumbnail can be fetched for a video
- **THEN** the MP3 is saved without cover art and no error is raised

### Requirement: Download rate limiting
The system SHALL pause for a configurable delay between successive downloads. The default delay SHALL be 2 seconds. The delay SHALL be configurable via `download_delay_seconds` in `config.toml` and overridable with a `--delay` CLI flag.

#### Scenario: Default delay applied
- **WHEN** no delay is configured and multiple tracks are downloaded in one run
- **THEN** the system waits at least 2 seconds between each download

#### Scenario: Delay overridden via CLI
- **WHEN** `--delay 0` is passed on the command line
- **THEN** the system downloads tracks without pausing between them
