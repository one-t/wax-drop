## ADDED Requirements

### Requirement: Dry run writes nothing
`auto-dj sync --dry-run` SHALL NOT create folders, rename folders, retag files, or write to the state database; it SHALL only enumerate playlists and report what would be downloaded.

#### Scenario: Dry run on a new playlist
- **GIVEN** a configured playlist that has never been synced
- **WHEN** `auto-dj sync --dry-run` runs
- **THEN** its videos are listed as would-download, no folder is created and the state database has no rows for it

### Requirement: One job at a time
`sync`, `prune`, `fix-art` and `redownload` SHALL hold an exclusive lock in the settings folder while they run. A second such command SHALL exit immediately with exit code 3 and a message saying another job is running. A lock left by a process that no longer exists SHALL be taken over.

#### Scenario: App sync while CLI sync runs
- **GIVEN** `auto-dj sync` is running
- **WHEN** another `auto-dj sync` starts
- **THEN** it exits with code 3 without changing anything

#### Scenario: Stale lock
- **GIVEN** a previous sync was killed and left its lock behind
- **WHEN** `auto-dj sync` starts
- **THEN** it takes the lock and runs
