## MODIFIED Requirements

### Requirement: Manual sync command
The system SHALL provide a CLI command `auto-dj sync` that runs a full sync cycle: enumerate all configured playlists, identify new videos, and download them. It SHALL support `--limit N` to cap downloads per run and `--dry-run` to list what would be downloaded without downloading. When tracks are downloaded, the system SHALL post a macOS notification summarizing the count. The final summary SHALL include the number of failed downloads when any failed.

#### Scenario: Sync with new tracks available
- **WHEN** `auto-dj sync` is run and there are pending videos in the state database
- **THEN** all pending videos are downloaded and the state database is updated

#### Scenario: Sync with no new tracks
- **WHEN** `auto-dj sync` is run and all known videos are already downloaded
- **THEN** the command exits successfully with a message indicating the library is up to date

#### Scenario: All downloads fail
- **WHEN** `auto-dj sync` attempts downloads and every one fails
- **THEN** the summary reports how many failed and does not say the library is up to date

#### Scenario: Sync limited by limit flag
- **WHEN** `--limit N` is passed to `auto-dj sync`
- **THEN** at most N tracks are downloaded in that run, with remaining tracks deferred to the next run

#### Scenario: Dry run
- **WHEN** `--dry-run` is passed to `auto-dj sync`
- **THEN** pending tracks are listed and nothing is downloaded or marked downloaded
