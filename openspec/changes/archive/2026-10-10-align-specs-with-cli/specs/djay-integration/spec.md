## ADDED Requirements

### Requirement: Playlist label rename handling
The system SHALL remember the label last used for each playlist URL. When the configured label changes, the system SHALL rename the existing playlist folder to the new label (if the new folder does not already exist) and rewrite the album tag of already-downloaded tracks to the new label.

#### Scenario: Label changed in config
- **WHEN** a playlist previously synced as `House` is relabelled `Deep House` and `auto-dj sync` runs
- **THEN** the folder `House/` is renamed to `Deep House/` and downloaded tracks in it have album tag `Deep House`
