## MODIFIED Requirements

### Requirement: Prune orphaned files
The system SHALL provide `auto-dj prune [--yes]` that enumerates each configured playlist and deletes MP3 files in its folder whose video ID (the first 11 characters of the filename) is not in the live playlist, asking for confirmation per file unless `--yes` is given. For each deleted file the system SHALL remove that video's state record for the playlist, so the video is downloaded again if it is later re-added.

#### Scenario: Orphan file pruned
- **WHEN** `auto-dj prune --yes` runs and a file's video ID is no longer in the playlist
- **THEN** the file is deleted and its state record is removed

#### Scenario: Pruned video re-added
- **WHEN** a pruned video is added back to its playlist and `auto-dj sync` runs
- **THEN** the video is downloaded again

#### Scenario: Video ID containing underscore
- **WHEN** a live video's ID contains `_` (e.g. `ab_cdEFgh12`)
- **THEN** its file is recognized as live and is not deleted
