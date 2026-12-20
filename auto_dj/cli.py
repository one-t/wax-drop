import collections
import itertools
import json
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import click

from . import __version__, configedit, proc, ytdlp_update
from .config import CONFIG_PATH, Config, PlaylistEntry, load_config, sanitize_label
from .db import DB_PATH, StateDB
from .downloader import (
    add_missing_art, download_track, make_filename, remove_temp_files, retag_album,
    split_artist_title,
)
from .events import Output
from .lock import JobRunning, job_lock
from .paths import HOME, migrate_legacy
from .playlist import enumerate_playlist, probe_playlist
from .scheduler import install_schedule, schedule_status, uninstall_schedule
from .tools import find_tool, searched_locations, tools_dir

ERRORS_LOG = HOME / "errors.log"
SYNC_LOG = HOME / "sync.log"
LOCK_PATH = HOME / "job.lock"

# Stable exit codes (engine interface).
EXIT_OK = 0
EXIT_USAGE = 1
EXIT_TOOLS = 2
EXIT_JOB_RUNNING = 3
EXIT_FAILURES = 4

REQUIRED_TOOLS = ("yt-dlp", "ffmpeg", "ffprobe")
OPTIONAL_TOOLS = ("deno",)
REDOWNLOAD_PREFIX = ".redownload-"

SAMPLE_CONFIG = """\
# auto-dj configuration
# Add your YouTube playlists below.

output_dir = "~/Music/Auto DJ"
download_delay_seconds = 2

[[playlist]]
url = "https://www.youtube.com/playlist?list=YOUR_PLAYLIST_ID"
label = "My Playlist"
"""

DJAY_SETUP = """\
DJay Pro setup:
  1. Open DJay Pro → Settings → Music Sources → Add Folder
  2. Select ~/Music/Auto DJ  (or your configured output_dir)
  New tracks appear after DJay Pro's next library scan.\
"""

_SPIN_FRAMES = ["◐ ♩", "◓ ♪", "◑ ♫", "◒ ♬"]


class _Status:
    """Animated status line for terminal output during parallel downloads."""

    def __init__(self, stream=None):
        self._stream = stream or sys.stdout
        self._lock = threading.Lock()
        self._remaining = 0
        self._active = False
        self._thread = None
        self._tty = self._stream.isatty()

    def start(self, remaining: int):
        with self._lock:
            self._remaining = remaining
        if not self._tty:
            return
        self._active = True
        self._thread = threading.Thread(target=self._spin, daemon=True)
        self._thread.start()

    def set(self, remaining: int):
        with self._lock:
            self._remaining = remaining

    def _spin(self):
        for frame in itertools.cycle(_SPIN_FRAMES):
            if not self._active:
                break
            with self._lock:
                n = self._remaining
            label = "track" if n == 1 else "tracks"
            self._stream.write(f"\r  {frame}  {n} {label} remaining   ")
            self._stream.flush()
            time.sleep(0.2)

    def print(self, line: str):
        with self._lock:
            if self._tty:
                self._stream.write("\r\033[K")
            self._stream.write(line + "\n")
            self._stream.flush()

    def stop(self):
        self._active = False
        if self._thread:
            self._thread.join(timeout=0.5)
        if self._tty:
            self._stream.write("\r\033[K")
            self._stream.flush()


def _label_from_url(url: str) -> str:
    qs = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    return qs.get("list", [url])[0]


def _check_deps():
    missing = [tool for tool in ("yt-dlp", "ffmpeg") if not find_tool(tool)]
    if missing:
        tools = ", ".join(missing)
        click.echo(f"Error: Required tool(s) not found in {searched_locations()}: {tools}", err=True)
        if tools_dir() is not None:
            # Run by the Wax Drop app, which downloads its own tools: no terminal install hint.
            click.echo(f"Error: Wax Drop couldn't get its download tools ({tools} missing). "
                       "Choose Retry in Wax Drop to download them again.", err=True)
            sys.exit(EXIT_TOOLS)
        if sys.platform == "win32":
            hint = "winget install yt-dlp.yt-dlp Gyan.FFmpeg"
        elif sys.platform == "darwin":
            hint = "brew install yt-dlp ffmpeg"
        else:
            hint = ("yt-dlp from https://github.com/yt-dlp/yt-dlp#installation, "
                    "ffmpeg from your package manager (e.g. sudo apt install ffmpeg)")
        click.echo(f"Install with: {hint}", err=True)
        sys.exit(EXIT_TOOLS)


def _load_config_or_exit(require_playlists: bool = True) -> Config:
    try:
        return load_config(require_playlists=require_playlists)
    except (FileNotFoundError, ValueError, tomllib.TOMLDecodeError) as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(EXIT_USAGE)


class _exclusive_job:
    """Run a command body under the job lock; exit with code 3 if another job holds it."""

    def __enter__(self):
        self._cm = job_lock(LOCK_PATH)
        try:
            self._cm.__enter__()
        except JobRunning as e:
            click.echo(f"Error: {e}. Try again when it has finished.", err=True)
            sys.exit(EXIT_JOB_RUNNING)
        return self

    def __exit__(self, *exc):
        return self._cm.__exit__(*exc)


def _log_error(identifier: str, message: str):
    ERRORS_LOG.parent.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).isoformat()
    with open(ERRORS_LOG, "a", encoding="utf-8") as f:
        f.write(f"[{timestamp}] {identifier}: {message}\n")


def _notify(message: str):
    if sys.platform != "darwin":
        return
    subprocess.run(
        ["osascript", "-e", f'display notification "{message}" with title "auto-dj"'],
        capture_output=True,
    )


