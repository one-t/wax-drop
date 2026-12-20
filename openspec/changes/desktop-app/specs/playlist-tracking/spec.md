## ADDED Requirements

### Requirement: Settings and state location
The config file, state database and logs SHALL live in one folder: `~/Library/Application Support/auto-dj` on macOS, `%LOCALAPPDATA%\auto-dj` on Windows, `~/.config/auto-dj` elsewhere. The environment variable `AUTO_DJ_HOME` SHALL override it. Where other requirements name `~/.config/auto-dj/<file>`, the file is in this folder.

#### Scenario: Windows paths
- **WHEN** the engine runs on Windows without `AUTO_DJ_HOME`
- **THEN** it reads `config.toml` and `state.db` from `%LOCALAPPDATA%\auto-dj`

#### Scenario: Override
- **WHEN** `AUTO_DJ_HOME` is set to a folder
- **THEN** config, state and logs are read and written there

### Requirement: Migrate the old settings folder
On macOS and Windows, when the settings folder has no `config.toml` and `~/.config/auto-dj` has one, the engine SHALL move `config.toml`, `state.db` and the logs into the settings folder before doing anything else, and leave a `MOVED.txt` in the old folder naming the new location. MP3 files SHALL NOT be moved.

#### Scenario: Existing Mac library
- **GIVEN** `~/.config/auto-dj/config.toml` and `state.db` exist and `~/Library/Application Support/auto-dj` does not
- **WHEN** any engine command runs
- **THEN** both files are in `~/Library/Application Support/auto-dj`, `~/.config/auto-dj/MOVED.txt` exists, and `status` shows the same counts as before

### Requirement: Ad-hoc syncs keep configured labels
When `auto-dj sync URL` is given a URL that is also configured, the sync SHALL use the configured label. An ad-hoc sync SHALL NOT rename any folder or rewrite any album tag of a configured playlist.

#### Scenario: Configured playlist synced by URL
- **GIVEN** a playlist configured with label `House Music`
- **WHEN** `auto-dj sync <its url>` runs
- **THEN** tracks go to `House Music/` and the folder is not renamed

### Requirement: Last error per track
The state database SHALL keep the error message of each track's most recent failed download, and clear it when the track downloads successfully. Existing databases SHALL be upgraded in place without losing data.

#### Scenario: Failure then success
- **WHEN** a track fails with `HTTP Error 403` and later downloads
- **THEN** its last error was `HTTP Error 403` while failed and is empty after the download

### Requirement: Re-download a track
`auto-dj redownload VIDEO_ID [--playlist URL]` SHALL download the track again right away, as one job that holds the run lock like a sync. The existing file SHALL be replaced only when the new download succeeds.

#### Scenario: Re-download fails
- **WHEN** a re-download of a downloaded track fails
- **THEN** the previous MP3 is still on disk, the track stays `downloaded` and its last error is recorded

### Requirement: Prune selected tracks
`auto-dj prune --ids ID[,ID...]` SHALL delete only the files of the given orphaned tracks and forget them in the state database; IDs that are not orphaned SHALL be skipped and reported. `auto-dj prune --list --json` SHALL list orphaned tracks without deleting anything.

#### Scenario: Prune a live track by mistake
- **WHEN** `auto-dj prune --ids` includes a track that is still in its playlist
- **THEN** that track's file is kept and the command reports it as skipped
