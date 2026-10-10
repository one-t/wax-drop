# djay-integration Specification

## Purpose
Lay out and name output files so DJay Pro can discover them from a watched folder, and keep that layout consistent when playlist labels change.
## Requirements
### Requirement: Output directory structure
The system SHALL write downloaded MP3 files to `~/Music/Auto DJ/<playlist-label>/` where `playlist-label` is the label configured in `config.toml` for each playlist. The directory SHALL be created automatically if it does not exist.

#### Scenario: First sync for a playlist
- **WHEN** a playlist is synced for the first time
- **THEN** the directory `~/Music/Auto DJ/<playlist-label>/` is created and the downloaded files are written into it

#### Scenario: Custom output root configured
- **WHEN** `output_dir` is set in `config.toml`
- **THEN** the system uses that path as the root instead of `~/Music/Auto DJ/`

### Requirement: File naming uniqueness
Each output MP3 file SHALL use `<video_id>_<sanitized_title>.mp3` as its filename to guarantee uniqueness across playlists and prevent collisions when two videos have the same title.

#### Scenario: Two videos with identical titles
- **WHEN** two different videos in the same playlist have the same title
- **THEN** both files are written to disk with distinct filenames because their video IDs differ

#### Scenario: Title contains special characters
- **WHEN** a video title contains characters outside `[A-Za-z0-9 _-]` (e.g., `/`, `?`, `"`)
- **THEN** those characters are replaced with underscores in the filename, and the file is written successfully

### Requirement: DJay Pro discovery guidance
The system SHALL print a one-time setup message on first run instructing the user to add `~/Music/Auto DJ/` as a music source in DJay Pro settings.

#### Scenario: First run setup message
- **WHEN** the user runs `auto-dj sync` and the output directory does not yet exist
- **THEN** the system prints setup instructions for adding the folder to DJay Pro after creating the directory

### Requirement: Playlist label rename handling
The system SHALL remember the label last used for each playlist URL. When the configured label changes, the system SHALL rename the existing playlist folder to the new label (if the new folder does not already exist) and rewrite the album tag of already-downloaded tracks to the new label.

#### Scenario: Label changed in config
- **WHEN** a playlist previously synced as `House` is relabelled `Deep House` and `auto-dj sync` runs
- **THEN** the folder `House/` is renamed to `Deep House/` and downloaded tracks in it have album tag `Deep House`

