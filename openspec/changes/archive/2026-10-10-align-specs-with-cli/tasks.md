## 1. Bug fixes

- [x] 1.1 `prune`: derive video ID from `stem[:11]` instead of splitting on `_`
- [x] 1.2 Encode MP3 at fixed 320kbps (`--audio-quality 320K`)

## 2. Orphan tracking

- [x] 2.1 `StateDB.sync_membership(playlist_id, live_ids)`: mark missing videos `orphaned`, restore re-added ones
- [x] 2.2 Call it from `sync` after successful enumeration, before `max_tracks` truncation
- [x] 2.3 Add `orphaned` count to `get_counts` and an Orphaned column to `status`

## 3. Artist parsing

- [x] 3.1 `split_artist_title(title, channel)` in `downloader.py`
- [x] 3.2 Use it for ID3 title/artist tags (filenames unchanged)

## 4. Tests

- [x] 4.1 Unit tests for `split_artist_title`
- [x] 4.2 StateDB tests for orphan marking and restoration
- [x] 4.3 CLI tests for `sync` (mocked yt-dlp): downloads, `--limit`, `--dry-run`, failures, orphan marking
- [x] 4.4 CLI test for `prune` with an underscore-containing video ID

## 5. Docs & hygiene

- [x] 5.1 Update README for `--limit`, `schedule` subcommands, `retry`, `logs`, `prune`, orphans
- [x] 5.2 Add `.gitignore`; untrack `__pycache__` and `egg-info`
- [x] 5.3 Fill in `Purpose` sections of main specs
