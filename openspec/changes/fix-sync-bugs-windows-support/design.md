## Context

Findings were verified on the user's machine: `launchctl print` shows exit code 1, `sync.log` has 132 PATH errors, a scan found 0/7,591 MP3s with an APIC frame, and real `yt-dlp --flat-playlist` output has `thumbnails` but no `thumbnail` key.

## Decisions

### D1: Capture PATH at install time
`schedule install` writes the current `PATH` into the plist's `EnvironmentVariables`. It's run from the user's shell, so whatever finds yt-dlp/ffmpeg interactively will also work under launchd. No hardcoded Homebrew paths.

### D2: Deterministic thumbnail URL
`https://i.ytimg.com/vi/<id>/hqdefault.jpg` exists for every video and is always JPEG (480x360). It is used when the entry has no `thumbnail`, and by `fix-art`. The MIME type for APIC comes from the HTTP `Content-Type`, so a WebP `thumbnail` from full video info is labelled correctly.

### D3: Prune deletes the state row
After deleting a file, `prune` deletes the `(video_id, playlist)` row. If the video returns, it is a new `pending` row and downloads again. Alternative (clear `downloaded_at`) leaves an orphaned row that would still be counted in `status`.

### D4: Windows scheduling through a wrapper script
`schedule install` on Windows writes `~/.config/auto-dj/sync.cmd` (sets `PYTHONUTF8=1`, runs `auto-dj sync` appending to `sync.log`) and registers it with `schtasks /Create /SC DAILY /TN auto-dj-sync`. A wrapper avoids `schtasks /TR` quoting and length limits. `schedule status` reads the hour from `schtasks /Query /XML` (`StartBoundary`), which is locale-independent.

### D5: Windows-safe labels everywhere
`sanitize_label` replaces `: * ? " < > |` on all platforms so a config moves between machines unchanged. No existing label in the user's config contains these characters, so no folder is renamed.

## Risks / Trade-offs

- Windows code paths are unit-tested with `sys.platform` and `subprocess` mocked; not run on a real Windows machine.
- `fix-art` makes one HTTP request per MP3 missing art (~7.6k); it runs with a small thread pool and is idempotent, so it can be interrupted and rerun. It should not run concurrently with `sync`.
