## MODIFIED Requirements

### Requirement: Metadata embedding
The system SHALL embed the following ID3 tags into each downloaded MP3: title, artist, album (playlist label from config), and cover art (YouTube video thumbnail). When the video title has the form `<artist> - <title>` (separator ` - `, ` – ` or ` — `, both sides non-empty), the artist tag SHALL be the part before the first separator and the title tag the part after it; otherwise the title tag SHALL be the full video title and the artist tag the YouTube channel name. If `bpm-tag` is on PATH, the system SHALL additionally write a BPM tag; otherwise BPM tagging SHALL be skipped silently.

#### Scenario: Title in Artist - Title form
- **WHEN** a video titled `Daft Punk - One More Time` is downloaded from channel `Some Uploader`
- **THEN** the artist tag is `Daft Punk` and the title tag is `One More Time`

#### Scenario: Title without separator
- **WHEN** a video titled `Summer Mix 2024` is downloaded from channel `DJ Channel`
- **THEN** the artist tag is `DJ Channel` and the title tag is `Summer Mix 2024`

#### Scenario: Thumbnail available
- **WHEN** the YouTube video has a thumbnail
- **THEN** the thumbnail is embedded as the cover art in the MP3 file

#### Scenario: Thumbnail unavailable
- **WHEN** no thumbnail can be fetched for a video
- **THEN** the MP3 is saved without cover art and no error is raised

### Requirement: Download rate limiting
The system SHALL download tracks using a pool of parallel workers (default 3, overridable with `--workers N`) and SHALL wait a configurable delay between starting successive downloads. The default delay SHALL be 2 seconds, configurable via `download_delay_seconds` in `config.toml` and overridable with a `--delay` CLI flag.

#### Scenario: Default delay applied
- **WHEN** no delay is configured and multiple tracks are downloaded in one run
- **THEN** the system waits at least 2 seconds between starting each download

#### Scenario: Delay overridden via CLI
- **WHEN** `--delay 0` is passed on the command line
- **THEN** the system starts downloads without pausing between them

#### Scenario: Worker count overridden
- **WHEN** `--workers 1` is passed on the command line
- **THEN** downloads run one at a time
