## ADDED Requirements

### Requirement: Tool lookup order
The engine SHALL look for yt-dlp, ffmpeg and ffprobe first in the folder named by `AUTO_DJ_TOOLS_DIR` (set by the desktop app to its managed tools folder), then on `PATH`, and SHALL pass the ffmpeg location to yt-dlp explicitly. The missing-tool error SHALL name the folders searched.

#### Scenario: App-managed tools
- **GIVEN** `AUTO_DJ_TOOLS_DIR` contains yt-dlp and ffmpeg and neither is on `PATH`
- **WHEN** a track is downloaded
- **THEN** the download succeeds using the tools from that folder

### Requirement: No partial files after a failed download
When a download fails or is cancelled, the engine SHALL delete that video's temporary files (`<video_id>.*` other than a final `<video_id>_<title>.mp3`) from the playlist folder. At the start of a sync the engine SHALL also delete temporary files left by an earlier interrupted run.

#### Scenario: yt-dlp fails mid-download
- **WHEN** yt-dlp exits non-zero after writing `<video_id>.webm.part`
- **THEN** that file is deleted and the track is `failed`