def _sync_log_output() -> Output:
    """Events output that also appends every human line to sync.log, under a dated header."""
    SYNC_LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(SYNC_LOG, "a", encoding="utf-8") as f:
        f.write(f"--- Sync started {datetime.now().astimezone().isoformat(timespec='seconds')} ---\n")
    return Output(True, log_path=SYNC_LOG)


def _tail(path: Path, n: int) -> list[str]:
    with open(path, encoding="utf-8", errors="replace") as f:
        return list(collections.deque(f, maxlen=n))


def _follow(path: Path, n: int):
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in collections.deque(f, maxlen=n):
            click.echo(line, nl=False)
        while True:
            line = f.readline()
            if line:
                click.echo(line, nl=False)
            else:
                time.sleep(0.1)


def _print_json(data):
    # ASCII-escaped: a pipe on Windows is cp1252 and would crash on emoji in a title (#32)
    click.echo(json.dumps(data, indent=2))


def _track_files(folder: Path) -> dict[str, Path]:
    """{video_id: path} of finished "<id>_<title>.mp3" files in a playlist folder."""
    if not folder.is_dir():
        return {}
    return {p.stem[:11]: p for p in folder.glob("*.mp3") if p.stem[11:12] == "_"}


def _playlist_folder(config: Config, db: StateDB, url: str) -> tuple[str, Path]:
    """(label, folder) a playlist's files are in: the label it was last synced under."""
    configured = {p.url: p.label for p in config.playlists}
    label = db.get_label(url) or configured.get(url) or _label_from_url(url)
    return label, config.output_dir / sanitize_label(label)


class _EngineGroup(click.Group):
    """Map Click's own errors onto the engine's exit codes (Click uses 2 for usage errors)."""

    def main(self, *args, **kwargs):
        kwargs["standalone_mode"] = False
        try:
            return super().main(*args, **kwargs)
        except click.ClickException as e:
            e.show()
            sys.exit(EXIT_USAGE)
        except click.Abort:
            click.echo("Aborted!", err=True)
            sys.exit(EXIT_USAGE)


@click.group(cls=_EngineGroup)
@click.version_option(__version__, prog_name="auto-dj")
def main():
    """auto-dj: sync YouTube playlists to a local folder for DJay Pro."""
    try:
        if migrate_legacy():
            click.echo(f"Moved settings, state and logs to {HOME}", err=True)
    except OSError as e:
        click.echo(f"Warning: could not move settings to {HOME}: {e}", err=True)


@main.command()
def init():
    """Create a sample config file if none exists."""
    if CONFIG_PATH.exists():
        click.echo(f"Config already exists at {CONFIG_PATH}")
        return
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(SAMPLE_CONFIG)
    click.echo(f"Created config at {CONFIG_PATH}")
    click.echo("Edit it to add your YouTube playlist URLs, then run: auto-dj sync\n")
    click.echo(DJAY_SETUP)


# ---------------------------------------------------------------- sync


@main.command()
@click.argument("urls", nargs=-1)
@click.option("--limit", default=None, type=int, help="Max tracks to download (default: unlimited)")
@click.option("--delay", default=None, type=float, help="Seconds between download starts (overrides config)")
@click.option("--dry-run", is_flag=True, help="Show what would be downloaded without downloading")
@click.option("--workers", default=None, type=int, help="Parallel download workers (default: from config, 3)")
@click.option("--events", is_flag=True, help="Print JSON-lines progress events on stdout")
def sync(urls, limit, delay, dry_run, workers, events):
    """Enumerate playlists and download new tracks.

    Optionally pass one or more playlist URLs to sync without a config file:

        auto-dj sync https://www.youtube.com/playlist?list=...
    """
    out = Output(events)
    _check_deps()

    if urls:
        try:
            config = load_config(require_playlists=False)
        except (FileNotFoundError, ValueError):
            config = Config(playlists=[])
        playlists = [_adhoc_entry(u, config) for u in urls]
    else:
        config = _load_config_or_exit()
        playlists = config.playlists

    if dry_run:
        _dry_run(config, playlists, limit, out)
        return
    with _exclusive_job(), proc.cancellation(watch_stdin=events):
        if events:
            # The app runs syncs with --events and shows sync.log on its Logs screen (task 6.6);
            # a scheduled CLI run already has its output redirected there.
            out = _sync_log_output()
        ok = _run_sync(config, playlists, limit, delay, workers or config.workers, out)
    if not ok:
        sys.exit(EXIT_FAILURES)


def _adhoc_entry(url: str, config: Config) -> PlaylistEntry:
    """Entry for a URL given on the command line.

    A configured playlist keeps its configured label; an unconfigured one keeps the label it
    was last synced under, else its list ID. Either way no folder is renamed by an ad-hoc run.
    """
    for entry in config.playlists:
        if entry.url == url or _label_from_url(entry.url) == _label_from_url(url):
            return PlaylistEntry(url=entry.url, label=entry.label, max_tracks=entry.max_tracks)
    stored = StateDB().get_label(url)
    return PlaylistEntry(url=url, label=stored or _label_from_url(url))


def _dry_run(config: Config, playlists: list[PlaylistEntry], limit: int | None, out: Output):
    """List what a sync would download. Writes nothing: no folders, renames, tags or DB rows."""
    db = StateDB()
    would = 0
    for playlist in playlists:
        out.say(f"\nPlaylist: {playlist.label}")
        out.say("  Enumerating playlist...")
        try:
            videos = enumerate_playlist(playlist.url)
        except Exception as e:
            out.say(f"  Error: {e}", err=True)
            continue
        if playlist.max_tracks > 0:
            videos = videos[-playlist.max_tracks:]
        out.say(f"  Found {len(videos)} videos")
        statuses = db.get_statuses(playlist.url)
        pending = [v for v in videos if statuses.get(v["id"], "pending") == "pending"]
        if limit is not None:
            pending = pending[:max(0, limit - would)]
        for video in pending:
            out.say(f"  ~ {video['title'][:60]}  (would download)")
            would += 1
    out.say(f"\nWould download {would} track(s).")


