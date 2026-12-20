# Spec Delta

## Purpose

A desktop app for Windows and macOS that lets non-technical users keep YouTube playlists synced into a DJay Pro music folder without a terminal, Python, or separately installed tools.

## ADDED Requirements

### Requirement: Installable on Windows and macOS
The system SHALL ship a Windows x64 installer (`.exe`) and macOS disk images (`.dmg`) for Apple Silicon and Intel. A user SHALL be able to install the app and complete a sync without installing Python, yt-dlp, ffmpeg or any other tool.

#### Scenario: Fresh Windows machine
- **GIVEN** a Windows 11 machine with no Python, yt-dlp or ffmpeg
- **WHEN** the user installs the app, adds a public playlist and clicks Sync
- **THEN** the playlist's tracks are downloaded as tagged MP3s

#### Scenario: Fresh Mac
- **GIVEN** a Mac (Apple Silicon or Intel) with no Homebrew
- **WHEN** the user installs the app from the matching `.dmg`, adds a public playlist and clicks Sync
- **THEN** the playlist's tracks are downloaded as tagged MP3s

### Requirement: Help opening an unsigned app
While builds are unsigned, every release SHALL include a "How to open" guide (one page per platform, with screenshots) for getting past the macOS Gatekeeper and Windows SmartScreen warnings, the download page SHALL show the same steps next to the download buttons, and the app's first-run screen SHALL show a one-line note that the warning is expected, with a link to those steps.

#### Scenario: Guide on the release page
- **WHEN** a user opens a release on the Releases page
- **THEN** the release notes link each platform's installer next to the steps for opening it, and the guide is attached as a file

#### Scenario: First launch
- **WHEN** the app opens for the first time
- **THEN** the first-run screen says in one line that a warning from the Mac or PC is expected, and its link opens the steps in the browser

### Requirement: First-run setup
On first launch the app SHALL guide the user through choosing the music folder (default `~/Music/Wax Drop`; an existing library keeps its folder), adding that folder to DJay Pro (with platform-specific steps), and adding a first playlist. The user SHALL be able to finish setup without opening any file.

#### Scenario: New user
- **WHEN** a user completes first-run setup with one playlist
- **THEN** the music folder exists, the playlist is saved, and the main window offers to sync now

#### Scenario: Existing CLI library found
- **GIVEN** an existing `~/.config/auto-dj` with a config and state database
- **WHEN** the app opens for the first time
- **THEN** it migrates them, skips the music-folder and playlist steps, and shows the existing playlists with their counts

### Requirement: Playlist management
The app SHALL let the user add a playlist by pasting a YouTube playlist URL, set its label and an optional track limit, edit both later, and remove it. Adding SHALL check the URL is a reachable public playlist and suggest the playlist's own title as the label. Removing SHALL stop tracking the playlist and leave its files on disk.

#### Scenario: Add a valid playlist
- **WHEN** the user pastes a public playlist URL
- **THEN** the app shows the playlist's title and video count and saves it with that title as the default label

#### Scenario: Add an invalid URL
- **WHEN** the user pastes a URL that is not a reachable public playlist
- **THEN** the app explains the problem and does not save it

#### Scenario: Remove a playlist
- **WHEN** the user removes a playlist and confirms
- **THEN** it no longer syncs and its folder and MP3s are unchanged

### Requirement: Sync with live progress
The app SHALL start a sync on request and show it live: the playlist being processed, each track as it starts, finishes or fails (with the reason), and tracks remaining. The user SHALL be able to cancel a running sync. The window MAY be closed during a sync without stopping it.

#### Scenario: Watch a sync
- **WHEN** the user clicks Sync with pending tracks
- **THEN** each track appears as downloading, then done or failed, and a summary shows downloaded and failed counts at the end

#### Scenario: Cancel a sync
- **WHEN** the user cancels a running sync
- **THEN** no new downloads start, running ones stop, unfinished tracks stay pending, and no partial files remain

### Requirement: Library status and retry
The app SHALL show, per playlist, total, downloaded, pending, failed and orphaned counts, and list failed tracks with their last error. The user SHALL be able to retry all failed tracks or selected ones.

#### Scenario: Retry failed tracks
- **WHEN** the user selects two failed tracks and clicks Retry
- **THEN** those two become pending and download on the next sync, and other failed tracks stay failed

### Requirement: Track list
The app SHALL list every tracked track of a playlist with title, artist, status and download date, searchable by title or artist. For a downloaded track the user SHALL be able to show the file in Finder/Explorer and re-download it.

#### Scenario: Search
- **WHEN** the user types part of an artist name in a playlist's track list
- **THEN** only tracks whose title or artist contains it (case-insensitive) are shown

#### Scenario: Re-download a track
- **WHEN** the user re-downloads a downloaded track
- **THEN** it is downloaded again right away (one job, like a sync), and its file is replaced only once the new download succeeds

### Requirement: Log viewer
The app SHALL show the sync log and the error log, newest entries last, update them live during a sync, and offer a filter that shows only errors.

#### Scenario: Errors only
- **WHEN** the user turns on the errors-only filter
- **THEN** only error-log entries are shown, each with its time and track

