# Design Decisions

Fill out by checking one box per section (or "Other" with a note).

---

## 1. Audio Output Format

- [x] **MP3 320kbps** — Smaller files, universal compatibility, good enough for YouTube source audio
- [ ] **AIFF** — Lossless container, preferred by some DJs, 6-10× larger
- [ ] **M4A (AAC)** — Matches YouTube's native format, no re-encoding quality loss, slightly less DJ tool support
- [ ] Other: ___________

---

## 2. Programming Language

- [x] **Python** — Best ecosystem fit (yt-dlp is Python, mutagen for tags, stdlib sqlite3)
- [ ] **Node.js** — Familiar if you already use JS; fewer native audio libraries
- [ ] **Shell script** — Minimal setup, but fragile for state management and metadata
- [ ] Other: ___________

---

## 3. Sync Schedule

- [x] **Daily at 3 AM** — Low friction, playlists stay fresh overnight
- [ ] **Hourly** — Near-real-time but generates more system activity
- [ ] **Manual only** — Run `auto-dj sync` yourself; no background daemon
- [ ] **Weekly** — Minimal system footprint; fine if playlists don't change often
- [ ] Other: ___________

---

## 4. Scheduling Mechanism

- [x] **launchd** — macOS-native, survives reboots, handles sleep/wake correctly
- [ ] **cron** — Simple, widely understood, but misses runs while machine is asleep
- [ ] **Manual only** — No scheduler installed; user runs the command themselves
- [ ] Other: ___________

---

## 5. Private Playlist Support

- [x] **No** — Public playlists only for v1; simpler and no credential setup
- [ ] **Cookie export** — User exports browser cookies via a browser extension; yt-dlp uses them
- [ ] **OAuth / YouTube API** — Full auth flow; more robust but requires API key setup
- [ ] Other: ___________

---

## 6. Output Directory

- [x] **`~/Music/Auto DJ/<playlist-label>/`** — Lives alongside Apple Music library; easy to find
- [ ] **`~/Downloads/Auto DJ/<playlist-label>/`** — Keeps music library clean until you vet tracks
- [ ] **Custom path** — Set in config; fill in preferred path: ___________
- [ ] Other: ___________

---

## 7. What to Do with Deleted Playlist Tracks

- [ ] **Leave files on disk** — Additive-only; you manually remove unwanted tracks
- [x] **Mark as orphaned in status** — Flag them in `auto-dj status` output but don't delete
- [ ] **Delete files automatically** — Remove MP3 if video is no longer in the playlist
- [ ] Other: ___________

---

## 8. Metadata Source for Artist Field

- [ ] **YouTube channel name** — What's available without an API key
- [x] **Parsed from video title** — Attempt to split "Artist - Title" format; fall back to channel name
- [ ] **Leave blank** — Fill in metadata yourself in DJay Pro or a tag editor
- [ ] Other: ___________

---

## Notes / Additional Constraints

_Add any requirements or preferences not covered above:_

- 2026-10-09 resolution: schedule is daily (default 3 AM, `--hour` configurable); private playlists deferred (public only for v1, no API key per D1); removed tracks are marked `orphaned` and files are only deleted via explicit `auto-dj prune`; artist is parsed from "Artist - Title" with channel-name fallback. Implemented in change `align-specs-with-cli`.