def _remove_stale_redownloads(folder: Path):
    for leftover in folder.glob(f"{REDOWNLOAD_PREFIX}*"):
        shutil.rmtree(leftover, ignore_errors=True)


def _update_ytdlp(out: Output):
    """Daily `yt-dlp -U` of the app's yt-dlp; a failure is logged and the sync goes on."""
    try:
        result = ytdlp_update.update_if_due()
    except proc.Cancelled:
        return  # the sync loop sees the cancel and stops
    if result is None:
        return
    if result.ok:
        out.say(f"yt-dlp {result.version or ''}: {result.message}")
    else:
        _log_error("yt-dlp update", result.message)
        out.say(f"Warning: yt-dlp update failed, syncing with {result.version or 'the current version'}: "
                f"{result.message}", err=True)
    out.emit("tool_update", tool="yt-dlp", ok=result.ok, version=result.version,
             message=result.message)


def _run_sync(config: Config, playlists: list[PlaylistEntry], limit, delay, workers,
              out: Output) -> bool:
    """Run a sync. Return False if any download or playlist failed."""
    db = StateDB()
    effective_delay = delay if delay is not None else config.download_delay_seconds
    downloaded_count = 0
    failed_count = 0
    enum_errors = 0
    cancelled = False
    first_run = not config.output_dir.exists()
    out.emit("run_started", playlists=len(playlists))
    _update_ytdlp(out)

    for playlist in playlists:
        if proc.CANCEL.is_set():
            cancelled = True
            break
        out.say(f"\nPlaylist: {playlist.label}")
        out.emit("playlist_started", label=playlist.label, url=playlist.url)

        playlist_dir = config.output_dir / sanitize_label(playlist.label)

        stored_label = db.get_label(playlist.url)
        label_changed = stored_label is not None and stored_label != playlist.label
        if label_changed:
            old_dir = config.output_dir / sanitize_label(stored_label)
            if old_dir.exists() and not playlist_dir.exists():
                old_dir.rename(playlist_dir)
                out.say(f"  Renamed folder: {sanitize_label(stored_label)} → {sanitize_label(playlist.label)}")

        playlist_dir.mkdir(parents=True, exist_ok=True)
        stale = remove_temp_files(playlist_dir)
        _remove_stale_redownloads(playlist_dir)
        if stale:
            out.say(f"  Removed {stale} leftover temporary file(s)")
        if first_run:
            out.say(DJAY_SETUP)
            first_run = False

        if label_changed:
            retagged = 0
            for row in db.get_downloaded(playlist.url):
                path = playlist_dir / make_filename(row["video_id"], row["title"])
                if path.exists():
                    retag_album(path, playlist.label)
                    retagged += 1
            if retagged:
                out.say(f"  Retagged {retagged} track(s) with new label")

        db.set_label(playlist.url, playlist.label)

        out.say("  Enumerating playlist...")
        try:
            videos = enumerate_playlist(playlist.url)
        except proc.Cancelled:
            cancelled = True
            break
        except Exception as e:
            enum_errors += 1
            out.say(f"  Error: {e}", err=True)
            out.emit("playlist_error", label=playlist.label, url=playlist.url, message=str(e))
            _log_error(playlist.url, str(e))
            continue

        db.sync_membership(playlist.url, {v["id"] for v in videos})

        if playlist.max_tracks > 0:
            videos = videos[-playlist.max_tracks:]

        out.say(f"  Found {len(videos)} videos")

        video_info = {v["id"]: v for v in videos}
        for video in videos:
            db.upsert_video(video["id"], playlist.url, video["title"], video.get("channel"))

        pending = [row for row in db.get_pending(playlist.url) if row["video_id"] in video_info]
        out.say(f"  Pending: {len(pending)}")

        if limit is not None:
            pending = pending[:max(0, limit - downloaded_count)]

        out.emit("playlist_enumerated", label=playlist.label, url=playlist.url,
                 found=len(videos), pending=len(pending))
        if not pending:
            continue

        result_q: queue.Queue = queue.Queue()

        def _worker(row, _playlist_dir=playlist_dir, _playlist=playlist, _info=video_info):
            video_id = row["video_id"]
            title = row["title"]
            if proc.CANCEL.is_set():
                result_q.put((video_id, title, "cancelled", 0, None))
                return
            out.emit("track_started", video_id=video_id, title=title,
                     url=_playlist.url, label=_playlist.label)
            t0 = time.time()
            try:
                path = download_track(video_id, _playlist_dir, _playlist.label,
                                      prefetched_info=_info.get(video_id))
                result_q.put((video_id, title, "done", int(time.time() - t0), path))
            except proc.Cancelled:
                result_q.put((video_id, title, "cancelled", 0, None))
            except Exception as exc:
                result_q.put((video_id, title, "failed", 0, exc))

        def _submit_all(_pending=list(pending), _executor=None):
            for i, row in enumerate(_pending):
                _executor.submit(_worker, row)
                if effective_delay > 0 and i < len(_pending) - 1:
                    proc.CANCEL.wait(effective_delay)

        status = _Status(sys.stderr if out.events else None)
        status.start(len(pending))
        # In events mode the lines go through `out` so the app's sync log gets them too.
        say = out.say if out.events else status.print
        n_pending = len(pending)

        with ThreadPoolExecutor(max_workers=workers) as executor:
            submit_thread = threading.Thread(
                target=_submit_all, kwargs={"_executor": executor}, daemon=True
            )
            submit_thread.start()

            completed = 0
            while completed < n_pending:
                try:
                    video_id, title, outcome, elapsed, detail = result_q.get(timeout=0.5)
                except queue.Empty:
                    continue
                completed += 1
                status.set(n_pending - completed)
                short_title = title[:60]
                track = {"video_id": video_id, "title": title, "url": playlist.url,
                         "label": playlist.label}
                if outcome == "done":
                    db.mark_downloaded(video_id, playlist.url)
                    downloaded_count += 1
                    say(f"  ✓ {short_title} ({elapsed}s)")
                    out.emit("track_done", **track, path=str(detail), seconds=elapsed)
                elif outcome == "failed":
                    message = str(detail)
                    db.mark_failed(video_id, playlist.url, message)
                    failed_count += 1
                    _log_error(video_id, message)
                    say(f"  ✗ {short_title}")
                    say(f"    {message[:120]}")
                    out.emit("track_failed", **track, message=message)
                else:
                    cancelled = True  # left pending; its temp files are already removed

            submit_thread.join()

        status.stop()
        if cancelled:
            break

    if cancelled:
        out.say(f"\nCancelled. Downloaded {downloaded_count} track(s) before stopping.")
    elif downloaded_count == 0:
        if failed_count:
            out.say(f"\nNo tracks downloaded; {failed_count} download(s) failed (see {ERRORS_LOG}).")
        elif enum_errors:
            out.say(f"\n{enum_errors} playlist(s) failed to enumerate — library may not be current.")
        else:
            out.say("\nLibrary is up to date.")
    else:
        out.say(f"\nDownloaded {downloaded_count} track(s).")
        if failed_count:
            out.say(f"{failed_count} download(s) failed (see {ERRORS_LOG}).")
        if enum_errors:
            out.say(f"Warning: {enum_errors} playlist(s) failed to enumerate.")
        if not out.events:
            _notify(f"Sync complete: {downloaded_count} new track(s) added")

    out.emit("run_finished", downloaded=downloaded_count, failed=failed_count,
             enumeration_errors=enum_errors, cancelled=cancelled)
    return failed_count == 0 and enum_errors == 0


