## Why

About 10% of downloads fail with `HTTP Error 403: Forbidden` (74 of ~760 attempts on 2026-10-10, 127 in total), using the latest yt-dlp. They are transient: the same video succeeded on a manual retry, because yt-dlp re-extracts fresh stream URLs each run. Today each 403 marks the track `failed` until someone runs `auto-dj retry`. Separately, when every download in a run fails, `sync` prints "Library is up to date", which hides the failures.

## What Changes

- `download_track` retries a yt-dlp run that fails with HTTP 403 up to 2 more times, waiting 5s then 15s; other errors are not retried
- `sync` counts failed downloads and reports them in its final summary; "Library is up to date" only when nothing failed

## Capabilities

### New Capabilities

### Modified Capabilities
- `audio-download`: transient 403 retry
- `sync-scheduler`: failure count in sync summary

## Impact

- Code: `auto_dj/downloader.py`, `auto_dj/cli.py`
- Not addressed: permanently unavailable, private and age-restricted videos (~225 of 359 failures); these cannot be downloaded without sign-in, which is out of scope
