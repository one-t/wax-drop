## MODIFIED Requirements

### Requirement: Audio extraction and conversion
The system SHALL download audio from YouTube videos using `yt-dlp` and convert to MP3 at 320kbps using `ffmpeg`. The output file SHALL be named `<video_id>_<sanitized_title>.mp3` where `sanitized_title` has all characters outside `[A-Za-z0-9 _-]` replaced with underscores, truncated to 100 characters. When yt-dlp fails with `HTTP Error 403`, the system SHALL retry the download up to 2 more times, waiting 5 seconds before the first retry and 15 seconds before the second. Other failures SHALL NOT be retried.

#### Scenario: Successful download
- **WHEN** a pending video is downloaded
- **THEN** an MP3 file appears in the configured output directory for that playlist and the state database record is updated to `downloaded`

#### Scenario: ffmpeg not installed
- **WHEN** `ffmpeg` is not found on PATH
- **THEN** the system exits with a clear error message instructing the user to install ffmpeg

#### Scenario: Transient 403
- **WHEN** yt-dlp fails with `HTTP Error 403` and the next attempt succeeds
- **THEN** the track is downloaded and marked `downloaded`

#### Scenario: Persistent 403
- **WHEN** yt-dlp fails with `HTTP Error 403` on all 3 attempts
- **THEN** the track is marked `failed` and the last error is logged

#### Scenario: Download fails (network error, unavailable video)
- **WHEN** yt-dlp exits with a non-zero status for a video for a reason other than HTTP 403
- **THEN** the download is not retried, the state database record is updated to `failed`, an error is appended to `~/.config/auto-dj/errors.log`, and the sync continues with the next video