# ---------------------------------------------------------------- redownload


@main.command()
@click.argument("video_id")
@click.option("--playlist", "playlist_url", default=None, help="Playlist URL, if the video is in more than one")
@click.option("--json", "as_json", is_flag=True, help="Print the result as JSON")
def redownload(video_id, playlist_url, as_json):
    """Download one track again (or for the first time), replacing the file only on success."""
    _check_deps()
    config = _load_config_or_exit(require_playlists=False)
    db = StateDB()
    rows = db.find_video(video_id)
    if playlist_url:
        pid = configedit.list_id(playlist_url)
        rows = [r for r in rows if r["playlist_id"] == playlist_url
                or (pid and configedit.list_id(r["playlist_id"]) == pid)]
    if not rows:
        click.echo(f"Error: {video_id} is not a tracked video"
                   + (" in that playlist." if playlist_url else "."), err=True)
        sys.exit(EXIT_USAGE)
    if len(rows) > 1:
        urls = ", ".join(r["playlist_id"] for r in rows)
        click.echo(f"Error: {video_id} is in several playlists; pick one with --playlist: {urls}", err=True)
        sys.exit(EXIT_USAGE)
    row = rows[0]
    url = row["playlist_id"]
    label, folder = _playlist_folder(config, db, url)

    with _exclusive_job(), proc.cancellation(watch_stdin=as_json):
        ok, result = _redownload(db, row, url, label, folder)
    if as_json:
        _print_json(result)
    elif ok:
        click.echo(f"Downloaded: {result['path']}")
    else:
        click.echo(f"Error: {result['message']}", err=True)
    if not ok:
        sys.exit(EXIT_FAILURES)


def _redownload(db: StateDB, row, url: str, label: str, folder: Path) -> tuple[bool, dict]:
    video_id = row["video_id"]
    old = _track_files(folder).get(video_id)
    folder.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=REDOWNLOAD_PREFIX, dir=folder))
    base = {"video_id": video_id, "url": url, "label": label}
    try:
        new = download_track(video_id, work, label)
        final = folder / new.name
        new.replace(final)
        if old and old != final:
            old.unlink(missing_ok=True)
    except proc.Cancelled:
        return False, {**base, "ok": False, "cancelled": True, "message": "Cancelled"}
    except Exception as e:
        message = str(e)
        _log_error(video_id, message)
        if row["status"] == "downloaded":
            db.set_last_error(video_id, url, message)
        else:
            db.mark_failed(video_id, url, message)
        return False, {**base, "ok": False, "cancelled": False, "message": message}
    finally:
        shutil.rmtree(work, ignore_errors=True)
    db.mark_downloaded(video_id, url)
    return True, {**base, "ok": True, "path": str(final)}


# ---------------------------------------------------------------- queries


