## RENAMED Requirements

- FROM: `### Requirement: Scheduled sync via launchd`
- TO: `### Requirement: Scheduled sync`

## MODIFIED Requirements

### Requirement: Scheduled sync
The system SHALL provide `auto-dj schedule install [--hour H]`, `auto-dj schedule remove` and `auto-dj schedule status` to manage a daily `auto-dj sync` run at H:00 (default 3:00 AM), with output appended to `~/.config/auto-dj/sync.log`. On macOS the schedule SHALL be a `launchd` plist at `~/Library/LaunchAgents/com.autodj.sync.plist` whose environment includes the `PATH` of the shell that installed it. On Windows the schedule SHALL be a Task Scheduler task named `auto-dj-sync` that runs a wrapper script `~/.config/auto-dj/sync.cmd`.

#### Scenario: Install schedule with default interval
- **WHEN** `auto-dj schedule install` is run without arguments
- **THEN** a daily sync is scheduled at 3:00 AM

#### Scenario: Install schedule with custom hour
- **WHEN** `auto-dj schedule install --hour 6` is run
- **THEN** the schedule runs at 6:00 AM daily

#### Scenario: Invalid hour
- **WHEN** `auto-dj schedule install --hour 24` is run
- **THEN** the command exits non-zero with an error

#### Scenario: Scheduled run finds tools installed outside system paths
- **WHEN** yt-dlp and ffmpeg are installed in `/opt/homebrew/bin` and the schedule was installed from a shell where they are on `PATH`
- **THEN** the scheduled launchd run finds them

#### Scenario: Install schedule on Windows
- **WHEN** `auto-dj schedule install --hour 6` is run on Windows
- **THEN** `sync.cmd` is written and a daily Task Scheduler task `auto-dj-sync` starting at 06:00 runs it

#### Scenario: Uninstall schedule
- **WHEN** `auto-dj schedule remove` is run
- **THEN** the launchd plist (macOS) or Task Scheduler task and wrapper script (Windows) are removed

#### Scenario: Schedule status
- **WHEN** `auto-dj schedule status` is run with an active schedule
- **THEN** the command prints that the schedule is active and its daily run time

## ADDED Requirements

### Requirement: Cross-platform runtime
The system SHALL run on macOS and Windows. Desktop notifications SHALL only be sent on macOS and SHALL be skipped elsewhere without error. Log files SHALL be read and written as UTF-8. The missing-dependency error SHALL suggest `brew install yt-dlp ffmpeg` on macOS and `winget install yt-dlp.yt-dlp Gyan.FFmpeg` on Windows. Moving a downloaded file to its final name SHALL overwrite an existing file of that name.

#### Scenario: Sync completes on Windows
- **WHEN** `auto-dj sync` downloads tracks on Windows
- **THEN** it finishes without attempting a macOS notification

#### Scenario: Error message with non-ASCII characters
- **WHEN** a download error message contains characters outside the system code page
- **THEN** it is written to `errors.log` as UTF-8 without raising
