import collections
import itertools
import queue
import sys
import threading
import time
import tomllib
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import click

from .config import CONFIG_PATH, Config, PlaylistEntry, load_config, sanitize_label
from .db import StateDB
from .downloader import (
    add_missing_art, download_track, make_filename, remove_temp_files, retag_album,
)
from .lock import JobRunning, job_lock
from .paths import HOME, migrate_legacy
from .playlist import enumerate_playlist
from .scheduler import install_schedule, schedule_status, uninstall_schedule
from .tools import find_tool, searched_locations

ERRORS_LOG = HOME / "errors.log"
SYNC_LOG = HOME / "sync.log"
LOCK_PATH = HOME / "job.lock"

EXIT_JOB_RUNNING = 3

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

    def __init__(self):
        self._lock = threading.Lock()
        self._remaining = 0
        self._active = False
        self._thread = None
        self._tty = sys.stdout.isatty()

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
            sys.stdout.write(f"\r  {frame}  {n} {label} remaining   ")
            sys.stdout.flush()
            time.sleep(0.2)

    def print(self, line: str):
        with self._lock:
            if self._tty:
                sys.stdout.write("\r\033[K")
            sys.stdout.write(line + "\n")
            sys.stdout.flush()

    def stop(self):
        self._active = False
        if self._thread:
            self._thread.join(timeout=0.5)
        if self._tty:
            sys.stdout.write("\r\033[K")
            sys.stdout.flush()


def _label_from_url(url: str) -> str:
    qs = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    return qs.get("list", [url])[0]


def _check_deps():
    missing = [tool for tool in ("yt-dlp", "ffmpeg") if not find_tool(tool)]
    if missing:
        tools = ", ".join(missing)
        click.echo(f"Error: Required tool(s) not found in {searched_locations()}: {tools}", err=True)
        if sys.platform == "win32":
            hint = "winget install yt-dlp.yt-dlp Gyan.FFmpeg"
        else:
            hint = "brew install yt-dlp ffmpeg"
        click.echo(f"Install with: {hint}", err=True)
        sys.exit(1)


def _load_config_or_exit() -> Config:
    try:
        return load_config()
    except (FileNotFoundError, ValueError, tomllib.TOMLDecodeError) as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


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
    import subprocess
    subprocess.run(
        ["osascript", "-e", f'display notification "{message}" with title "auto-dj"'],
        capture_output=True,
    )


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


@click.group()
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


@main.command()
@click.argument("urls", nargs=-1)
@click.option("--limit", default=None, type=int, help="Max tracks to download (default: unlimited)")
@click.option("--delay", default=None, type=float, help="Seconds between download starts (overrides config)")
@click.option("--dry-run", is_flag=True, help="Show what would be downloaded without downloading")
@click.option("--workers", default=3, show_default=True, help="Parallel download workers")
def sync(urls, limit, delay, dry_run, workers):
    """Enumerate playlists and download new tracks.

    Optionally pass one or more playlist URLs to sync without a config file:

        auto-dj sync https://www.youtube.com/playlist?list=...
    """
    _check_deps()

    if urls:
        try:
            config = load_config()
        except (FileNotFoundError, ValueError):
            config = Config(playlists=[])
        playlists = [_adhoc_entry(u, config) for u in urls]
    else:
        config = _load_config_or_exit()
        playlists = config.playlists

    if dry_run:
        _dry_run(config, playlists, limit)
        return
    with _exclusive_job():
        _run_sync(config, playlists, limit, delay, workers)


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


def _dry_run(config: Config, playlists: list[PlaylistEntry], limit: int | None):
    """List what a sync would download. Writes nothing: no folders, renames, tags or DB rows."""
    db = StateDB()
    would = 0
    for playlist in playlists:
        click.echo(f"\nPlaylist: {playlist.label}")
        click.echo("  Enumerating playlist...")
        try:
            videos = enumerate_playlist(playlist.url)
        except Exception as e:
            click.echo(f"  Error: {e}", err=True)
            continue
        if playlist.max_tracks > 0:
            videos = videos[-playlist.max_tracks:]
        click.echo(f"  Found {len(videos)} videos")
        statuses = db.get_statuses(playlist.url)
        pending = [v for v in videos if statuses.get(v["id"], "pending") == "pending"]
        if limit is not None:
            pending = pending[:max(0, limit - would)]
        for video in pending:
            click.echo(f"  ~ {video['title'][:60]}  (would download)")
            would += 1
    click.echo(f"\nWould download {would} track(s).")