@main.command()
@click.option("--playlist", "playlist_label", default=None, help="Playlist label to retry (default: all)")
@click.option("--url", "playlist_url", default=None, help="Only this playlist (by URL)")
@click.option("--ids", default=None, help="Only these video IDs, comma-separated")
@click.option("--json", "as_json", is_flag=True, help="Print {\"reset\": N} as JSON")
def retry(playlist_label, playlist_url, ids, as_json):
    """Reset failed downloads to pending."""
    if playlist_url or ids is not None or as_json:
        if playlist_label:
            click.echo("Error: --playlist can't be combined with --url, --ids or --json.", err=True)
            sys.exit(EXIT_USAGE)
        config = _load_config_or_exit(require_playlists=False)
        db = StateDB()
        if playlist_url:
            index = configedit.find_playlist(
                {"playlist": [{"url": p.url} for p in config.playlists]}, playlist_url)
            if index is not None:
                playlist_url = config.playlists[index].url
        video_ids = [i.strip() for i in ids.split(",") if i.strip()] if ids is not None else None
        reset = db.reset_failed(playlist_url, video_ids)
        if as_json:
            _print_json({"reset": reset})
        else:
            click.echo(f"Reset {reset} failed track(s) to pending. Run 'auto-dj sync' to download them.")
        return

    config = _load_config_or_exit()
    db = StateDB()

    if playlist_label:
        needle = playlist_label.lower()
        matching = [p for p in config.playlists if p.label.lower().startswith(needle)]
        if not matching:
            valid = ", ".join(p.label for p in config.playlists)
            click.echo(f'No playlist matching "{playlist_label}".', err=True)
            click.echo(f"Known playlists: {valid}", err=True)
            sys.exit(EXIT_USAGE)
        for p in matching:
            db.reset_failed(p.url)
        labels = ", ".join(p.label for p in matching)
        click.echo(f"Reset failed tracks for: {labels}")
    else:
        db.reset_failed()
        click.echo("Reset all failed tracks to pending.")

    click.echo("Run 'auto-dj sync' to download them.")


@main.command()
@click.option("--json", "as_json", is_flag=True, help="Print as JSON")
def status(as_json):
    """Show per-playlist download status."""
    config = _load_config_or_exit(require_playlists=not as_json)
    db = StateDB()

    counts = {r["playlist_id"]: r for r in db.get_counts()}

    if as_json:
        playlists = []
        for p in config.playlists:
            row = counts.get(p.url)
            playlists.append({
                "url": p.url, "label": p.label, "max_tracks": p.max_tracks,
                "synced": row is not None,
                **{k: (row[k] or 0) if row else 0
                   for k in ("total", "downloaded", "pending", "failed", "orphaned")},
            })
        _print_json({"playlists": playlists})
        return

    any_synced = any(counts.get(p.url) for p in config.playlists)
    if not any_synced:
        click.echo("No playlists synced yet. Run 'auto-dj sync' to get started.")
        return

    click.echo(
        f"{'Playlist':<30} {'Total':>6} {'Done':>6} {'Pending':>8} {'Failed':>7} {'Orphaned':>9}"
    )
    click.echo("-" * 72)

    for playlist in config.playlists:
        row = counts.get(playlist.url)
        if row:
            click.echo(
                f"{playlist.label:<30} {row['total']:>6} {row['downloaded']:>6} "
                f"{row['pending']:>8} {row['failed']:>7} {row['orphaned']:>9}"
            )
        else:
            click.echo(f"{playlist.label:<30} {'(not synced yet)':>46}")


@main.command()
@click.option("--playlist", "playlist_url", default=None, help="Only this playlist (URL)")
@click.option("--json", "as_json", is_flag=True, help="Print as JSON")
def tracks(playlist_url, as_json):
    """List tracked tracks with their status."""
    config = _load_config_or_exit(require_playlists=False)
    db = StateDB()
    if playlist_url:
        index = configedit.find_playlist(
            {"playlist": [{"url": p.url} for p in config.playlists]}, playlist_url)
        if index is not None:
            playlist_url = config.playlists[index].url
    rows = db.get_tracks(playlist_url)

    folders: dict[str, tuple[str, dict[str, Path]]] = {}
    result = []
    for row in rows:
        url = row["playlist_id"]
        if url not in folders:
            label, folder = _playlist_folder(config, db, url)
            folders[url] = (label, _track_files(folder))
        label, files = folders[url]
        artist, _ = split_artist_title(row["title"], row["channel"] or "Unknown")
        path = files.get(row["video_id"]) if row["status"] in ("downloaded", "orphaned") else None
        result.append({
            "video_id": row["video_id"], "playlist_url": url, "playlist_label": label,
            "title": row["title"], "artist": artist, "status": row["status"],
            "downloaded_at": row["downloaded_at"],
            "path": str(path) if path else None,
            "last_error": row["last_error"] if row["status"] == "failed" else None,
        })

    if as_json:
        _print_json(result)
        return
    for t in result:
        click.echo(f"{t['status']:<11} {t['video_id']}  {t['playlist_label'][:20]:<20}  {t['title'][:60]}")
    click.echo(f"{len(result)} track(s)")


# ---------------------------------------------------------------- logs


@main.command()
@click.option("--follow", "-f", is_flag=True, help="Stream new output in real time")
@click.option("--lines", "-n", default=50, show_default=True, help="Lines to show per file")
@click.option("--json", "as_json", is_flag=True, help="Print both logs as JSON (errors parsed)")
def logs(follow, lines, as_json):
    """Show sync and error logs."""
    if as_json:
        # ASCII-escaped: on Windows stdout is a cp1252 pipe that can't encode the log's ✓/✗.
        click.echo(json.dumps(_logs_json(lines), indent=2))
        return
    if follow:
        if not SYNC_LOG.exists():
            click.echo("No sync log yet — run 'auto-dj sync' first.", err=True)
            sys.exit(EXIT_USAGE)
        _follow(SYNC_LOG, lines)
    else:
        for log_file, label in [(SYNC_LOG, "sync.log"), (ERRORS_LOG, "errors.log")]:
            if log_file.exists():
                click.echo(f"\n=== {label} (last {lines} lines) ===")
                for line in _tail(log_file, lines):
                    click.echo(line, nl=False)
            else:
                click.echo(f"\n=== {label} (no entries yet) ===")


_ERROR_LINE = re.compile(r"^\[(?P<time>[^\]]+)\] (?P<track>.+?): (?P<message>.*)$")