### Requirement: Prune orphaned tracks
The app SHALL list orphaned tracks (removed from their playlist but still on disk) and delete the files of the tracks the user selects, after one confirmation that states how many files will be deleted.

#### Scenario: Prune selected
- **WHEN** the user selects three orphaned tracks, clicks Delete and confirms
- **THEN** exactly those three files are deleted and they no longer appear as orphaned

### Requirement: Fix missing cover art
The app SHALL provide an action that embeds cover art into downloaded MP3s that have none, showing progress and the number of files updated and failed.

#### Scenario: Fix art
- **WHEN** the user runs Fix cover art and 40 files lack art
- **THEN** the app shows progress and reports 40 updated (minus any failures, which are listed in the error log)

### Requirement: Settings
The app SHALL let the user change the music folder, parallel downloads, delay between downloads, the daily sync time, whether daily sync is on, and whether the app starts at login. Changing the music folder SHALL NOT move existing files without asking.

#### Scenario: Change music folder
- **WHEN** the user picks a new music folder that differs from the current one
- **THEN** the app asks whether to move the existing playlist folders there or leave them, and reminds the user to update DJay Pro's music source

### Requirement: Tray and background running
The app SHALL keep running in the macOS menu bar / Windows system tray when its window is closed. The tray menu SHALL offer Open, Sync now and Quit, and SHALL show when a sync is running.

#### Scenario: Close the window
- **WHEN** the user closes the main window
- **THEN** the app keeps running in the tray and the scheduled sync still runs

#### Scenario: Quit during a sync
- **WHEN** the user chooses Quit while a sync runs
- **THEN** the app asks for confirmation, then cancels the sync as in "Cancel a sync" and exits

### Requirement: Daily background sync
When daily sync is on, the app SHALL start a sync at the chosen hour. If the computer was asleep or the app was not running at that time, the app SHALL run the missed sync within 10 minutes of waking or starting. It SHALL NOT start a sync while another job is running.

#### Scenario: Scheduled time
- **WHEN** the chosen hour arrives and the app is running and idle
- **THEN** a sync starts

#### Scenario: Missed while asleep
- **GIVEN** the chosen hour passed while the computer slept
- **WHEN** the computer wakes
- **THEN** the missed sync runs within 10 minutes, once

### Requirement: Launch at login
The app SHALL offer to start at login (hidden, in the tray), on by default after first-run setup, and the user SHALL be able to turn it off in Settings.

#### Scenario: Restart the computer
- **GIVEN** launch at login is on
- **WHEN** the user logs in
- **THEN** the app starts in the tray without opening its window

### Requirement: Completion notifications
On both Windows and macOS the app SHALL post a system notification when a sync it started in the background finishes with new tracks or failures, stating the counts. A sync that downloads nothing and fails nothing SHALL NOT notify.

#### Scenario: Background sync with failures
- **WHEN** a scheduled sync downloads 5 tracks and 2 fail
- **THEN** a notification says 5 added and 2 failed, and clicking it opens the failed list

### Requirement: Managed download tools
The app SHALL download the tools the engine needs (yt-dlp, ffmpeg and anything yt-dlp requires to download from YouTube) into its own folder on first run, verifying each against a known checksum, and SHALL update yt-dlp at most once a day before a sync. Settings SHALL show each tool's version. Without network access the app SHALL use the tools it already has.

#### Scenario: First run
- **WHEN** the app starts for the first time with network access
- **THEN** it downloads and verifies the tools, showing progress, before the first sync

#### Scenario: Checksum mismatch
- **WHEN** a downloaded tool does not match its expected checksum
- **THEN** the app discards it, keeps any previous version, and shows an error

#### Scenario: yt-dlp update fails
- **WHEN** updating yt-dlp fails before a sync
- **THEN** the sync runs with the current yt-dlp and the failure is logged

### Requirement: App updates
The app SHALL check the public Releases page for a newer version at startup and daily, and offer to install it. It SHALL install only updates signed with the project's update key. An update SHALL NOT start while a job runs. Settings SHALL show the app version. Installing a newer version, in-app or with its installer, SHALL keep all settings, playlists, state and managed tools.

#### Scenario: Update available
- **WHEN** a newer signed release is published
- **THEN** the app offers it, and after the user accepts, installs it and restarts into the new version with the same playlists, counts and settings

#### Scenario: Tampered update
- **WHEN** an update's signature does not verify
- **THEN** the app refuses to install it

#### Scenario: Update during a sync
- **WHEN** the user accepts an update while a sync runs
- **THEN** the update waits until the sync finishes

### Requirement: Replace the CLI schedule
On first run, if a schedule installed by `auto-dj schedule install` exists (launchd job or Task Scheduler task), the app SHALL offer to remove it so that syncs do not run twice.

#### Scenario: CLI schedule found
- **GIVEN** `com.autodj.sync` is loaded in launchd
- **WHEN** the user accepts the app's offer to replace it
- **THEN** the launchd job is unloaded and its plist removed, and the app's daily sync is on at the same hour
