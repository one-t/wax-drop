## MODIFIED Requirements

### Requirement: Metadata embedding
The system SHALL embed the following ID3 tags into each downloaded MP3: title, artist, album (playlist label from config), and cover art (YouTube video thumbnail). When the video title has the form `<artist> - <title>` (separator ` - `, ` – ` or ` — `, both sides non-empty), the artist tag SHALL be the part before the first separator and the title tag the part after it; otherwise the title tag SHALL be the full video title and the artist tag the YouTube channel name. If `bpm-tag` is on PATH, the system SHALL additionally write a BPM tag; otherwise BPM tagging SHALL be skipped silently. When playlist data has no thumbnail URL, the system SHALL use `https://i.ytimg.com/vi/<video_id>/hqdefault.jpg`. Embedded cover art SHALL be tagged with the image's actual MIME type.

#### Scenario: Title in Artist - Title form
- **WHEN** a video titled `Daft Punk - One More Time` is downloaded from channel `Some Uploader`
- **THEN** the artist tag is `Daft Punk` and the title tag is `One More Time`

#### Scenario: Title without separator
- **WHEN** a video titled `Summer Mix 2024` is downloaded from channel `DJ Channel`
- **THEN** the artist tag is `DJ Channel` and the title tag is `Summer Mix 2024`

#### Scenario: Thumbnail available
- **WHEN** the YouTube video has a thumbnail
- **THEN** the thumbnail is embedded as the cover art in the MP3 file

#### Scenario: Playlist entry without thumbnail field
- **WHEN** a flat playlist entry has no `thumbnail` key
- **THEN** the video's `hqdefault.jpg` thumbnail is embedded as cover art

#### Scenario: Thumbnail unavailable
- **WHEN** no thumbnail can be fetched for a video
- **THEN** the MP3 is saved without cover art and no error is raised

## ADDED Requirements

### Requirement: Cover art backfill
The system SHALL provide `auto-dj fix-art` that, for every configured playlist folder, embeds the video's `hqdefault.jpg` thumbnail into each `<video_id>_*.mp3` file that has no cover art, leaving files that already have art unchanged, and reports how many files were updated and how many failed.

#### Scenario: File missing cover art
- **WHEN** `auto-dj fix-art` runs and an MP3 has no cover art
- **THEN** the thumbnail is embedded and the file is counted as updated

#### Scenario: File already has cover art
- **WHEN** an MP3 already has cover art
- **THEN** it is not modified and no thumbnail is fetched
