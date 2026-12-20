# Engine interface

The Wax Drop app drives the `auto-dj` engine (frozen into a sidecar binary) only through the commands
below. They are also usable from a terminal or a script. Examples are real output from a test run
against a public playlist; only folder paths were shortened.

Rules that apply to every command:

- **JSON output** (`--json`) is one JSON document on stdout. **Event streams** (`--events`) are one
  JSON object per line on stdout and nothing else; human-readable progress goes to stderr.
- Every event has `type` and `ts` (UTC, ISO 8601 with milliseconds, ending in `Z`). New event types
  and new fields may be added later; consumers must ignore what they don't know.
- Settings, state and logs are in the settings folder (see the README, "Where files live");
  `AUTO_DJ_HOME` overrides it and `AUTO_DJ_TOOLS_DIR` points at the app's own yt-dlp, ffmpeg,
  ffprobe and Deno.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Success (also a job that was cancelled before anything failed) |
| 1 | Usage or config error: unknown option, bad value, unreadable config, not a playlist link |
| 2 | A required tool (yt-dlp, ffmpeg, ffprobe) is missing |
| 3 | Another job (`sync`, `prune`, `fix-art`, `redownload`) is already running |
| 4 | The job finished, but something failed (a track, a playlist, a file, an unreachable playlist) |

## Jobs

Only one job runs at a time (exit 3 otherwise). `sync --dry-run` and the read-only commands don't
take the lock and can run during a job.

### Cancelling

Send **SIGTERM** (macOS/Linux) or write a line **`cancel`** to the job's stdin (all platforms; this is
what the app uses on Windows, together with killing the process tree as a last resort). Ctrl-C works
in a terminal; a second Ctrl-C stops immediately.

On cancel the job starts no new work, stops its yt-dlp/ffmpeg processes, leaves unfinished tracks
`pending`, deletes their partial files and, with `--events`, still ends with its final event,
`cancelled: true`. In the test run this took 0.2 s with two downloads in flight.

### `auto-dj sync --events [--limit N] [--workers N] [URL ...]`

| Event | Fields |
|---|---|
| `run_started` | `playlists` |
| `tool_update` | `tool` (`"yt-dlp"`), `ok`, `version` (after the attempt), `message`: only when a daily update was tried (see below) |
| `playlist_started` | `label`, `url` |
| `playlist_error` | `label`, `url`, `message`: the run continues with the next playlist |
| `playlist_enumerated` | `label`, `url`, `found`, `pending` (after `--limit`) |
| `track_started` | `video_id`, `title`, `url`, `label` |
| `track_done` | same as `track_started`, plus `path`, `seconds` |
| `track_failed` | same as `track_started`, plus `message` |
| `run_finished` | `downloaded`, `failed`, `enumeration_errors`, `cancelled` |

Tracks download in parallel, so `track_started` events of several tracks can come before their
`track_done`/`track_failed`; match them by `video_id`. The human lines (stderr) are also appended to
`sync.log` (see `logs --json`).