def _logs_json(lines: int) -> dict:
    """The last `lines` lines of sync.log, and the last `lines` errors.log entries with the
    track's title where the identifier is a tracked video (Logs screen, task 6.6)."""
    sync_lines = [x.rstrip("\r\n") for x in _tail(SYNC_LOG, lines)] if SYNC_LOG.exists() else []
    errors = []
    titles: dict[str, str | None] = {}
    db = StateDB()
    for line in _tail(ERRORS_LOG, lines) if ERRORS_LOG.exists() else []:
        line = line.rstrip("\r\n")
        m = _ERROR_LINE.match(line)
        if not m:
            errors.append({"time": None, "track": None, "title": None, "message": line})
            continue
        track = m["track"]
        if track not in titles:
            found = db.find_video(track)
            titles[track] = found[0]["title"] if found else None
        errors.append({"time": m["time"], "track": track, "title": titles[track], "message": m["message"]})
    return {"sync": sync_lines, "errors": errors}


# ---------------------------------------------------------------- prune


@main.command()
@click.option("--yes", "-y", is_flag=True, help="Delete without confirmation prompts")
@click.option("--ids", default=None, help="Delete only these orphans (comma-separated video IDs)")
@click.option("--list", "list_only", is_flag=True, help="Only list orphaned files; delete nothing")
@click.option("--json", "as_json", is_flag=True, help="With --list: print as JSON")
@click.option("--events", is_flag=True, help="Print JSON-lines progress events on stdout")
def prune(yes, ids, list_only, as_json, events):
    """Remove MP3s for videos no longer in their source playlist."""
    if as_json and not list_only:
        raise click.UsageError("--json goes with --list; use --events for a prune job.")
    if events and not (yes or ids):
        raise click.UsageError("--events needs --yes or --ids (there is no one to answer prompts).")
    config = _load_config_or_exit()
    if list_only:
        _check_deps()
        orphans, errors = _find_orphans(config, StateDB(), Output(as_json))
        if as_json:
            _print_json({"orphans": orphans, "errors": errors})
        else:
            for o in orphans:
                click.echo(f"{o['playlist_label']}: {Path(o['path']).name}")
            click.echo(f"{len(orphans)} orphaned file(s).")
        return
    wanted = {i.strip() for i in ids.split(",") if i.strip()} if ids else None
    out = Output(events)
    _check_deps()
    with _exclusive_job(), proc.cancellation(watch_stdin=events):
        ok = _prune(config, yes or wanted is not None, wanted, out)
    if not ok:
        sys.exit(EXIT_FAILURES)


def _find_orphans(config: Config, db: StateDB, out: Output,
                  on_playlist=None) -> tuple[list[dict], list[dict]]:
    """Files whose video is no longer in its live playlist, and playlists that failed."""
    orphans, errors = [], []
    for playlist in config.playlists:
        if proc.CANCEL.is_set():
            break
        playlist_dir = config.output_dir / sanitize_label(playlist.label)
        if not playlist_dir.exists():
            out.say(f"\nPlaylist: {playlist.label} (directory not found, skipping)")
            continue

        out.say(f"\nPlaylist: {playlist.label}")
        out.say("  Checking against live playlist...")
        try:
            videos = enumerate_playlist(playlist.url)
        except proc.Cancelled:
            break
        except Exception as e:
            out.say(f"  Error: {e}", err=True)
            errors.append({"url": playlist.url, "label": playlist.label, "message": str(e)})
            continue

        live_ids = {v["id"] for v in videos}
        found = []
        for mp3 in sorted(playlist_dir.glob("*.mp3")):
            video_id = mp3.stem[:11]  # YouTube IDs are 11 chars and may contain "_"
            if video_id not in live_ids:
                found.append({"video_id": video_id, "playlist_url": playlist.url,
                              "playlist_label": playlist.label, "path": str(mp3)})
        orphans += found
        if on_playlist:
            on_playlist(found)
    return orphans, errors


def _prune(config: Config, yes: bool, wanted: set[str] | None, out: Output) -> bool:
    db = StateDB()
    deleted = 0
    failed = 0

    def delete(found):
        nonlocal deleted, failed
        for orphan in found:
            if proc.CANCEL.is_set():
                return
            if wanted is not None and orphan["video_id"] not in wanted:
                continue
            mp3 = Path(orphan["path"])
            if yes or click.confirm(f"  Delete orphan: {mp3.name}?"):
                try:
                    mp3.unlink()
                except OSError as e:
                    failed += 1
                    out.say(f"  Could not delete {mp3.name}: {e}", err=True)
                    out.emit("item_failed", video_id=orphan["video_id"], path=str(mp3),
                             url=orphan["playlist_url"], message=str(e))
                    continue
                db.forget_video(orphan["video_id"], orphan["playlist_url"])
                deleted += 1
                out.say(f"  Deleted: {mp3.name}")
                out.emit("item_done", video_id=orphan["video_id"], path=str(mp3),
                         url=orphan["playlist_url"])

    out.emit("job_started")
    _, errors = _find_orphans(config, db, out, on_playlist=delete)
    for e in errors:
        out.emit("playlist_error", **e)
    cancelled = proc.CANCEL.is_set()
    out.say(f"\nPruned {deleted} file(s)." + (" Cancelled." if cancelled else ""))
    out.emit("job_finished", deleted=deleted, failed=failed + len(errors), cancelled=cancelled)
    return failed == 0 and not errors


# ---------------------------------------------------------------- fix-art


@main.command("fix-art")
@click.option("--workers", default=8, show_default=True, help="Parallel thumbnail downloads")
@click.option("--events", is_flag=True, help="Print JSON-lines progress events on stdout")
def fix_art(workers, events):
    """Embed missing cover art into already-downloaded MP3s."""
    config = _load_config_or_exit()
    out = Output(events)
    with _exclusive_job(), proc.cancellation(watch_stdin=events):
        ok = _fix_art(config, workers, out)
    if not ok:
        sys.exit(EXIT_FAILURES)


