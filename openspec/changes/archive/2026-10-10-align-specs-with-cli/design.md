## Context

`decisions.md` from `youtube-dj-sync` disagreed with its design on four points. Resolved 2026-10-09:

| Topic | Resolution |
|---|---|
| Schedule | Daily, default 03:00, `--hour` configurable (not hourly) |
| Private playlists | Out of scope for v1; public playlists only, no API key (keeps D1) |
| Removed tracks | Mark `orphaned` in state DB and `status`; delete only via explicit `prune` |
| Artist field | Parse `"Artist - Title"`; fall back to channel name |

## Goals / Non-Goals

**Goals:** make specs/README match the shipped CLI; implement the orphan and artist-parsing decisions; fix the `prune` ID bug.

**Non-Goals:** OAuth/private playlists, hourly schedules, automatic deletion during sync.

## Decisions

### D1: Orphan detection uses the full enumerated playlist
Orphans are computed against every video ID returned by enumeration *before* `max_tracks` truncation, so tracks merely outside the `max_tracks` window are not flagged. A video that reappears is restored to `downloaded` (if it has a `downloaded_at`) or `pending`.

### D2: Artist parsing only affects tags, not filenames
Filenames keep using the full video title so existing files, `retag_album` lookups and `prune` are unaffected. The split uses the first ` - `, ` – ` or ` — ` separator; both halves must be non-empty.

### D3: Video ID taken from the fixed-width filename prefix
YouTube IDs are 11 characters from `[A-Za-z0-9_-]`, so `prune` uses `stem[:11]` instead of splitting on `_`.

## Risks / Trade-offs

- Titles like `"Live Set - Part 2"` will be split into a wrong artist → acceptable; DJay Pro tags are editable and the channel fallback was equally imprecise.
- A playlist that fails to enumerate does not update orphans → by design; orphan marking only runs after a successful enumeration.
