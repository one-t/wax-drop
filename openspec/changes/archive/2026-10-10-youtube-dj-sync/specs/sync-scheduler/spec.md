## ADDED Requirements

### Requirement: Manual sync command
The system SHALL provide a CLI command `auto-dj sync` that runs a full sync cycle: enumerate all configured playlists, identify new videos, and download them.

#### Scenario: Sync with new tracks available
- **WHEN** `auto-dj sync` is run and there are pending videos in the state database
- **THEN** all pending videos are downloaded in order and the state database is updated

#### Scenario: Sync with no new tracks
- **WHEN** `auto-dj sync` is run and all known videos are already downloaded
- **THEN** the command exits successfully with a message indicating the library is up to date

#### Scenario: Sync limited by batch size
- **WHEN** `--batch-size N` is passed to `auto-dj sync`
- **THEN** at most N tracks are downloaded in that run, with remaining tracks deferred to the next run

### Requirement: Scheduled sync via launchd
The system SHALL provide an `auto-dj install-schedule` command that installs a `launchd` plist at `~/Library/LaunchAgents/com.autodj.sync.plist` configured to run `auto-dj sync` on a user-specified interval (default: daily at 3:00 AM).

#### Scenario: Install schedule with default interval
- **WHEN** `auto-dj install-schedule` is run without arguments
- **THEN** a launchd plist is written and loaded, scheduling daily sync at 3:00 AM

#### Scenario: Install schedule with custom hour
- **WHEN** `auto-dj install-schedule --hour 6` is run
- **THEN** the launchd plist is configured to run at 6:00 AM daily

#### Scenario: Uninstall schedule
- **WHEN** `auto-dj uninstall-schedule` is run
- **THEN** the launchd plist is unloaded and removed from `~/Library/LaunchAgents/`

### Requirement: Sync status reporting
The system SHALL provide an `auto-dj status` command that prints a summary of the current state: total known tracks, downloaded count, pending count, and failed count per playlist.

#### Scenario: Status output
- **WHEN** `auto-dj status` is run
- **THEN** the command prints a table showing each playlist with its track counts by status