def _fix_art(config: Config, workers: int, out: Output) -> bool:
    files = []
    for playlist in config.playlists:
        playlist_dir = config.output_dir / sanitize_label(playlist.label)
        if playlist_dir.exists():
            # "<11-char id>_<title>.mp3" only; skips "<id>.mp3" temp files from a running sync
            files += [p for p in playlist_dir.glob("*.mp3") if p.stem[11:12] == "_"]

    out.say(f"Checking {len(files)} file(s)...")
    out.emit("job_started", total=len(files))

    def work(path: Path):
        if proc.CANCEL.is_set():
            return None
        return add_missing_art(path, path.stem[:11])

    updated = failed = 0
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {executor.submit(work, p): p for p in files}
        for future in as_completed(futures):
            path = futures[future]
            try:
                added = future.result()
            except Exception as e:
                failed += 1
                _log_error(path.stem[:11], f"cover art: {e}")
                out.emit("item_failed", path=str(path), video_id=path.stem[:11], message=str(e))
                continue
            if added is None:
                continue  # skipped after cancel
            updated += added
            out.emit("item_done", path=str(path), video_id=path.stem[:11], updated=bool(added))

    cancelled = proc.CANCEL.is_set()
    out.say(f"Updated {updated} file(s); {failed} failed (see {ERRORS_LOG})."
            + (" Cancelled." if cancelled else ""))
    out.emit("job_finished", updated=updated, failed=failed, cancelled=cancelled)
    return failed == 0


# ---------------------------------------------------------------- settings


@main.group()
def config():
    """Show or change settings."""


@config.command("show")
@click.option("--json", "as_json", is_flag=True, help="Print as JSON")
def config_show(as_json):
    """Show the current settings and playlists."""
    exists = CONFIG_PATH.exists()
    cfg = _load_config_or_exit(require_playlists=False) if exists else Config(playlists=[])
    data = {
        "path": str(CONFIG_PATH), "exists": exists,
        "output_dir": str(cfg.output_dir),
        "download_delay_seconds": cfg.download_delay_seconds,
        "workers": cfg.workers,
        "playlists": [{"url": p.url, "label": p.label, "max_tracks": p.max_tracks}
                      for p in cfg.playlists],
    }
    if as_json:
        _print_json(data)
        return
    click.echo(f"Config: {data['path']}" + ("" if exists else " (not created yet; defaults shown)"))
    for key in ("output_dir", "download_delay_seconds", "workers"):
        click.echo(f"  {key} = {data[key]}")
    for p in data["playlists"]:
        limit = f"  (newest {p['max_tracks']})" if p["max_tracks"] else ""
        click.echo(f"  - {p['label']}: {p['url']}{limit}")


def _edit_config(change):
    """Apply `change(data)` to the raw config and write it atomically; exit 1 on bad input."""
    try:
        data = configedit.read_raw(CONFIG_PATH)
        result = change(data)
        configedit.write_raw(data, CONFIG_PATH)
        return result
    except (configedit.ConfigError, tomllib.TOMLDecodeError) as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(EXIT_USAGE)


@config.command("set")
@click.argument("key")
@click.argument("value")
@click.option("--move", is_flag=True,
              help="output_dir only: move the playlists' folders from the old music folder")
def config_set(key, value, move):
    """Change a setting: output_dir, download_delay_seconds or workers."""
    if not move:
        new = _edit_config(lambda data: configedit.set_setting(data, key, value))
        click.echo(f"{key} = {new}")
        return
    if key != "output_dir":
        click.echo("Error: --move only works with output_dir.", err=True)
        sys.exit(EXIT_USAGE)
    # Under the job lock, so no sync writes into the folders while they move.
    with _exclusive_job():
        _move_music_folder(value)


def _move_music_folder(value: str):
    """Move each configured playlist's folder to the new music folder, then save output_dir."""
    cfg = _load_config_or_exit(require_playlists=False)
    try:
        new_dir = Path(configedit.set_setting({}, "output_dir", value)).expanduser()
    except configedit.ConfigError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(EXIT_USAGE)
    moves = []
    if new_dir.resolve() != cfg.output_dir.resolve():
        for p in cfg.playlists:
            name = sanitize_label(p.label)
            src, dst = cfg.output_dir / name, new_dir / name
            if not src.is_dir():
                continue
            if dst.exists():
                click.echo(f"Error: {new_dir} already has a folder named {name}; nothing was moved.", err=True)
                sys.exit(EXIT_USAGE)
            moves.append((src, dst))
    new_dir.mkdir(parents=True, exist_ok=True)
    done = []
    try:
        for src, dst in moves:
            shutil.move(str(src), str(dst))
            done.append((src, dst))
    except OSError as e:
        for src, dst in reversed(done):  # put back what already moved
            shutil.move(str(dst), str(src))
        click.echo(f"Error: could not move {src.name}: {e}; nothing was moved.", err=True)
        sys.exit(EXIT_USAGE)
    new = _edit_config(lambda data: configedit.set_setting(data, "output_dir", value))
    click.echo(f"Moved {len(moves)} playlist folder(s) to {new_dir}")
    click.echo(f"output_dir = {new}")


@main.group()
def playlist():
    """Add, change, remove or look up playlists."""


@playlist.command("probe")
@click.argument("url")
@click.option("--json", "as_json", is_flag=True, help="Print as JSON")
def playlist_probe(url, as_json):
    """Check that a link is a reachable public playlist; changes nothing."""
    def report(result):
        if as_json:
            _print_json(result)
        elif result["ok"]:
            click.echo(f"{result['title']} ({result['count']} videos)")
        else:
            click.echo(f"Error: {result['reason']}", err=True)

    try:
        canonical = configedit.canonical_url(url)
    except configedit.ConfigError as e:
        report({"ok": False, "url": url, "reason": str(e)})
        sys.exit(EXIT_USAGE)
    _check_deps()
    try:
        info = probe_playlist(canonical)
    except Exception as e:
        report({"ok": False, "url": canonical, "reason": str(e).removeprefix("yt-dlp failed: ")})
        sys.exit(EXIT_FAILURES)
    report({"ok": True, "url": canonical, **info})


