## Why

After `youtube-dj-sync` shipped, the CLI moved past its spec: flags and commands were renamed, `retry`/`logs`/`prune` and parallel downloads were added, and four answers in `decisions.md` contradicted the design. The specs, README and code need to describe the same system again, and the open decisions need to be resolved and implemented.

## What Changes

- **BREAKING (spec only)**: `sync --batch-size` is specified as `sync --limit`; `install-schedule`/`uninstall-schedule` are specified as `schedule install|remove|status` (matches the shipped CLI)
- Specify existing but unspecified behavior: `sync --workers/--dry-run`, ad-hoc playlist URLs on `sync`, per-playlist `max_tracks`, label-rename handling, `retry`, `logs`, `prune`, completion notification, optional BPM tagging
- New: tracks removed from a playlist are marked `orphaned` during sync and shown in `status`; files are only deleted via explicit `prune`
- New: artist/title tags are parsed from `"Artist - Title"` video titles, falling back to the channel name
- Fix: `prune` derived the video ID by splitting the filename on `_`, which mis-parses IDs containing `_` and could delete live tracks
- Fix: audio is encoded at a fixed 320kbps as specified (was VBR quality 0)
- Repo hygiene: `.gitignore`, untrack build artifacts, CLI-level sync tests

## Capabilities

### New Capabilities

### Modified Capabilities
- `audio-download`: 320kbps encoding, title-parsed artist tags, parallel workers, optional BPM tagging
- `djay-integration`: playlist label rename handling
- `playlist-tracking`: orphan tracking, `max_tracks`, retry of failed downloads, ad-hoc URLs, prune
- `sync-scheduler`: renamed flags/commands, dry-run, logs, notifications, orphan counts in status

## Impact

- Code: `auto_dj/cli.py`, `auto_dj/db.py`, `auto_dj/downloader.py`
- Docs: `README.md`
- Non-goals (confirmed): private playlists / OAuth, hourly scheduling
