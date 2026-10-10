## MODIFIED Requirements

### Requirement: Output directory structure
The system SHALL write downloaded MP3 files to `~/Music/Auto DJ/<playlist-label>/` where `playlist-label` is the label configured in `config.toml` for each playlist, with characters invalid in Windows or macOS folder names (`/ \ : * ? " < > |`) replaced by `-`. The directory SHALL be created automatically if it does not exist.

#### Scenario: First sync for a playlist
- **WHEN** a playlist is synced for the first time
- **THEN** the directory `~/Music/Auto DJ/<playlist-label>/` is created and the downloaded files are written into it

#### Scenario: Custom output root configured
- **WHEN** `output_dir` is set in `config.toml`
- **THEN** the system uses that path as the root instead of `~/Music/Auto DJ/`

#### Scenario: Label with characters invalid on Windows
- **WHEN** a playlist label is `Mix: 2024?`
- **THEN** its folder is named `Mix- 2024-`

### Requirement: DJay Pro discovery guidance
The system SHALL print a one-time setup message on first run instructing the user to add the output folder as a music source in DJay Pro settings.

#### Scenario: First run setup message
- **WHEN** the user runs `auto-dj sync` and the output directory does not yet exist
- **THEN** the system prints setup instructions for adding the folder to DJay Pro after creating the directory

#### Scenario: Later runs
- **WHEN** the user runs `auto-dj sync` and the output directory already exists
- **THEN** the setup instructions are not printed