@playlist.command("add")
@click.argument("url")
@click.option("--label", default=None, help="Folder and album name (default: the playlist's title)")
@click.option("--max-tracks", default=0, type=int, help="Keep only the newest N videos (0 = all)")
def playlist_add(url, label, max_tracks):
    """Add a playlist to the config."""
    if label is None:
        try:
            canonical = configedit.canonical_url(url)
        except configedit.ConfigError as e:
            click.echo(f"Error: {e}", err=True)
            sys.exit(EXIT_USAGE)
        _check_deps()
        try:
            label = probe_playlist(canonical)["title"] or configedit.list_id(canonical)
        except Exception as e:
            click.echo(f"Error: can't read that playlist: {e}", err=True)
            sys.exit(EXIT_FAILURES)
    entry = _edit_config(lambda data: configedit.add_playlist(data, url, label, max_tracks))
    click.echo(f"Added {entry['label']}: {entry['url']}")


@playlist.command("edit")
@click.argument("url")
@click.option("--label", default=None, help="New label (renames the folder on the next sync)")
@click.option("--max-tracks", default=None, type=int, help="Keep only the newest N videos (0 = all)")
def playlist_edit(url, label, max_tracks):
    """Change a playlist's label or track limit."""
    if label is None and max_tracks is None:
        raise click.UsageError("Nothing to change: give --label and/or --max-tracks.")
    entry = _edit_config(lambda data: configedit.edit_playlist(data, url, label, max_tracks))
    click.echo(f"Updated {entry['label']}: {entry['url']}")


@playlist.command("remove")
@click.argument("url")
def playlist_remove(url):
    """Remove a playlist from the config (its downloaded files are kept)."""
    entry = _edit_config(lambda data: configedit.remove_playlist(data, url))
    click.echo(f"Removed {entry.get('label', entry['url'])}. Its files were kept.")


# ---------------------------------------------------------------- doctor


def _tool_version(path: str, name: str) -> str | None:
    flag = "-version" if name in ("ffmpeg", "ffprobe") else "--version"
    try:
        result = subprocess.run([path, flag], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    first = (result.stdout or result.stderr).strip().splitlines()
    if result.returncode != 0 or not first:
        return None
    words = first[0].split()
    if name in ("ffmpeg", "ffprobe") and len(words) > 2:
        return words[2]
    if name == "deno" and len(words) > 1:
        return words[1]
    return first[0]


@main.command()
@click.option("--json", "as_json", is_flag=True, help="Print as JSON")
def doctor(as_json):
    """Check the tools auto-dj needs and show where its files are."""
    tools = {}
    for name in (*REQUIRED_TOOLS, *OPTIONAL_TOOLS):
        path = find_tool(name)
        tools[name] = {
            "required": name in REQUIRED_TOOLS, "found": path is not None, "path": path,
            "version": _tool_version(path, name) if path else None,
        }
    folder = tools_dir()
    data = {
        "ok": all(t["found"] for t in tools.values() if t["required"]),
        "tools": tools,
        "tools_dir": str(folder) if folder else None,
        "paths": {
            "home": str(HOME), "config": str(CONFIG_PATH), "state": str(DB_PATH),
            "sync_log": str(SYNC_LOG), "errors_log": str(ERRORS_LOG),
        },
    }
    if as_json:
        _print_json(data)
    else:
        for name, t in tools.items():
            mark = "ok " if t["found"] else ("MISSING" if t["required"] else "-  ")
            click.echo(f"{mark:<8} {name:<8} {t['version'] or '':<14} {t['path'] or '(not found)'}")
        click.echo(f"\nSettings: {HOME}")
    if not data["ok"]:
        sys.exit(EXIT_TOOLS)


# ---------------------------------------------------------------- schedule


@main.group()
def schedule():
    """Manage the automatic sync schedule."""


@schedule.command("install")
@click.option("--hour", default=3, show_default=True, help="Hour of day to run (0-23)")
def schedule_install(hour):
    """Install a daily sync schedule (launchd on macOS, Task Scheduler on Windows)."""
    if not 0 <= hour <= 23:
        click.echo("Error: --hour must be between 0 and 23", err=True)
        sys.exit(EXIT_USAGE)
    try:
        install_schedule(hour)
        click.echo(f"Schedule installed: sync runs daily at {hour:02d}:00")
        click.echo(f"Logs: {SYNC_LOG}")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(EXIT_USAGE)


@schedule.command("remove")
def schedule_remove():
    """Remove the sync schedule."""
    try:
        uninstall_schedule()
        click.echo("Schedule removed.")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(EXIT_USAGE)


@schedule.command("status")
@click.option("--json", "as_json", is_flag=True, help="Print as JSON")
def show_schedule_status(as_json):
    """Show whether the sync schedule is active."""
    status = schedule_status()
    if as_json:
        active, hour = status or (False, "?")
        _print_json({
            "installed": status is not None, "active": active,
            "hour": int(hour[:2]) if hour[:2].isdigit() else None,
        })
        return
    if status is None:
        click.echo("No schedule installed. Run 'auto-dj schedule install' to set one up.")
        return

    active, hour = status
    state = "active" if active else "installed but not loaded"
    click.echo(f"Schedule {state}: daily at {hour}")
    click.echo(f"Logs: {SYNC_LOG}")