def _run_sync(config: Config, playlists: list[PlaylistEntry], limit, delay, workers):
    db = StateDB()
    effective_delay = delay if delay is not None else config.download_delay_seconds
    downloaded_count = 0
    failed_count = 0
    enum_errors = 0
    first_run = not config.output_dir.exists()

    for playlist in playlists:
        click.echo(f"\nPlaylist: {playlist.label}")

        playlist_dir = config.output_dir / sanitize_label(playlist.label)

        stored_label = db.get_label(playlist.url)
        label_changed = stored_label is not None and stored_label != playlist.label
        if label_changed:
            old_dir = config.output_dir / sanitize_label(stored_label)
            if old_dir.exists() and not playlist_dir.exists():
                old_dir.rename(playlist_dir)
                click.echo(f"  Renamed folder: {sanitize_label(stored_label)} → {sanitize_label(playlist.label)}")

        playlist_dir.mkdir(parents=True, exist_ok=True)
        stale = remove_temp_files(playlist_dir)
        if stale:
            click.echo(f"  Removed {stale} leftover temporary file(s)")
        if first_run:
            click.echo(DJAY_SETUP)
            first_run = False

        if label_changed:
            retagged = 0
            for row in db.get_downloaded(playlist.url):
                path = playlist_dir / make_filename(row["video_id"], row["title"])
                if path.exists():
                    retag_album(path, playlist.label)
                    retagged += 1
            if retagged:
                click.echo(f"  Retagged {retagged} track(s) with new label")

        db.set_label(playlist.url, playlist.label)

        click.echo("  Enumerating playlist...")
        try:
            videos = enumerate_playlist(playlist.url)
        except Exception as e:
            enum_errors += 1
            click.echo(f"  Error: {e}", err=True)
            _log_error(playlist.url, str(e))
            continue

        db.sync_membership(playlist.url, {v["id"] for v in videos})

        if playlist.max_tracks > 0:
            videos = videos[-playlist.max_tracks:]

        click.echo(f"  Found {len(videos)} videos")

        video_info = {v["id"]: v for v in videos}
        for video in videos:
            db.upsert_video(video["id"], playlist.url, video["title"])

        pending = db.get_pending(playlist.url)
        click.echo(f"  Pending: {len(pending)}")

        if limit is not None:
            pending = pending[:max(0, limit - downloaded_count)]

        if not pending:
            continue

        result_q: queue.Queue = queue.Queue()

        def _worker(row, _playlist_dir=playlist_dir, _label=playlist.label, _info=video_info):
            video_id = row["video_id"]
            title = row["title"]
            t0 = time.time()
            try:
                download_track(video_id, _playlist_dir, _label, prefetched_info=_info.get(video_id))
                result_q.put((video_id, title, True, int(time.time() - t0), None))
            except Exception as exc:
                result_q.put((video_id, title, False, 0, exc))

        def _submit_all(_pending=list(pending), _executor=None):
            for i, row in enumerate(_pending):
                _executor.submit(_worker, row)
                if effective_delay > 0 and i < len(_pending) - 1:
                    time.sleep(effective_delay)

        status = _Status()
        status.start(len(pending))
        n_pending = len(pending)

        with ThreadPoolExecutor(max_workers=workers) as executor:
            submit_thread = threading.Thread(
                target=_submit_all, kwargs={"_executor": executor}, daemon=True
            )
            submit_thread.start()

            completed = 0
            while completed < n_pending:
                try:
                    video_id, title, success, elapsed, error = result_q.get(timeout=0.5)
                except queue.Empty:
                    continue
                completed += 1
                status.set(n_pending - completed)
                short_title = title[:60]
                if success:
                    db.mark_downloaded(video_id, playlist.url)
                    downloaded_count += 1
                    status.print(f"  ✓ {short_title} ({elapsed}s)")
                else:
                    db.mark_failed(video_id, playlist.url)
                    failed_count += 1
                    _log_error(video_id, str(error))
                    status.print(f"  ✗ {short_title}")
                    status.print(f"    {str(error)[:120]}")

            submit_thread.join()

        status.stop()

    if downloaded_count == 0:
        if failed_count:
            click.echo(f"\nNo tracks downloaded; {failed_count} download(s) failed (see {ERRORS_LOG}).")
        elif enum_errors:
            click.echo(f"\n{enum_errors} playlist(s) failed to enumerate — library may not be current.")
        else:
            click.echo("\nLibrary is up to date.")
    else:
        click.echo(f"\nDownloaded {downloaded_count} track(s).")
        if failed_count:
            click.echo(f"{failed_count} download(s) failed (see {ERRORS_LOG}).")
        if enum_errors:
            click.echo(f"Warning: {enum_errors} playlist(s) failed to enumerate.")
        _notify(f"Sync complete: {downloaded_count} new track(s) added")


@main.command()
@click.option("--playlist", "playlist_label", default=None, help="Playlist label to retry (default: all)")
def retry(playlist_label):
    """Reset failed downloads to pending."""
    config = _load_config_or_exit()
    db = StateDB()

    if playlist_label:
        needle = playlist_label.lower()
        matching = [p for p in config.playlists if p.label.lower().startswith(needle)]
        if not matching:
            valid = ", ".join(p.label for p in config.playlists)
            click.echo(f'No playlist matching "{playlist_label}".', err=True)
            click.echo(f"Known playlists: {valid}", err=True)
            sys.exit(1)
        for p in matching:
            db.reset_failed(p.url)
        labels = ", ".join(p.label for p in matching)
        click.echo(f"Reset failed tracks for: {labels}")
    else:
        db.reset_failed()
        click.echo("Reset all failed tracks to pending.")

    click.echo("Run 'auto-dj sync' to download them.")