**Daily yt-dlp update.** When yt-dlp comes from `AUTO_DJ_TOOLS_DIR` (the app's own copy), the first
real sync of each day (local date) runs `yt-dlp -U` right after `run_started`. A yt-dlp found on
`PATH` is never updated, and `--dry-run` never updates. A failed update goes to `errors.log` and
the sync carries on with the yt-dlp it has; the update is tried again at the next sync. The date of
the last successful update is in `yt-dlp-updated-on` in the tools folder. Real runs with yt-dlp
2025.09.26 in the tools folder:

```
{"type": "run_started", "ts": "2026-12-20T00:55:27.665Z", "playlists": 1}
{"type": "tool_update", "ts": "2026-12-20T00:55:31.039Z", "tool": "yt-dlp", "ok": true, "version": "2026.12.12", "message": "Updated yt-dlp to stable@2026.12.12 from yt-dlp/yt-dlp"}
{"type": "playlist_started", ...}
```

```
{"type": "tool_update", "ts": "2026-12-20T00:56:31.419Z", "tool": "yt-dlp", "ok": false, "version": "2025.09.26", "message": "ERROR: Unable to write to ~/tools; try running as administrator"}
```

```
$ auto-dj sync --events --limit 1
{"type": "run_started", "ts": "2026-12-19T19:50:22.958Z", "playlists": 1}
{"type": "playlist_started", "ts": "2026-12-19T19:50:22.958Z", "label": "TF2", "url": "https://www.youtube.com/playlist?list=PLBB231211A4F62143"}
{"type": "playlist_enumerated", "ts": "2026-12-19T19:50:25.237Z", "label": "TF2", "url": "https://www.youtube.com/playlist?list=PLBB231211A4F62143", "found": 29, "pending": 1}
{"type": "track_started", "ts": "2026-12-19T19:50:25.238Z", "video_id": "vgYFsA2_r0o", "title": "Let's Play Team Fortress 2 [2010] - Pyro [2/3]", "url": "https://www.youtube.com/playlist?list=PLBB231211A4F62143", "label": "TF2"}
{"type": "track_done", "ts": "2026-12-19T19:50:46.888Z", "video_id": "vgYFsA2_r0o", "title": "Let's Play Team Fortress 2 [2010] - Pyro [2/3]", "url": "https://www.youtube.com/playlist?list=PLBB231211A4F62143", "label": "TF2", "path": "~/Music/Wax Drop/TF2/vgYFsA2_r0o_Let_s Play Team Fortress 2 _2010_ - Pyro _2_3_.mp3", "seconds": 21}
{"type": "run_finished", "ts": "2026-12-19T19:50:46.888Z", "downloaded": 1, "failed": 0, "enumeration_errors": 0, "cancelled": false}
```

Cancelled with `cancel` on stdin while two tracks were downloading:

```
{"type": "track_started", "ts": "2026-12-19T19:51:20.467Z", "video_id": "TTqLbKsQcys", ...}
{"type": "track_started", "ts": "2026-12-19T19:51:20.467Z", "video_id": "WQru9GDoFFA", ...}
{"type": "run_finished", "ts": "2026-12-19T19:51:29.155Z", "downloaded": 0, "failed": 0, "enumeration_errors": 0, "cancelled": true}
```

### `auto-dj fix-art --events`

Embeds missing cover art into finished MP3s.

| Event | Fields |
|---|---|
| `job_started` | `total` (files to check) |
| `item_done` | `path`, `video_id`, `updated` (art was added) |
| `item_failed` | `path`, `video_id`, `message` |
| `job_finished` | `updated`, `failed`, `cancelled` |

### `auto-dj prune --list --json` and `auto-dj prune --ids ID,... --events`

`--list --json` finds MP3s whose video is no longer in its live playlist and deletes nothing.
`--ids` deletes only the listed orphans (an ID that is not an orphan is never deleted). `--events`
needs `--yes` or `--ids`.

```
$ auto-dj prune --list --json
{
  "orphans": [],
  "errors": []
}
```

An orphan is `{"video_id", "playlist_url", "playlist_label", "path"}`; an error is
`{"url", "label", "message"}` for a playlist that could not be checked.

| Event | Fields |
|---|---|
| `job_started` | |
| `item_done` | `video_id`, `path`, `url` |
| `item_failed` | `video_id`, `path`, `url`, `message` |
| `playlist_error` | `url`, `label`, `message` |
| `job_finished` | `deleted`, `failed`, `cancelled` |

### `auto-dj redownload VIDEO_ID [--playlist URL] [--json]`

Downloads one tracked video again (or a failed one for the first time) into a temporary folder and
replaces the old file only once the new one is complete; a failure keeps the old file. `--playlist`
is needed only when the video is in more than one playlist. Exit 4 on failure.

```
$ auto-dj redownload RlJy2Kt8Be0 --json
{
  "video_id": "RlJy2Kt8Be0",
  "url": "https://www.youtube.com/playlist?list=PLBB231211A4F62143",
  "label": "TF2",
  "ok": true,
  "path": "~/Music/Wax Drop/TF2/RlJy2Kt8Be0_Let_s Play Team Fortress 2 _2010_ - Intro.mp3"
}
```

On failure: `"ok": false, "cancelled": false, "message": "<yt-dlp's error>"`.

### `auto-dj retry [--url URL] [--ids ID,...] --json`

Sets failed tracks back to `pending` so the next sync downloads them. `--url` limits it to one
playlist, `--ids` to those videos; only tracks that are `failed` change. Without either, every
failed track is reset. Not a job: no lock. (`--playlist LABEL` without `--json` is the older CLI form.)

```
$ auto-dj retry --url "https://www.youtube.com/playlist?list=PLBB231211A4F62143" --ids ccccccccccc,ddddddddddd --json
{
  "reset": 2
}
```

## Queries (read-only, no lock)

### `auto-dj status --json`

```
{
  "playlists": [
    {
      "url": "https://www.youtube.com/playlist?list=PLBB231211A4F62143",
      "label": "TF2",
      "max_tracks": 0,
      "synced": true,
      "total": 29,
      "downloaded": 2,
      "pending": 27,
      "failed": 0,
      "orphaned": 0
    }
  ]
}
```

### `auto-dj tracks --json [--playlist URL]`

Every tracked video in playlist order. `artist` comes from the "Artist - Title" split used for the
MP3 tags (else the channel). `path` is set only when the file exists; `last_error` only for failed
tracks.

```
[
  {
    "video_id": "RlJy2Kt8Be0",
    "playlist_url": "https://www.youtube.com/playlist?list=PLBB231211A4F62143",
    "playlist_label": "TF2",
    "title": "Let's Play Team Fortress 2 [2010] - Intro",
    "artist": "Let's Play Team Fortress 2 [2010]",
    "status": "downloaded",
    "downloaded_at": "2026-12-19T17:35:43.205123+00:00",
    "path": "~/Music/Wax Drop/TF2/RlJy2Kt8Be0_Let_s Play Team Fortress 2 _2010_ - Intro.mp3",
    "last_error": null
  }
]
```

`status` is one of `pending`, `downloaded`, `failed`, `orphaned`.

### `auto-dj logs --json [-n N]`

The last `N` lines (default 50) of `sync.log`, and the last `N` entries of `errors.log`, newest last
(Logs screen). Error lines (`[time] identifier: message`) are split up; `title` is set when the
identifier is a tracked video. A line that does not match has `null` in every field but `message`. Missing logs give
empty lists. The JSON is ASCII-only (`\u2713` for ✓): on Windows the engine's stdout is a cp1252
pipe, which can't encode the log's ✓/✗. Real output after two syncs:

```
{
  "sync": [
    "  Pending: 1",
    "  \u2713 Let's Play Team Fortress 2 [2010] - Spy [1/3] (25s)",
    "",
    "Downloaded 1 track(s)."
  ],
  "errors": [
    {
      "time": "2026-12-19T10:00:00+00:00",
      "track": "RlJy2Kt8Be0",
      "title": null,
      "message": "HTTP Error 403: Forbidden"
    }
  ]
}
```

`sync.log` gets a sync's human output in two ways: a schedule installed by `auto-dj schedule
install` redirects the CLI's output there, and `sync --events` (the app) appends its human lines
itself under a `--- Sync started <local time> ---` header. A plain `auto-dj sync` in a terminal
and `--dry-run` write nothing there.

### `auto-dj config show --json`

Works before a config exists (`"exists": false`, defaults shown).

```
{
  "path": "~/Library/Application Support/auto-dj/config.toml",
  "exists": true,
  "output_dir": "~/Music/Wax Drop",
  "download_delay_seconds": 0.0,
  "workers": 3,
  "playlists": [
    {
      "url": "https://www.youtube.com/playlist?list=PLBB231211A4F62143",
      "label": "TF2",
      "max_tracks": 0
    }
  ]
}
```

### `auto-dj playlist probe URL --json`

Checks a link without changing anything. Exit 1 if it isn't a YouTube playlist link, 4 if YouTube
refuses it (private, deleted, typo).

```
$ auto-dj playlist probe "https://www.youtube.com/playlist?list=PLBB231211A4F62143" --json
{
  "ok": true,
  "url": "https://www.youtube.com/playlist?list=PLBB231211A4F62143",
  "title": "Team Fortress 2 [2010 Version]",
  "count": 29
}

$ auto-dj playlist probe "https://www.youtube.com/playlist?list=PLdoesnotexist000000000000000000" --json
{
  "ok": false,
  "url": "https://www.youtube.com/playlist?list=PLdoesnotexist000000000000000000",
  "reason": "ERROR: [youtube:tab] PLdoesnotexist000000000000000000: Unable to download API page: HTTP Error 400: Bad Request (caused by <HTTPError 400: Bad Request>)"
}

$ auto-dj playlist probe "https://www.youtube.com/watch?v=RlJy2Kt8Be0" --json
{
  "ok": false,
  "url": "https://www.youtube.com/watch?v=RlJy2Kt8Be0",
  "reason": "Not a YouTube playlist link (it needs a list=... part): https://www.youtube.com/watch?v=RlJy2Kt8Be0"
}
```

### `auto-dj doctor --json`

Exit 2 if a required tool is missing. Deno is optional for the engine (yt-dlp needs it for most
YouTube downloads, which the app ensures).

```
{
  "ok": true,
  "tools": {
    "yt-dlp": {"required": true, "found": true, "path": ".../tools/yt-dlp", "version": "2026.12.12"},
    "ffmpeg": {"required": true, "found": true, "path": ".../tools/ffmpeg", "version": "n9.0.1-11-ge47273f4d9-20260831"},
    "ffprobe": {"required": true, "found": true, "path": ".../tools/ffprobe", "version": "n9.0.1-11-ge47273f4d9-20260831"},
    "deno": {"required": false, "found": true, "path": ".../tools/deno", "version": "2.9.9"}
  },
  "tools_dir": ".../tools",
  "paths": {
    "home": "~/Library/Application Support/auto-dj",
    "config": "~/Library/Application Support/auto-dj/config.toml",
    "state": "~/Library/Application Support/auto-dj/state.db",
    "sync_log": "~/Library/Application Support/auto-dj/sync.log",
    "errors_log": "~/Library/Application Support/auto-dj/errors.log"
  }
}
```

### `auto-dj schedule status --json`

Whether a schedule from `auto-dj schedule install` exists (launchd job `com.autodj.sync` on
macOS, Task Scheduler task `auto-dj-sync` on Windows). The app's first-run setup uses it to offer
replacing that schedule with its own daily sync (`auto-dj schedule remove`). `hour` is `null` when
none is installed or the hour can't be read.

```
$ auto-dj schedule status --json
{
  "installed": false,
  "active": false,
  "hour": null
}
```

With a loaded launchd job at 03:00: `{"installed": true, "active": true, "hour": 3}`.

## Changing settings

Each command validates its input, writes the whole config to a temporary file and swaps it in, so a
failed or interrupted write never leaves a half-written config. Entries it didn't change are kept,
including unknown keys. **Comments in `config.toml` are not kept** once one of these commands
rewrites it. On invalid input the command prints `Error: ...` on stderr, exits 1 and changes nothing.

| Command | Notes |
|---|---|
| `auto-dj playlist add URL [--label L] [--max-tracks N]` | Any YouTube link with `list=` (share links, `watch?v=...&list=...`); stored as `https://www.youtube.com/playlist?list=<id>`. Without `--label` the playlist's title is used (looked up online). Refuses a playlist that is already added, an empty label, or a label whose folder another playlist uses. Creates the config if there is none. |
| `auto-dj playlist edit URL [--label L] [--max-tracks N]` | A new label renames the folder and retags the MP3s on the next sync. `--max-tracks 0` = all. |
| `auto-dj playlist remove URL` | Downloaded files are kept. |
| `auto-dj config set output_dir PATH` | Full path (`~` allowed); must not be an existing file. The files stay where they are. |
| `auto-dj config set output_dir PATH --move` | Also moves each configured playlist's folder from the old music folder into `PATH` (other folders stay). Takes the job lock (exit 3 while a job runs). Refuses, moving nothing, when `PATH` already has a folder of the same name; if a move fails, the folders already moved are put back. |
| `auto-dj config set download_delay_seconds N` | 0 to 600. |
| `auto-dj config set workers N` | 1 to 10 parallel downloads. |

```
$ auto-dj config set workers 99
Error: workers must be between 1 and 10.
$ echo $?
1
```
