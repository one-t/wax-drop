# sync-scheduler Specification

## Purpose
Expose the sync pipeline as CLI commands (sync, status, logs) and run it on a daily launchd schedule.
## Requirements
### Requirement: Manual sync command
The system SHALL provide a CLI command `auto-dj sync` that runs a full sync cycle: enumerate all configured playlists, identify new videos, and download them. It SHALL support `--limit N` to cap downloads per run and `--dry-run` to list what would be downloaded without downloading. When tracks are downloaded, the system SHALL post a macOS notification summarizing the count.

#### Scenario: Sync with new tracks available
- **WHEN** `auto-dj sync` is run and there are pending videos in the state database
- **THEN** all pending videos are downloaded and the state database is updated

#### Scenario: Sync with no new tracks
- **WHEN** `auto-dj sync` is run and all known videos are already downloaded
- **THEN** the command exits successfully with a message indicating the library is up to date

#### Scenario: Sync limited by limit flag
- **WHEN** `--limit N` is passed to `auto-dj sync`
- **THEN** at most N tracks are downloaded in that run, with remaining tracks deferred to the next run

#### Scenario: Dry run
- **WHEN** `--dry-run` is passed to `auto-dj sync`
- **THEN** pending tracks are listed and nothing is downloaded or marked downloaded

### Requirement: Scheduled sync via launchd
The system SHALL provide `auto-dj schedule install [--hour H]` that installs and loads a `launchd` plist at `~/Library/LaunchAgents/com.autodj.sync.plist` running `auto-dj sync` daily at H:00 (default 3:00 AM), `auto-dj schedule remove` that unloads and removes it, and `auto-dj schedule status` that reports whether it is installed and loaded and at what time.

#### Scenario: Install schedule with default interval
- **WHEN** `auto-dj schedule install` is run without arguments
- **THEN** a launchd plist is written and loaded, scheduling daily sync at 3:00 AM

#### Scenario: Install schedule with custom hour
- **WHEN** `auto-dj schedule install --hour 6` is run
- **THEN** the launchd plist is configured to run at 6:00 AM daily

#### Scenario: Invalid hour
- **WHEN** `auto-dj schedule install --hour 24` is run
- **THEN** the command exits non-zero with an error

#### Scenario: Uninstall schedule
- **WHEN** `auto-dj schedule remove` is run
- **THEN** the launchd plist is unloaded and removed from `~/Library/LaunchAgents/`

#### Scenario: Schedule status
- **WHEN** `auto-dj schedule status` is run with a loaded schedule
- **THEN** the command prints that the schedule is active and its daily run time

### Requirement: Sync status reporting
The system SHALL provide an `auto-dj status` command that prints, per configured playlist, total known tracks and counts of downloaded, pending, failed and orphaned tracks.

#### Scenario: Status output
- **WHEN** `auto-dj status` is run
- **THEN** the command prints a table showing each playlist with its track counts by status, including an Orphaned column

### Requirement: Log viewing
The system SHALL provide `auto-dj logs [-n N] [--follow]` that prints the last N lines (default 50) of `sync.log` and `errors.log`, or streams `sync.log` when `--follow` is given.

#### Scenario: Show logs
- **WHEN** `auto-dj logs` is run
- **THEN** the last 50 lines of each existing log are printed, and missing logs are reported as having no entries