@main.command()
def status():
    """Show per-playlist download status."""
    config = _load_config_or_exit()
    db = StateDB()

    counts = {r["playlist_id"]: r for r in db.get_counts()}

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
@click.option("--follow", "-f", is_flag=True, help="Stream new output in real time")
@click.option("--lines", "-n", default=50, show_default=True, help="Lines to show per file")
def logs(follow, lines):
    """Show sync and error logs."""
    if follow:
        if not SYNC_LOG.exists():
            click.echo("No sync log yet — run 'auto-dj sync' first.", err=True)
            sys.exit(1)
        _follow(SYNC_LOG, lines)
    else:
        for log_file, label in [(SYNC_LOG, "sync.log"), (ERRORS_LOG, "errors.log")]:
            if log_file.exists():
                click.echo(f"\n=== {label} (last {lines} lines) ===")
                for line in _tail(log_file, lines):
                    click.echo(line, nl=False)
            else:
                click.echo(f"\n=== {label} (no entries yet) ===")


@main.command()
@click.option("--yes", "-y", is_flag=True, help="Delete without confirmation prompts")
def prune(yes):
    """Remove MP3s for videos no longer in their source playlist."""
    config = _load_config_or_exit()
    with _exclusive_job():
        _prune(config, yes)


def _prune(config: Config, yes: bool):
    db = StateDB()
    deleted = 0

    for playlist in config.playlists:
        safe_label = sanitize_label(playlist.label)
        playlist_dir = config.output_dir / safe_label

        if not playlist_dir.exists():
            click.echo(f"\nPlaylist: {playlist.label} (directory not found, skipping)")
            continue

        click.echo(f"\nPlaylist: {playlist.label}")
        click.echo(f"  Checking against live playlist...")
        try:
            videos = enumerate_playlist(playlist.url)
        except Exception as e:
            click.echo(f"  Error: {e}", err=True)
            continue

        live_ids = {v["id"] for v in videos}

        for mp3 in sorted(playlist_dir.glob("*.mp3")):
            video_id = mp3.stem[:11]  # YouTube IDs are 11 chars and may contain "_"
            if video_id not in live_ids:
                if yes or click.confirm(f"  Delete orphan: {mp3.name}?"):
                    mp3.unlink()
                    db.forget_video(video_id, playlist.url)
                    deleted += 1
                    click.echo(f"  Deleted: {mp3.name}")

    click.echo(f"\nPruned {deleted} file(s).")


@main.command("fix-art")
@click.option("--workers", default=8, show_default=True, help="Parallel thumbnail downloads")
def fix_art(workers):
    """Embed missing cover art into already-downloaded MP3s."""
    config = _load_config_or_exit()
    with _exclusive_job():
        _fix_art(config, workers)


def _fix_art(config: Config, workers: int):
    files = []
    for playlist in config.playlists:
        playlist_dir = config.output_dir / sanitize_label(playlist.label)
        if playlist_dir.exists():
            # "<11-char id>_<title>.mp3" only; skips "<id>.mp3" temp files from a running sync
            files += [p for p in playlist_dir.glob("*.mp3") if p.stem[11:12] == "_"]

    click.echo(f"Checking {len(files)} file(s)...")
    updated = failed = 0
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {executor.submit(add_missing_art, p, p.stem[:11]): p for p in files}
        for future in futures:
            try:
                updated += future.result()
            except Exception as e:
                failed += 1
                _log_error(futures[future].stem[:11], f"cover art: {e}")

    click.echo(f"Updated {updated} file(s); {failed} failed (see {ERRORS_LOG}).")


@main.group()
def schedule():
    """Manage the automatic sync schedule."""


@schedule.command("install")
@click.option("--hour", default=3, show_default=True, help="Hour of day to run (0-23)")
def schedule_install(hour):
    """Install a daily sync schedule (launchd on macOS, Task Scheduler on Windows)."""
    if not 0 <= hour <= 23:
        click.echo("Error: --hour must be between 0 and 23", err=True)
        sys.exit(1)
    try:
        install_schedule(hour)
        click.echo(f"Schedule installed: sync runs daily at {hour:02d}:00")
        click.echo(f"Logs: {SYNC_LOG}")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@schedule.command("remove")
def schedule_remove():
    """Remove the sync schedule."""
    try:
        uninstall_schedule()
        click.echo("Schedule removed.")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@schedule.command("status")
def show_schedule_status():
    """Show whether the sync schedule is active."""
    status = schedule_status()
    if status is None:
        click.echo("No schedule installed. Run 'auto-dj schedule install' to set one up.")
        return

    active, hour = status
    state = "active" if active else "installed but not loaded"
    click.echo(f"Schedule {state}: daily at {hour}")
    click.echo(f"Logs: {SYNC_LOG}")
